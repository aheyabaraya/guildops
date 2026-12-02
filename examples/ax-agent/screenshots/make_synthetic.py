"""Synthetic game screenshots for testing screenshot reading (D53, D65) without a real capture.

    python3 examples/ax-agent/screenshots/make_synthetic.py OUT_DIR

writes OUT_DIR/synthetic-reward.png (a boss reward: one item and who got it) and OUT_DIR/synthetic-power.png (a combat
power list of three characters). Every name and number is made up; the text is drawn with a built-in 5x7 pixel font,
so the script needs only the Python standard library (no Pillow, no font file). Real screenshots never go into this
repository or a model example (AGENTS.md, D70); upload these instead, e.g. on the preview:

    curl -s -b <session cookie> -H 'accept: application/json' -F kind_hint=loot \\
      -F image=@OUT_DIR/synthetic-reward.png https://<preview>/g/<guild>/screenshot
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

FONT = {  # 5x7, one string of 5 bits per row
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "10001", "11001", "10101", "10011", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    " ": ("00000",) * 7,
}

REWARD_LINES = (
    "BOSS REWARD",
    "BOSS: SYNTHETIC-BOSS",
    "ITEM: SYNTHETIC-RING X1",
    "GRADE: HERO",
    "WINNER: SYNTHETIC-ALPHA",
)
POWER_LINES = (
    "COMBAT POWER",
    "SYNTHETIC-ALPHA 152000",
    "SYNTHETIC-BRAVO 148500",
    "SYNTHETIC-CHARLIE 97000",
)


def render(lines, scale: int = 4, margin: int = 24, background: int = 24, ink: int = 235) -> bytes:
    """A grayscale PNG of `lines` (A-Z, 0-9, space, - : .), `scale` pixels per font pixel."""
    lines = [str(line).upper() for line in lines]
    for line in lines:
        missing = sorted({ch for ch in line if ch not in FONT})
        if missing:
            raise ValueError(f"no glyph for {''.join(missing)!r}")
    advance, line_height = 6 * scale, 10 * scale
    width = margin * 2 + max(len(line) for line in lines) * advance
    height = margin * 2 + len(lines) * line_height
    pixels = [bytearray([background]) * width for _ in range(height)]
    for row_index, line in enumerate(lines):
        top = margin + row_index * line_height
        for col_index, ch in enumerate(line):
            left = margin + col_index * advance
            for gy, bits in enumerate(FONT[ch]):
                for gx, bit in enumerate(bits):
                    if bit == "1":
                        for dy in range(scale):
                            row = pixels[top + gy * scale + dy]
                            start = left + gx * scale
                            row[start : start + scale] = bytes([ink]) * scale
    raw = b"".join(b"\x00" + bytes(row) for row in pixels)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)  # 8-bit grayscale
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: make_synthetic.py OUT_DIR", file=sys.stderr)
        return 2
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, lines in (("synthetic-reward.png", REWARD_LINES), ("synthetic-power.png", POWER_LINES)):
        path = out / name
        path.write_bytes(render(lines))
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
