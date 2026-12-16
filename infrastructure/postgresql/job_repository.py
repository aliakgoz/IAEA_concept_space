"""Persist source verification requests and terminal receipts."""

from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from core.jobs import JobStatus, VerificationJob, VerificationState
from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.postgresql.records import insert_record


class JobRepository:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def register(self, job: VerificationJob) -> VerificationState:
        job = VerificationJob.model_validate_json(job.model_dump_json())
        for dependency_id in job.dependencies:
            dependency = self.get(dependency_id)
            if (dependency is None or dependency.status is not JobStatus.SUCCEEDED
                    or dependency.job.principal_id != job.principal_id):
                raise ValueError("Verification needs completed dependencies for the same principal")
        insert_record(self._connection, "verification_job", job)
        return self._require_job(job.id)

    def bind_run(self, job_id: UUID, run_id: UUID) -> None:
        self._connection.execute(
            """
            UPDATE esku.verification_job SET temporal_run_id = %s
            WHERE id = %s AND temporal_run_id IS NULL
            """,
            (run_id, job_id),
        )
        if self._require_job(job_id).temporal_run_id != run_id:
            raise SourceIntegrityError("A different Temporal run is already bound to this job")

    def get(self, job_id: UUID) -> VerificationState | None:
        row = self._connection.execute(
            """
            SELECT record::text, status, result::text, failure_code, temporal_run_id
            FROM esku.verification_job WHERE id = %s
            """,
            (job_id,),
        ).fetchone()
        if row is None:
            return None
        job = VerificationJob.model_validate_json(row[0])
        if job.id != job_id:
            raise SourceIntegrityError("Stored job identity does not match its key")
        result = OriginalContent.model_validate_json(row[2]) if row[2] is not None else None
        return VerificationState(
            job=job, status=JobStatus(row[1]), result=result, failure_code=row[3], temporal_run_id=row[4]
        )

    def begin(self, job_id: UUID) -> VerificationState:
        self._connection.execute(
            "UPDATE esku.verification_job SET status = 'running' WHERE id = %s AND status = 'pending'",
            (job_id,),
        )
        return self._require_job(job_id)

    def complete(self, job_id: UUID, result: OriginalContent) -> VerificationState:
        self._connection.execute(
            """
            UPDATE esku.verification_job
            SET status = 'succeeded', result = %s, finished_at = CURRENT_TIMESTAMP
            WHERE id = %s AND status = 'running'
            """,
            (Jsonb(result.model_dump(mode="json")), job_id),
        )
        state = self._require_job(job_id)
        if state.status is not JobStatus.SUCCEEDED or state.result != result:
            raise SourceIntegrityError("The job cannot accept this verification receipt")
        return state

    def fail(self, job_id: UUID, failure_code: str) -> VerificationState:
        self._connection.execute(
            """
            UPDATE esku.verification_job
            SET status = 'failed', failure_code = %s, finished_at = CURRENT_TIMESTAMP
            WHERE id = %s AND status IN ('pending', 'running')
            """,
            (failure_code, job_id),
        )
        return self._require_job(job_id)

    def _require_job(self, job_id: UUID) -> VerificationState:
        state = self.get(job_id)
        if state is None:
            raise LookupError("Verification job does not exist")
        return state
