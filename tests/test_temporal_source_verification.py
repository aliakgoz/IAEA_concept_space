import asyncio
import os
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from time import monotonic, sleep
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from temporalio.client import Client, WorkflowFailureError
from temporalio.common import WorkflowIDReusePolicy
from temporalio.worker import Worker

from core.jobs import JobStatus, VerificationJob
from core.source_traceability.archive import OriginalStore, SourceArchive
from infrastructure.object_storage.s3 import S3OriginalStore
from infrastructure.postgresql.job_repository import JobRepository
from infrastructure.postgresql.services import Service
from infrastructure.postgresql.source_repository import SourceRepository
from infrastructure.temporal.source_verification import VerificationActivities, start_source_verification
from workflows.source_verification import SourceVerificationWorkflow


@pytest.fixture
def temporal_server(tmp_path):
    binary = os.environ.get("ESKU_TEST_TEMPORAL_CLI")
    if not binary:
        pytest.skip("Set ESKU_TEST_TEMPORAL_CLI to the local Temporal CLI")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    address = f"127.0.0.1:{port}"
    database = tmp_path / "temporal.sqlite"
    log = tmp_path / "temporal.log"

    @contextmanager
    def start():
        with log.open("ab") as output:
            server = subprocess.Popen(
                [
                    binary, "server", "start-dev", "--headless", "--ip", "127.0.0.1",
                    "--port", str(port), "--db-filename", str(database),
                ],
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                deadline = monotonic() + 20
                while monotonic() < deadline and server.poll() is None:
                    try:
                        health = subprocess.run(
                            [binary, "operator", "cluster", "health", "--address", address],
                            capture_output=True, timeout=2, check=False,
                        )
                    except subprocess.TimeoutExpired:
                        continue
                    if health.returncode == 0 and b"SERVING" in health.stdout:
                        break
                    sleep(0.15)
                else:
                    pytest.fail(f"Temporal did not start\n{log.read_text()[-3000:]}")
                yield address
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)

    return start


def test_temporal_restarts_same_workflow_and_checks_source_access(
    temporal_server, source_database, service_factory, s3, create_bucket, document, source, original,
):
    objects = S3OriginalStore(s3, create_bucket())
    principal, reader = service_factory(Service.READER)
    denied_principal, denied_reader = service_factory(Service.READER)
    _, verifier = service_factory(Service.WORKER)
    prerequisite = VerificationJob(
        key="example:previous", revision_id=source.revision.id, principal_id=principal
    )
    job = VerificationJob(
        key="example:verify-after-restart",
        revision_id=source.revision.id,
        principal_id=principal, dependencies=(prerequisite.id,), priority=75, estimated_seconds=45,
        task_queue=f"nroks-test-{uuid4().hex}",
    )
    with psycopg.connect(source_database, autocommit=True) as connection:
        sources = SourceRepository(connection)
        SourceArchive(sources, objects).register_text_source(document, source.revision, original)
        sources.grant_original_read(revision_id=job.revision_id, principal_id=job.principal_id)
        jobs = JobRepository(connection)
        jobs.register(prerequisite)
        jobs.begin(prerequisite.id)
        jobs.complete(prerequisite.id, source.revision.original)
    with reader.connect(Service.READER) as connection:
        JobRepository(connection).register(job)

    async def interrupted_run():
        with temporal_server() as address:
            client = await Client.connect(address)
            unavailable = Mock(spec=OriginalStore)
            unavailable.get.side_effect = ConnectionError("Temporary object-storage outage")
            activities = VerificationActivities(verifier, unavailable)
            with ThreadPoolExecutor(max_workers=2) as executor:
                async with Worker(
                    client, task_queue=job.task_queue, workflows=[SourceVerificationWorkflow],
                    activities=[activities.verify_source, activities.fail_verification],
                    activity_executor=executor,
                ):
                    await client.start_workflow(
                        SourceVerificationWorkflow.run, str(job.id),
                        id=job.workflow_id, task_queue=job.task_queue,
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                    )
                    handle = await start_source_verification(client, reader, job)

                    async def wait_for_retry():
                        while True:
                            description = await handle.describe()
                            if any(
                                pending.last_failure.message == "Temporary object-storage outage"
                                for pending in description.raw_description.pending_activities
                            ):
                                return description.run_id
                            await asyncio.sleep(0.1)

                    return await asyncio.wait_for(wait_for_retry(), timeout=15)

    first_run = asyncio.run(interrupted_run())
    with psycopg.connect(source_database, autocommit=True) as connection:
        running = JobRepository(connection).get(job.id)
        assert running.job == job
        assert running.status is JobStatus.RUNNING
        assert str(running.temporal_run_id) == first_run

    async def finish_after_restart():
        with temporal_server() as address:
            client = await Client.connect(address)
            activities = VerificationActivities(verifier, objects)
            with ThreadPoolExecutor(max_workers=2) as executor:
                async with Worker(
                    client, task_queue=job.task_queue, workflows=[SourceVerificationWorkflow],
                    activities=[activities.verify_source, activities.fail_verification],
                    activity_executor=executor,
                ):
                    handle = await start_source_verification(client, reader, job)
                    assert (await handle.describe()).run_id == first_run
                    assert await asyncio.wait_for(handle.result(), timeout=20) == str(job.id)
                    retried = await start_source_verification(client, reader, job)
                    assert (await retried.describe()).run_id == first_run
                    assert await asyncio.wait_for(retried.result(), timeout=20) == str(job.id)

                    denied = job.model_copy(update={
                        "key": "example:denied", "principal_id": denied_principal, "dependencies": (),
                    })
                    denied_handle = await start_source_verification(client, denied_reader, denied)
                    with pytest.raises(WorkflowFailureError):
                        await asyncio.wait_for(denied_handle.result(), timeout=20)
                    return denied.id

    denied_id = asyncio.run(finish_after_restart())
    with psycopg.connect(source_database, autocommit=True) as connection:
        repository = JobRepository(connection)
        verified = repository.get(job.id)
        assert verified.job == job
        assert str(verified.temporal_run_id) == first_run
        assert verified.status is JobStatus.SUCCEEDED
        assert verified.result == source.revision.original
        denied_state = repository.get(denied_id)
        assert denied_state.status is JobStatus.FAILED
        assert denied_state.failure_code == "source_access_denied"
