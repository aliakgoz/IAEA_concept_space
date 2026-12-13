"""Records for durable source verification jobs."""

from enum import StrEnum
from uuid import UUID

from core.knowledge_model.records import IdentifiedRecord, Record, RecordKey, record_id
from core.knowledge_model.source import OriginalContent


class VerificationJob(IdentifiedRecord):
    key: RecordKey
    revision_id: UUID
    principal_id: UUID
    task_queue: RecordKey = "nroks-source-verification"

    @property
    def id(self) -> UUID:
        return record_id("source-verification", self.key)

    @property
    def workflow_id(self) -> str:
        return f"source-verification-{self.id}"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class VerificationState(Record):
    job: VerificationJob
    status: JobStatus
    temporal_run_id: UUID | None = None
    result: OriginalContent | None = None
    failure_code: str | None = None
