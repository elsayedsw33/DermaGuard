"""Validate, orient, and strip metadata from raster image uploads."""

from __future__ import annotations

import secrets
import warnings
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError


class ImageValidationError(ValueError):
    """Raised when image bytes do not meet the module's intake policy."""


@dataclass(frozen=True, slots=True)
class SanitizedImage:
    """Metadata and sanitized bytes for one private image object."""

    storage_key: str
    contents: bytes
    sha256: str
    width: int
    height: int
    size_bytes: int
    mime: str


_OUTPUT_FORMATS = {
    "JPEG": ("JPEG", ".jpg", "image/jpeg"),
    "PNG": ("PNG", ".png", "image/png"),
    "WEBP": ("WEBP", ".webp", "image/webp"),
}


def maximum_image_bytes(input_config: Mapping[str, object]) -> int:
    max_size_mb = input_config.get("maximum_size_mb")
    if (
        isinstance(max_size_mb, bool)
        or not isinstance(max_size_mb, (int, float))
        or max_size_mb <= 0
    ):
        raise RuntimeError("Image intake configuration is invalid.")
    return int(max_size_mb * 1024 * 1024)


def sanitize_image(contents: bytes, *, input_config: Mapping[str, object]) -> SanitizedImage:
    """Validate by decoded format, apply orientation, remove metadata, and re-encode."""

    max_bytes = maximum_image_bytes(input_config)
    max_pixels = input_config.get("maximum_pixels")
    minimum_dimensions = input_config.get("minimum_dimensions")
    configured_formats = input_config.get("formats")
    if (
        isinstance(max_pixels, bool)
        or not isinstance(max_pixels, int)
        or max_pixels <= 0
        or not isinstance(minimum_dimensions, list)
        or len(minimum_dimensions) != 2
        or not all(isinstance(value, int) and value > 0 for value in minimum_dimensions)
        or not isinstance(configured_formats, list)
        or not all(isinstance(value, str) for value in configured_formats)
    ):
        raise RuntimeError("Image intake configuration is invalid.")
    allowed_formats = {value.upper() for value in configured_formats}
    if not contents or len(contents) > max_bytes:
        raise ImageValidationError("Image is empty or exceeds the module size limit.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(contents)) as probe:
                image_format = probe.format
                probe.verify()
            if image_format not in _OUTPUT_FORMATS or image_format not in allowed_formats:
                raise ImageValidationError("Image format is not supported by this module.")
            with Image.open(BytesIO(contents)) as source:
                width, height = source.size
                min_width, min_height = minimum_dimensions
                if width < min_width or height < min_height:
                    raise ImageValidationError("Image dimensions are below the module minimum.")
                if width * height > max_pixels:
                    raise ImageValidationError("Image dimensions exceed the module pixel limit.")
                if getattr(source, "n_frames", 1) != 1:
                    raise ImageValidationError("Animated images are not supported.")
                if "A" in source.getbands() or "transparency" in source.info:
                    if input_config.get("allow_opaque_alpha") is not True or (
                        source.convert("RGBA").getchannel("A").getextrema() != (255, 255)
                    ):
                        raise ImageValidationError("Images with transparency are not supported.")
                source.load()
                oriented = ImageOps.exif_transpose(source)
                rgb_image = oriented.convert("RGB")
                rgb_image.info.clear()
                output_format, extension, mime = _OUTPUT_FORMATS[image_format]
                output = BytesIO()
                if output_format == "JPEG":
                    rgb_image.save(
                        output, format=output_format, quality=100, subsampling=0, exif=b""
                    )
                elif output_format == "WEBP":
                    rgb_image.save(output, format=output_format, lossless=True, exif=b"")
                else:
                    rgb_image.save(output, format=output_format)
                sanitized = output.getvalue()
                if len(sanitized) > max_bytes:
                    raise ImageValidationError("Sanitized image exceeds the module size limit.")
    except ImageValidationError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ImageValidationError("Image bytes are invalid or unsafe to decode.") from exc

    return SanitizedImage(
        storage_key=f"{secrets.token_hex(32)}{extension}",
        contents=sanitized,
        sha256=sha256(sanitized).hexdigest(),
        width=rgb_image.width,
        height=rgb_image.height,
        size_bytes=len(sanitized),
        mime=mime,
    )
