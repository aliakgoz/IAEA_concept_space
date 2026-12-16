"""Temporal orchestration for checking an archived original."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

from core.verification_policy import ATTEMPTS, TIMEOUT_SECONDS

VERIFY_SOURCE_ACTIVITY = "nroks.verify_source.v1"
FAIL_VERIFICATION_ACTIVITY = "nroks.fail_verification.v1"
_RETRY = RetryPolicy(maximum_attempts=ATTEMPTS)


@workflow.defn(name="nroks.source_verification.v1")
class SourceVerificationWorkflow:
    @workflow.run
    async def run(self, job_id: str) -> str:
        try:
            return await workflow.execute_activity(
                VERIFY_SOURCE_ACTIVITY,
                job_id,
                result_type=str,
                start_to_close_timeout=timedelta(seconds=TIMEOUT_SECONDS),
                retry_policy=_RETRY,
            )
        except ActivityError:
            finished = await workflow.execute_activity(
                FAIL_VERIFICATION_ACTIVITY,
                job_id,
                result_type=bool,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=_RETRY,
            )
            if finished:
                return job_id
            raise
