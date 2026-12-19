"""Records for durable source verification jobs."""

from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from core.knowledge_model.records import IdentifiedRecord, Record, RecordKey, record_id
from core.knowledge_model.source import OriginalContent
from core.verification_policy import ATTEMPTS, TIMEOUT_SECONDS


class VerificationJob(IdentifiedRecord):
    key: RecordKey
    revision_id: UUID
    principal_id: UUID
    task_queue: RecordKey = "nroks-source-verification"
    dependencies: tuple[UUID, ...] = ()
    priority: Annotated[int, Field(ge=0, le=100)] = 50
    estimated_seconds: Annotated[int, Field(gt=0)] = 30
    external_tokens: Literal[0] = 0
    completion_criteria: Literal["verify_original_sha256_and_length"] = "verify_original_sha256_and_length"
    maximum_attempts: int = ATTEMPTS
    attempt_timeout_seconds: int = TIMEOUT_SECONDS

    @model_validator(mode="after")
    def check_plan(self) -> Self:
        if self.id in self.dependencies or len(set(self.dependencies)) != len(self.dependencies):
            raise ValueError("Job dependencies must be distinct and cannot include this job")
        if (self.maximum_attempts, self.attempt_timeout_seconds) != (ATTEMPTS, TIMEOUT_SECONDS):
            raise ValueError("Retry settings must match the verification workflow version")
        return self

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
