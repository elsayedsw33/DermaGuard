"""Match the notebook's evaluation generator for 2D MRI image exports."""

import numpy as np
from numpy.typing import NDArray
from PIL import Image


def prepare_slice(image: object, *, dimensions: tuple[int, int]) -> NDArray[np.float32]:
    if (
        not isinstance(image, np.ndarray)
        or image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
        or min(image.shape[:2]) < 1
    ):
        raise ValueError("MRI inference requires one decoded RGB image.")
    height, width = dimensions
    resized = Image.fromarray(image).resize((width, height), Image.Resampling.NEAREST)
    return np.asarray(resized, dtype=np.float32)[None, ...] * np.float32(1 / 255)
