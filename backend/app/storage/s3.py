"""S3-compatible private object storage for locally deployed Silo/MinIO."""

from threading import Lock
from typing import Protocol, TypedDict, cast

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]
from botocore.exceptions import ClientError  # type: ignore[import-untyped]


class StorageUnavailableError(RuntimeError):
    """Raised when a private object cannot be read or written safely."""


class ObjectBody(Protocol):
    def read(self, amt: int) -> bytes: ...

    def close(self) -> None: ...


class StoredObject(TypedDict):
    Body: ObjectBody
    ContentLength: int


class S3CompatibleClient(Protocol):
    """Small typed surface used from the boto3 S3 client."""

    def head_bucket(self, *, Bucket: str) -> object: ...

    def create_bucket(self, *, Bucket: str) -> object: ...

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        CacheControl: str,
    ) -> object: ...

    def get_object(self, *, Bucket: str, Key: str) -> StoredObject: ...

    def generate_presigned_url(
        self, ClientMethod: str, *, Params: dict[str, str], ExpiresIn: int
    ) -> str: ...


class S3ObjectStore:
    """Store private objects and create the configured bucket when first used."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        region: str,
        addressing_style: str = "auto",
    ) -> None:
        self._bucket = bucket
        self._client = cast(
            S3CompatibleClient,
            boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": addressing_style},
                    connect_timeout=5,
                    read_timeout=10,
                ),
            ),
        )
        self._ready = False
        self._lock = Lock()

    def _ensure_bucket(self) -> None:
        if self._ready:
            return
        with self._lock:
            if self._ready:
                return
            try:
                self._client.head_bucket(Bucket=self._bucket)
            except ClientError as exc:
                error = exc.response.get("Error", {})
                code = error.get("Code") if isinstance(error, dict) else None
                if code not in {"404", "NoSuchBucket", "NotFound"}:
                    raise StorageUnavailableError("Private image storage is unavailable.") from exc
                try:
                    self._client.create_bucket(Bucket=self._bucket)
                except ClientError as create_exc:
                    create_error = create_exc.response.get("Error", {})
                    create_code = (
                        create_error.get("Code") if isinstance(create_error, dict) else None
                    )
                    if create_code not in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
                        raise StorageUnavailableError(
                            "Private image storage is unavailable."
                        ) from create_exc
                except Exception as create_exc:
                    raise StorageUnavailableError(
                        "Private image storage is unavailable."
                    ) from create_exc
            except Exception as exc:
                raise StorageUnavailableError("Private image storage is unavailable.") from exc
            self._ready = True

    def put_private(self, *, key: str, body: bytes, content_type: str) -> None:
        """Upload bytes without a public ACL or PHI-bearing object metadata."""

        self._ensure_bucket()
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=body,
                ContentType=content_type,
                CacheControl="private, no-store",
            )
        except Exception as exc:
            raise StorageUnavailableError("Private image storage is unavailable.") from exc

    def get_private(self, *, key: str, size_bytes: int) -> bytes:
        """Read a previously validated image and enforce its recorded byte length."""

        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
            body = response["Body"]
            try:
                if response["ContentLength"] != size_bytes:
                    raise StorageUnavailableError("Stored image length has changed.")
                contents = body.read(size_bytes + 1)
            finally:
                body.close()
        except StorageUnavailableError:
            raise
        except Exception as exc:
            raise StorageUnavailableError("Private image storage is unavailable.") from exc
        if len(contents) != size_bytes:
            raise StorageUnavailableError("Stored image length has changed.")
        return contents

    def signed_get_url(self, *, key: str, expires_in: int) -> str:
        try:
            return self._client.generate_presigned_url(
                "get_object", Params={"Bucket": self._bucket, "Key": key}, ExpiresIn=expires_in
            )
        except Exception as exc:
            raise StorageUnavailableError("Private image storage is unavailable.") from exc
