"""Runpod v2-shaped offline rehearsal. No credentials, arbitrary URLs or live transports."""

from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import Field

from core.knowledge_model.records import Record

# Deliberately non-routable. The transport below always handles every request.
_ORIGIN = "https://runpod.invalid"
_ID = "offlinepod"
_PATH = "/v2/pods/" + _ID


class Scenario(Record):
    reason: Literal["queue_empty", "deadline", "idle", "cap", "failure"]
    rate_micros_hour: int = Field(gt=0, le=10**12)
    max_seconds: int = Field(ge=1, le=86400)
    lag_seconds: int = Field(ge=0, le=3600)
    billing_step: int = Field(ge=1, le=3600)
    overhead_micros: int = Field(default=0, ge=0, le=10**12)
    limit_micros: int = Field(ge=0, le=10**15)
    saved: bool
    pod_matches: bool = True
    locked: bool = False
    reply: Literal["deleted", "forbidden", "timeout", "missing", "unexpected"] = "deleted"
    still_present: bool = False
    # An independent, final simulated usage receipt. Zero is valid. None is unknown.
    final_compute_micros: int | None = Field(default=None, ge=0, le=10**15)
    persistent_micros: int = Field(default=0, ge=0, le=10**15)


@dataclass(frozen=True)
class Outcome:
    state: str
    hold_micros: int
    recorded_micros: int | None
    methods: tuple[str, ...]
    external_micros: int = 0


def rehearse(s: Scenario) -> Outcome:
    """Reserve boot through shutdown, including idle time. Never imply a real billing stop."""
    s = Scenario.model_validate(s.model_dump())
    seconds = ((s.max_seconds + s.lag_seconds + s.billing_step - 1)//s.billing_step)*s.billing_step
    hold = (seconds*s.rate_micros_hour+3599)//3600 + s.overhead_micros + s.persistent_micros
    methods = []

    def finish(state, *, reserve=hold, recorded=None):
        return Outcome(state, reserve, recorded, tuple(methods))

    if hold > s.limit_micros:
        return finish("decline_start", reserve=0)

    def offline(request):
        if request.url != httpx.URL(_ORIGIN + _PATH) or "authorization" in request.headers:
            raise AssertionError("This test only accepts its local fixture")
        methods.append(request.method)
        if request.method == "GET":
            if len(methods) > 1 and not s.still_present:
                return httpx.Response(404)
            return httpx.Response(200, json={"id": _ID if s.pod_matches else "other",
                                            "status": "RUNNING", "locked": s.locked,
                                            "actions": ["terminate"]})
        if request.method != "DELETE":
            raise AssertionError("No start, payment or deploy operation")
        if s.reply == "timeout":
            raise httpx.ReadTimeout("Simulated missing response")
        return httpx.Response({"deleted": 204, "forbidden": 403,
                               "missing": 404, "unexpected": 200}[s.reply])

    with httpx.Client(base_url=_ORIGIN, trust_env=False, transport=httpx.MockTransport(offline)) as api:
        observed = api.get(_PATH).json()
        if (observed["id"] != _ID or observed["locked"] or "terminate" not in observed["actions"]):
            return finish("operator_review")
        if not s.saved:
            return finish("protect_unconfirmed_work")
        try:
            response = api.delete(_PATH)
        except httpx.TimeoutException:
            return finish("termination_unknown")
        if response.status_code != 204 or response.content or api.get(_PATH).status_code != 404:
            return finish("termination_unknown")
        if s.final_compute_micros is None:
            return finish("billing_pending")
        actual = s.final_compute_micros + s.persistent_micros + s.overhead_micros
        if actual > hold:
            return finish("overrun", reserve=actual, recorded=actual)
        return finish("reconciled_simulation", reserve=0, recorded=actual)
