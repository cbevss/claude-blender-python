#!/usr/bin/env python3
"""Lay rendered frames out as a labelled contact sheet, or join them into a looping GIF.

    python frame_sheet.py out/*.png --sheet sheet.png --columns 3
    python frame_sheet.py out/frames --gif preview.gif --fps 12

Needs Pillow. Inputs are files or folders; folders contribute their PNGs in name order.
A batch that "passed" still has to be looked at: this makes that one image.
"""
from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path


def collect(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            files += sorted(path.glob("*.png"))
        elif path.is_file():
            files.append(path)
        else:  # cmd.exe and PowerShell do not expand wildcards
            matches = sorted(Path(m) for m in glob.glob(item))
            if not matches:
                raise ValueError(f"nothing matches {item}")
            files += matches
    if not files:
        raise ValueError("no PNG files found")
    return files


def grid(count: int, columns: int, cell: tuple[int, int], gap: int, label: int):
    """Sheet size and the top-left corner of each cell."""
    columns = max(1, min(columns, count))
    rows = -(-count // columns)
    width = columns * cell[0] + (columns + 1) * gap
    height = rows * (cell[1] + label) + (rows + 1) * gap
    spots = [(gap + (i % columns) * (cell[0] + gap), gap + (i // columns) * (cell[1] + label + gap))
             for i in range(count)]
    return (width, height), spots


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contact sheet or GIF from rendered frames.")
    parser.add_argument("inputs", nargs="+", help="PNG files, wildcards or folders")
    parser.add_argument("--sheet", type=Path, help="write a contact sheet PNG")
    parser.add_argument("--gif", type=Path, help="write a looping GIF")
    parser.add_argument("--columns", type=int, default=3)
    parser.add_argument("--width", type=int, default=320, help="width of each cell or GIF frame")
    parser.add_argument("--fps", type=float, default=12.0)
    parser.add_argument("--colors", type=int, default=128, help="GIF palette size, 2 to 256")
    ns = parser.parse_args(argv)
    if not (ns.sheet or ns.gif):
        parser.error("give --sheet, --gif or both")
    if ns.width < 16 or ns.fps <= 0 or not 2 <= ns.colors <= 256:
        parser.error("width must be >= 16, fps > 0 and colors 2..256")
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("frame_sheet: Pillow is required (python -m pip install pillow)", file=sys.stderr)
        return 2
    try:
        files = collect(ns.inputs)
        frames = []
        for path in files:
            with Image.open(path) as image:
                height = max(1, round(image.height * ns.width / image.width))
                frames.append(image.convert("RGB").resize((ns.width, height), Image.Resampling.LANCZOS))
    except (OSError, ValueError) as problem:
        print(f"frame_sheet: {problem}", file=sys.stderr)
        return 1
    if ns.sheet:
        cell = (ns.width, max(f.height for f in frames))
        size, spots = grid(len(frames), ns.columns, cell, 8, 18)
        sheet = Image.new("RGB", size, (24, 25, 27))
        draw = ImageDraw.Draw(sheet)
        for frame, path, (x, y) in zip(frames, files, spots):
            sheet.paste(frame, (x, y))
            draw.text((x + 2, y + cell[1] + 3), path.stem, fill=(220, 220, 220))
        ns.sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(ns.sheet, optimize=True)
        print(f"{ns.sheet.name}: {len(frames)} frames, {size[0]}x{size[1]}")
    if ns.gif:
        palette = [f.quantize(ns.colors, dither=Image.Dither.NONE) for f in frames]
        ns.gif.parent.mkdir(parents=True, exist_ok=True)
        palette[0].save(ns.gif, save_all=True, append_images=palette[1:], loop=0,
                        duration=round(1000 / ns.fps), optimize=True)
        print(f"{ns.gif.name}: {len(frames)} frames, {ns.gif.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
