"""Generate unmistakably synthetic PNG examples for local demo walkthroughs."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

_SIZE = 512
_GLYPHS = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    " ": ("00000",) * 7,
}


def _chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def _rectangle(
    pixels: bytearray,
    *,
    left: int,
    top: int,
    right: int,
    bottom: int,
    color: tuple[int, int, int],
) -> None:
    for y in range(max(0, top), min(_SIZE, bottom)):
        for x in range(max(0, left), min(_SIZE, right)):
            offset = (y * _SIZE + x) * 3
            pixels[offset : offset + 3] = bytes(color)


def _watermark(pixels: bytearray) -> None:
    _rectangle(pixels, left=0, top=395, right=_SIZE, bottom=_SIZE, color=(20, 28, 48))
    for row, text in ((407, "SYNTHETIC"), (447, "NOT MEDICAL")):
        scale = 4
        glyph_width = 5 * scale
        gap = scale
        total_width = len(text) * (glyph_width + gap) - gap
        start_x = (_SIZE - total_width) // 2
        for character_index, character in enumerate(text):
            glyph = _GLYPHS[character]
            x_origin = start_x + character_index * (glyph_width + gap)
            for glyph_y, line in enumerate(glyph):
                for glyph_x, bit in enumerate(line):
                    if bit == "1":
                        _rectangle(
                            pixels,
                            left=x_origin + glyph_x * scale,
                            top=row + glyph_y * scale,
                            right=x_origin + (glyph_x + 1) * scale,
                            bottom=row + (glyph_y + 1) * scale,
                            color=(255, 255, 255),
                        )


def _make_image(
    background: tuple[int, int, int], ring: tuple[int, int, int], core: tuple[int, int, int]
) -> bytes:
    pixels = bytearray(background * (_SIZE * _SIZE))
    center = (_SIZE // 2, 220)
    for y in range(95, 350):
        for x in range(100, 412):
            nx = (x - center[0]) / 140
            ny = (y - center[1]) / 112
            distance = nx * nx + ny * ny
            if distance < 1:
                color = ring if distance > 0.36 else core
                offset = (y * _SIZE + x) * 3
                pixels[offset : offset + 3] = bytes(color)
    _watermark(pixels)
    rows = b"".join(b"\x00" + pixels[y * _SIZE * 3 : (y + 1) * _SIZE * 3] for y in range(_SIZE))
    header = struct.pack(">IIBBBBB", _SIZE, _SIZE, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )


def main() -> None:
    output_dir = Path(__file__).resolve().parents[1] / "docs" / "demo" / "images"
    output_dir.mkdir(parents=True, exist_ok=True)
    samples = {
        "synthetic-lesion-example-01.png": ((244, 216, 196), (225, 80, 145), (88, 39, 96)),
        "synthetic-lesion-example-02.png": ((206, 233, 229), (35, 169, 171), (43, 68, 122)),
    }
    for file_name, palette in samples.items():
        (output_dir / file_name).write_bytes(_make_image(*palette))
    print(f"Generated {len(samples)} clearly marked synthetic demo images in {output_dir}.")


if __name__ == "__main__":
    main()
