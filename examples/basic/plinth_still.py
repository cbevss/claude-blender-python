#!/usr/bin/env python3
"""Build a small stage with the data API, check the framing numerically, render one still.

    blender -b -t 4 --factory-startup --python scripts/run_script.py -- \
        --result out/basic/result.json examples/basic/plinth_still.py --out out/basic/still.png
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from bpy_cli import run  # noqa: E402


def main(argv):
    parser = argparse.ArgumentParser(prog="plinth_still.py", description="Render one staged still.")
    parser.add_argument("--out", type=Path, default=Path("out/basic/still.png"))
    parser.add_argument("--config", type=Path, default=ROOT / "templates" / "scene.json")
    parser.add_argument("--samples", type=int, help="override the sample count")
    ns = parser.parse_args(argv)

    import bpy_helpers as bh
    from bootstrap_scene import bootstrap, demo_subject, load_config

    config = load_config(ns.config)
    if ns.samples:
        config["samples"] = ns.samples
    scene = bootstrap(config)
    subject = demo_subject(scene)

    # There is no viewport to look at, so assert the composition instead.
    framing = bh.frame_coverage(scene, subject)
    print("framing", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in framing.items()})
    if not framing["in_frame"]:
        raise RuntimeError("subject is cropped; move the camera or shorten the lens")
    if not 0.4 <= framing["height"] <= 0.85:
        raise RuntimeError(f"subject fills {framing['height']:.0%} of frame height, wanted 40 to 85%")

    print("rendered", bh.render_still(scene, ns.out).name)
    return 0


if __name__ == "__main__":
    run(main)
