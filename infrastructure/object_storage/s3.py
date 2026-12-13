"""Store exact original bytes in a private S3-compatible bucket."""

from base64 import b64encode
from contextlib import closing

from botocore.client import BaseClient
from botocore.exceptions import ClientError

from core.knowledge_model.source import OriginalContent, SourceIntegrityError

_MAX_CONDITIONAL_ATTEMPTS = 3


class S3OriginalStore:
    def __init__(self, client: BaseClient, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def put(self, fingerprint: OriginalContent, original: bytes) -> None:
        fingerprint.verify(original)
        checksum = b64encode(bytes.fromhex(fingerprint.sha256)).decode("ascii")
        for attempt in range(_MAX_CONDITIONAL_ATTEMPTS):
            try:
                self._client.put_object(
                    Bucket=self._bucket,
                    Key=fingerprint.object_key,
                    Body=original,
                    ContentLength=fingerprint.byte_count,
                    ChecksumSHA256=checksum,
                    IfNoneMatch="*",
                )
            except ClientError as error:
                if error.response["ResponseMetadata"]["HTTPStatusCode"] == 412:
                    self.get(fingerprint)
                    return
                if (
                    error.response["Error"]["Code"] != "ConditionalRequestConflict"
                    or attempt == _MAX_CONDITIONAL_ATTEMPTS - 1
                ):
                    raise
            else:
                return

    def get(self, fingerprint: OriginalContent) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=fingerprint.object_key)
        with closing(response["Body"]) as body:
            if response["ContentLength"] != fingerprint.byte_count:
                raise SourceIntegrityError("Stored object length does not match the revision")
            original = body.read()
        fingerprint.verify(original)
        return original
