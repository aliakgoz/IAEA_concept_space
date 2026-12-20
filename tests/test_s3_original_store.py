from base64 import b64encode
from io import BytesIO

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from core.knowledge_model.source import OriginalContent, SourceIntegrityError
from infrastructure.object_storage.s3 import S3OriginalStore


@pytest.fixture
def s3_client():
    return boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )


@pytest.mark.parametrize("conflict", ["PreconditionFailed", "ConditionalRequestConflict"])
def test_conditional_put_verifies_duplicate_or_retries_conflict(s3_client, original, conflict):
    fingerprint = OriginalContent.from_bytes(original)
    destination = {"Bucket": "originals", "Key": fingerprint.object_key}
    put_fields = {
        **destination,
        "Body": original,
        "ContentLength": len(original),
        "ChecksumSHA256": b64encode(bytes.fromhex(fingerprint.sha256)).decode("ascii"),
        "IfNoneMatch": "*",
    }
    with Stubber(s3_client) as stub:
        status = 412 if conflict == "PreconditionFailed" else 409
        stub.add_client_error("put_object", conflict, http_status_code=status, expected_params=put_fields)
        if status == 412:
            body = StreamingBody(BytesIO(original), len(original))
            stub.add_response("get_object", {"Body": body, "ContentLength": len(original)}, destination)
        else:
            stub.add_response("put_object", {}, put_fields)

        S3OriginalStore(s3_client, "originals").put(fingerprint, original)
        stub.assert_no_pending_responses()


def test_read_checks_hash_even_when_length_matches(s3_client, original):
    fingerprint = OriginalContent.from_bytes(original)
    changed_bytes = BytesIO(b"X" + original[1:])
    with Stubber(s3_client) as stub:
        stub.add_response(
            "get_object",
            {"Body": StreamingBody(changed_bytes, len(original)), "ContentLength": len(original)},
            {"Bucket": "originals", "Key": fingerprint.object_key},
        )
        with pytest.raises(SourceIntegrityError, match="fingerprint"):
            S3OriginalStore(s3_client, "originals").get(fingerprint)
        stub.assert_no_pending_responses()
    assert changed_bytes.closed


def test_storage_access_errors_propagate(s3_client, original):
    fingerprint = OriginalContent.from_bytes(original)
    with Stubber(s3_client) as stub:
        stub.add_client_error("put_object", "AccessDenied", http_status_code=403)
        with pytest.raises(ClientError, match="AccessDenied"):
            S3OriginalStore(s3_client, "originals").put(fingerprint, original)
        stub.assert_no_pending_responses()
