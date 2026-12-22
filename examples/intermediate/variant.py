#!/usr/bin/env python3
"""One colourway of a speaker-like product, parameterised entirely by arguments after `--`."""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from bpy_cli import run  # noqa: E402


def main(argv):
    parser = argparse.ArgumentParser(prog="variant.py", description="Render one product colourway.")
    parser.add_argument("--body", required=True, help="body colour as #RRGGBB")
    parser.add_argument("--trim", default="#c9ccd1", help="trim colour as #RRGGBB")
    parser.add_argument("--metallic-trim", type=float, default=1.0)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=48)
    ns = parser.parse_args(argv)

    import bpy_helpers as bh
    from bootstrap_scene import bootstrap, load_config

    body_colour, trim_colour = bh.hex_to_linear(ns.body), bh.hex_to_linear(ns.trim)
    config = load_config(ROOT / "templates" / "scene.json")
    config["samples"] = ns.samples
    config["camera"] = {"location": [4.2, -5.6, 3.0], "target": [0.0, 0.0, 0.78], "lens": 58.0}
    scene = bootstrap(config)

    body = bh.material("Body", body_colour, roughness=0.38)
    trim = bh.material("Trim", trim_colour, metallic=ns.metallic_trim, roughness=0.25)
    dark = bh.material("Driver", bh.hex_to_linear("#15161a"), roughness=0.55)

    parts = [
        bh.cylinder("Shell", 0.75, 1.5, 96, location=(0, 0, 0.8), material=body, bevel=0.09,
                    bevel_segments=4),
        bh.cylinder("Foot", 0.66, 0.05, 96, location=(0, 0, 0.025), material=trim, bevel=0.012),
        bh.cylinder("Cap", 0.55, 0.06, 96, location=(0, 0, 1.56), material=trim, bevel=0.015),
        bh.cylinder("Dome", 0.2, 0.05, 64, location=(0, 0, 1.6), material=dark, bevel=0.02),
    ]
    # Linked duplicates: one mesh, many objects. No operator, no selection, no scene update per copy.
    dot = bh.cylinder("Dot", 0.028, 0.02, 24, location=(0.36, 0, 1.6), material=dark)
    for i in range(1, 12):
        angle = 2 * math.pi * i / 12
        parts.append(bh.new_object(f"Dot.{i:02d}", dot.data, location=(
            0.36 * math.cos(angle), 0.36 * math.sin(angle), 1.6)))
    parts.append(dot)

    if not bh.frame_coverage(scene, parts)["in_frame"]:
        raise RuntimeError("product is cropped")
    bh.render_still(scene, ns.out)
    return 0


if __name__ == "__main__":
    run(main)
