"""Synthetic checks for image validation, metadata removal, and private storage."""

import asyncio
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from app.core.config import Settings
from app.ml.adapters.raster import ImageValidationError, sanitize_image
from app.ml.registry import read_module_manifest
from app.models.cases import CaseImage
from app.services.images import sign_case_image
from app.storage.s3 import S3ObjectStore
from PIL import Image

_INPUT_CONFIG: dict[str, object] = {
    "formats": ["jpeg", "png", "webp"],
    "maximum_size_mb": 1,
    "maximum_pixels": 500_000,
    "minimum_dimensions": [224, 224],
}


def _image_bytes(*, image_format: str = "JPEG", size: tuple[int, int] = (300, 300)) -> bytes:
    image = Image.new("RGB", size, color=(90, 120, 140))
    output = BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


def test_jpeg_is_decoded_reencoded_and_exif_removed() -> None:
    image = Image.new("RGB", (300, 300), color=(90, 120, 140))
    exif = Image.Exif()
    exif[271] = "Synthetic Camera"
    source = BytesIO()
    image.save(source, format="JPEG", exif=exif, comment=b"Synthetic test comment")

    result = sanitize_image(source.getvalue(), input_config=_INPUT_CONFIG)

    with Image.open(BytesIO(result.contents)) as sanitized:
        assert sanitized.format == "JPEG"
        assert sanitized.getexif() == {}
        assert sanitized.info.get("exif") is None
        assert "comment" not in sanitized.info
    assert result.mime == "image/jpeg"
    assert result.size_bytes == len(result.contents)
    assert len(result.sha256) == 64
    assert result.storage_key.endswith(".jpg")
    assert len(result.storage_key.split(".")[0]) == 64


def test_png_format_is_detected_from_bytes_and_kept() -> None:
    source = BytesIO()
    Image.new("RGB", (300, 300), (90, 120, 140)).save(
        source, format="PNG", icc_profile=b"Synthetic test profile"
    )
    result = sanitize_image(source.getvalue(), input_config=_INPUT_CONFIG)

    assert result.mime == "image/png"
    assert result.storage_key.endswith(".png")
    with Image.open(BytesIO(result.contents)) as sanitized:
        assert "icc_profile" not in sanitized.info


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        (b"not an image", "invalid or unsafe"),
        (_image_bytes(size=(100, 100)), "below the module minimum"),
        (_image_bytes(size=(800, 800)), "pixel limit"),
    ],
)
def test_invalid_or_oversized_images_are_rejected(contents: bytes, message: str) -> None:
    with pytest.raises(ImageValidationError, match=message):
        sanitize_image(contents, input_config=_INPUT_CONFIG)


def test_upload_size_limit_is_checked_before_decode() -> None:
    config = {**_INPUT_CONFIG, "maximum_size_mb": 0.000001}

    with pytest.raises(ImageValidationError, match="size limit"):
        sanitize_image(_image_bytes(), input_config=config)


class _StorageClient:
    def __init__(self) -> None:
        self.arguments: dict[str, object] = {}

    def put_object(self, **kwargs: object) -> None:
        self.arguments = kwargs


def test_private_storage_uses_random_key_and_never_sets_public_acl() -> None:
    store = object.__new__(S3ObjectStore)
    store._bucket = "dermaguard-private"
    store._ready = True
    store._client = _StorageClient()
    image = sanitize_image(_image_bytes(), input_config=_INPUT_CONFIG)

    store.put_private(key=image.storage_key, body=image.contents, content_type=image.mime)

    assert store._client.arguments["Bucket"] == "dermaguard-private"
    assert store._client.arguments["Key"] == image.storage_key
    assert store._client.arguments["Body"] == image.contents
    assert store._client.arguments["CacheControl"] == "private, no-store"
    assert "ACL" not in store._client.arguments


def test_virtual_hosted_bucket_uses_the_bucket_name_in_the_signed_host() -> None:
    store = S3ObjectStore(
        endpoint_url="https://storage.example.invalid",
        bucket="fictional-private-bucket",
        access_key="example-access-key",
        secret_key="example-secret-key",
        region="auto",
        addressing_style="virtual",
    )
    url = urlsplit(store.signed_get_url(key="synthetic.png", expires_in=60))
    assert url.hostname == "fictional-private-bucket.storage.example.invalid"
    assert url.path == "/synthetic.png"


def test_signed_image_uses_the_configured_browser_origin() -> None:
    settings = Settings(
        s3_endpoint="http://storage.internal:9000",
        s3_signed_read_endpoint="https://demo.example.invalid",
        s3_bucket="fictional-private-bucket",
        s3_addressing_style="path",
    )
    image = CaseImage(storage_key="synthetic.png")

    url = urlsplit(asyncio.run(sign_case_image(image, settings=settings)))

    assert url.scheme == "https"
    assert url.netloc == "demo.example.invalid"
    assert url.path == "/fictional-private-bucket/synthetic.png"
    signature = parse_qs(url.query)
    assert signature["X-Amz-Expires"] == ["60"]
    assert signature["X-Amz-SignedHeaders"] == ["host"]


def test_mri_accepts_opaque_rgba_exports_and_rejects_transparency() -> None:
    config = read_module_manifest("brain_mri")["input"]
    assert isinstance(config, dict)
    pixels = Image.new("RGBA", (120, 120), (90, 90, 90, 255))
    output = BytesIO()
    pixels.save(output, format="PNG")
    uploaded = sanitize_image(output.getvalue(), input_config=config)
    with Image.open(BytesIO(uploaded.contents)) as decoded:
        assert decoded.mode == "RGB"
    pixels.putpixel((1, 1), (90, 90, 90, 128))
    transparent = BytesIO()
    pixels.save(transparent, format="PNG")
    with pytest.raises(ImageValidationError, match="transparency"):
        sanitize_image(transparent.getvalue(), input_config=config)
