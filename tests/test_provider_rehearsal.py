"""No live endpoints. REST termination and the limited network-volume API are separate."""

import hashlib
from io import BytesIO

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber
from pydantic import ValidationError

from core.knowledge_model.source import SourceIntegrityError
from infrastructure.embedding_checkpoint import EmbeddingShards
from infrastructure.provider_rehearsal import Scenario, rehearse


def check_scratch_round_trip(client, volume, payload):
    """Only for the offline S3 contract fixture. A successful round trip is never a checkpoint."""
    key = "scratch/" + hashlib.sha256(payload).hexdigest()
    client.put_object(Bucket=volume, Key=key, Body=payload)
    header = client.head_object(Bucket=volume, Key=key)
    copy = client.get_object(Bucket=volume, Key=key)
    with copy["Body"] as stream:
        raw = stream.read(len(payload)+1)
    if len(payload) != header["ContentLength"] or raw != payload:
        raise SourceIntegrityError("Scratch copy differs")
    return "scratch_only"


def test_network_volume_round_trip_is_not_durable_versioning():
    payload = b"self-authored offline example"
    volume = "test-volume"
    key = "scratch/" + hashlib.sha256(payload).hexdigest()
    client = boto3.client("s3", endpoint_url="https://storage.invalid", region_name="us-east-1",
                          aws_access_key_id="dummy", aws_secret_access_key="dummy")
    params = {"Bucket": volume, "Key": key}
    with Stubber(client) as stub:
        for content in (payload, bytes(len(payload))):
            stub.add_response("put_object", {}, {**params, "Body": payload})
            stub.add_response("head_object", {"ContentLength": len(content)}, params)
            stub.add_response("get_object", {"ContentLength": len(content),
                                             "Body": StreamingBody(BytesIO(content), len(content))}, params)
        stub.add_client_error("get_bucket_versioning", "NotImplemented", http_status_code=501,
                              expected_params={"Bucket": volume})
        assert check_scratch_round_trip(client, volume, payload) == "scratch_only"
        with pytest.raises(SourceIntegrityError):
            check_scratch_round_trip(client, volume, payload)
        with pytest.raises(ClientError):
            EmbeddingShards(client, volume)
        stub.assert_no_pending_responses()
    client.close()


def scenario(**overrides):
    data = dict(reason="queue_empty", rate_micros_hour=360000, max_seconds=3600, lag_seconds=20,
                billing_step=60, limit_micros=372000, persistent_micros=5000, overhead_micros=1000,
                saved=True)
    return Scenario(**{**data, **overrides})


@pytest.mark.parametrize("reason", ["queue_empty", "idle", "cap", "deadline", "failure"])
def test_stopping_compute_does_not_prove_cost_closure(reason):
    ack = rehearse(scenario(reason=reason))
    assert ack.methods == ("GET", "DELETE", "GET")
    assert (ack.state, ack.hold_micros, ack.recorded_micros) == ("billing_pending", 372000, None)
    paid = rehearse(scenario(reason=reason, final_compute_micros=360000))
    assert (paid.state, paid.recorded_micros, paid.hold_micros) == ("reconciled_simulation", 366000, 0)
    assert ack.external_micros == paid.external_micros == 0


@pytest.mark.parametrize("overrides,state,methods", [
    ({"limit_micros": 371999}, "decline_start", ()),
    ({"locked": True}, "operator_review", ("GET",)),
    ({"pod_matches": False}, "operator_review", ("GET",)),
    ({"saved": False}, "protect_unconfirmed_work", ("GET",)),
    ({"reply": "missing"}, "termination_unknown", ("GET", "DELETE")),
    ({"reply": "unexpected"}, "termination_unknown", ("GET", "DELETE")),
    ({"reply": "forbidden"}, "termination_unknown", ("GET", "DELETE")),
    ({"reply": "timeout"}, "termination_unknown", ("GET", "DELETE")),
    ({"still_present": True}, "termination_unknown", ("GET", "DELETE", "GET")),
])
def test_failures_never_clear_live_hold(overrides, state, methods):
    result = rehearse(scenario(**overrides, final_compute_micros=0))
    assert (result.state, result.methods, result.external_micros) == (state, methods, 0)
    assert result.recorded_micros is None
    assert result.hold_micros == (372000 if methods else 0)


def test_simulated_overrun_keeps_the_larger_amount_and_validates_inputs():
    result = rehearse(scenario(final_compute_micros=400000))
    assert result.state == "overrun" and result.hold_micros == result.recorded_micros == 406000
    with pytest.raises(ValidationError):
        scenario(limit_micros=True)
    with pytest.raises(ValidationError):
        scenario(final_compute_micros=-1)
