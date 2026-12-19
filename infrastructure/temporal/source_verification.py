"""Register verification jobs and implement their local Temporal activities."""

import asyncio
from uuid import UUID

from pydantic import SecretStr
from temporalio import activity
from temporalio.client import Client, WorkflowHandle
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import ApplicationError, WorkflowAlreadyStartedError

from core.jobs import JobStatus, VerificationJob
from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from core.source_traceability.archive import OriginalStore
from infrastructure.postgresql.job_repository import JobRepository
from infrastructure.postgresql.services import Service, ServiceDatabase
from workflows.source_verification import (
    FAIL_VERIFICATION_ACTIVITY, VERIFY_SOURCE_ACTIVITY, SourceVerificationWorkflow,
)


def _database(value: str | ServiceDatabase) -> ServiceDatabase:
    return ServiceDatabase(SecretStr(value)) if isinstance(value, str) else value


async def start_source_verification(
    client: Client, database_dsn: str | ServiceDatabase, job: VerificationJob
) -> WorkflowHandle[SourceVerificationWorkflow, str]:
    """Persist the request before starting its unique workflow."""
    database = _database(database_dsn)

    def register() -> UUID | None:
        with database.connect(Service.READER) as connection:
            return JobRepository(connection).register(job).temporal_run_id

    def bind_run(run_id: str) -> None:
        with database.connect(Service.READER) as connection:
            JobRepository(connection).bind_run(job.id, UUID(run_id))

    existing_run = await asyncio.to_thread(register)
    if existing_run is not None:
        return client.get_workflow_handle(job.workflow_id, run_id=str(existing_run), result_type=str)
    try:
        handle = await client.start_workflow(
            SourceVerificationWorkflow.run,
            str(job.id),
            id=job.workflow_id,
            task_queue=job.task_queue,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
    except WorkflowAlreadyStartedError as error:
        handle = client.get_workflow_handle(job.workflow_id, run_id=error.run_id, result_type=str)
    run_id = handle.first_execution_run_id or handle.run_id or (await handle.describe()).run_id
    await asyncio.to_thread(bind_run, run_id)
    return client.get_workflow_handle(job.workflow_id, run_id=run_id, result_type=str)


class VerificationActivities:
    def __init__(self, database_dsn: str | ServiceDatabase, originals: OriginalStore) -> None:
        self._database = _database(database_dsn)
        self._originals = originals

    @activity.defn(name=VERIFY_SOURCE_ACTIVITY)
    def verify_source(self, job_id: str) -> str:
        identifier = UUID(job_id)
        with self._database.connect(Service.WORKER) as connection:
            jobs = JobRepository(connection)
            state = jobs.begin(identifier)
            if state.status is JobStatus.SUCCEEDED:
                return job_id
            if state.status is JobStatus.FAILED:
                raise ApplicationError("Source verification has failed", non_retryable=True)
            (value,) = connection.execute(
                "SELECT esku.job_original(%s)::text", (identifier,)
            ).fetchone()
            if value is None:
                jobs.fail(identifier, "source_access_denied")
                raise ApplicationError("Source access denied", non_retryable=True)
            fingerprint = OriginalContent.model_validate_json(value)
            try:
                fingerprint.verify(self._originals.get(fingerprint))
            except SourceIntegrityError:
                jobs.fail(identifier, "source_integrity_failure")
                raise ApplicationError("Source failed the integrity check", non_retryable=True) from None
            jobs.complete(identifier, fingerprint)
            return job_id

    @activity.defn(name=FAIL_VERIFICATION_ACTIVITY)
    def fail_verification(self, job_id: str) -> bool:
        with self._database.connect(Service.WORKER) as connection:
            state = JobRepository(connection).fail(UUID(job_id), "activity_failed")
            return state.status is JobStatus.SUCCEEDED
