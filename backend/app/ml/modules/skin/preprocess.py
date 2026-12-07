"""Skin image preprocessing matching the checked training notebook."""

from __future__ import annotations

from typing import Protocol, cast

import numpy as np
from numpy.typing import NDArray


class TensorFlowImageApi(Protocol):
    """Small typed surface for the TensorFlow image functions used here."""

    float32: object

    def convert_to_tensor(self, value: NDArray[np.uint8], *, dtype: object) -> object: ...

    def expand_dims(self, value: object, axis: int) -> object: ...

    @property
    def image(self) -> TensorFlowImageResize: ...


class TensorFlowImageResize(Protocol):
    """Small typed surface for ``tf.image.resize``."""

    def resize(self, value: object, size: tuple[int, int]) -> object: ...


def prepare_rgb_image(
    image: object,
    *,
    target_size: tuple[int, int],
    tf: object,
) -> object:
    """Validate an HWC RGB array and resize it to float32 RGB in 0..255."""

    if not isinstance(image, np.ndarray):
        raise ValueError("Skin inference requires a decoded RGB image array.")
    if image.ndim != 3 or image.shape[2] != 3 or image.shape[0] < 1 or image.shape[1] < 1:
        raise ValueError("Skin inference requires a non-empty HWC RGB image.")
    if image.dtype != np.uint8:
        raise ValueError("Skin image pixels must be uint8 RGB values.")

    tf_api = cast(TensorFlowImageApi, tf)
    tensor = tf_api.convert_to_tensor(image, dtype=tf_api.float32)
    resized = tf_api.image.resize(tensor, target_size)
    return tf_api.expand_dims(resized, axis=0)
