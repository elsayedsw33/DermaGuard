"""Validate and privately store module-approved case images."""

import asyncio
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import Settings, get_settings
from app.ml.adapters.raster import SanitizedImage, maximum_image_bytes, sanitize_image
from app.ml.registry import read_module_manifest
from app.models.cases import CaseImage
from app.storage.s3 import S3ObjectStore, StorageUnavailableError


@dataclass(frozen=True, slots=True)
class DemoImageInput:
    max_bytes: int
    mime_types: list[str]
    required_for_paid_demo: bool


@dataclass(frozen=True, slots=True)
class StoredImageMetadata:
    """Non-sensitive image fields ready for the tenant-scoped image repository."""

    storage_key: str
    sha256: str
    width: int
    height: int
    size_bytes: int
    mime: str


@lru_cache(maxsize=4)
def _get_object_store(
    endpoint: str,
    bucket: str,
    access_key: str,
    secret_key: str,
    region: str,
    addressing_style: str,
) -> S3ObjectStore:
    return S3ObjectStore(
        endpoint_url=endpoint,
        bucket=bucket,
        access_key=access_key,
        secret_key=secret_key,
        region=region,
        addressing_style=addressing_style,
    )


@lru_cache(maxsize=8)
def _input_config(module_code: str) -> Mapping[str, object]:
    manifest = read_module_manifest(module_code)
    input_config = manifest.get("input")
    if not isinstance(input_config, Mapping) or input_config.get("type") != "rgb_image":
        raise RuntimeError("Diagnostic module input configuration is invalid.")
    return input_config


def _sanitize(contents: bytes, module_code: str) -> SanitizedImage:
    return sanitize_image(contents, input_config=_input_config(module_code))


def demo_image_input(module_code: str, settings: Settings) -> DemoImageInput | None:
    if module_code not in settings.demo_image_modules:
        return None
    config = _input_config(module_code)
    formats = config.get("formats")
    if not isinstance(formats, list) or not all(isinstance(value, str) for value in formats):
        raise RuntimeError("Diagnostic module image formats are invalid.")
    return DemoImageInput(
        maximum_image_bytes(config),
        [f"image/{value}" for value in formats],
        config.get("required_for_paid_demo") is True,
    )


async def store_case_image(contents: bytes, *, module_code: str) -> StoredImageMetadata:
    """Sanitize an image and store it under a random key in the private bucket."""

    sanitized = await prepare_case_image(contents, module_code=module_code)
    await put_prepared_image(sanitized, settings=get_settings())
    return StoredImageMetadata(
        storage_key=sanitized.storage_key,
        sha256=sanitized.sha256,
        width=sanitized.width,
        height=sanitized.height,
        size_bytes=sanitized.size_bytes,
        mime=sanitized.mime,
    )


async def prepare_case_image(contents: bytes, *, module_code: str) -> SanitizedImage:
    return await asyncio.to_thread(_sanitize, contents, module_code)


async def put_prepared_image(sanitized: SanitizedImage, *, settings: Settings) -> None:
    """Write the prepared bytes after their database references have been staged."""

    store = _configured_store(settings)
    await asyncio.to_thread(
        store.put_private,
        key=sanitized.storage_key,
        body=sanitized.contents,
        content_type=sanitized.mime,
    )


def _configured_store(settings: Settings, *, signed_read: bool = False) -> S3ObjectStore:
    endpoint = settings.s3_endpoint
    if signed_read and settings.s3_signed_read_endpoint is not None:
        endpoint = settings.s3_signed_read_endpoint
    return _get_object_store(
        endpoint,
        settings.s3_bucket,
        settings.s3_access_key,
        settings.s3_secret_key.get_secret_value(),
        settings.s3_region,
        settings.s3_addressing_style,
    )


def _read_verified_image(image: CaseImage, settings: Settings) -> bytes:
    contents = _configured_store(settings).get_private(
        key=image.storage_key, size_bytes=image.size_bytes
    )
    if image.sha256 is None or hashlib.sha256(contents).hexdigest() != image.sha256:
        raise StorageUnavailableError("Stored image did not pass its integrity check.")
    return contents


async def read_case_image(image: CaseImage, *, settings: Settings) -> bytes:
    return await asyncio.to_thread(_read_verified_image, image, settings)


async def sign_case_image(image: CaseImage, *, settings: Settings) -> str:
    return await asyncio.to_thread(
        _configured_store(settings, signed_read=True).signed_get_url,
        key=image.storage_key,
        expires_in=settings.signed_url_seconds,
    )
