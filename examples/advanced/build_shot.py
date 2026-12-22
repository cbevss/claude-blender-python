#!/usr/bin/env python3
"""Build a one-second looping teaser and save it as a .blend that renders elsewhere.

Uses: slotted-action keyframes, a parent empty as turntable, linked-data instances, a driver
calling a registered function, a simple-expression driver, and a numeric framing check.
"""
import argparse
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(HERE)]
from bpy_cli import run  # noqa: E402


def main(argv):
    parser = argparse.ArgumentParser(prog="build_shot.py", description="Build the teaser .blend.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=24)
    ns = parser.parse_args(argv)

    import bpy
    import bpy_helpers as bh
    import register
    from bootstrap_scene import bootstrap, load_config

    config = load_config(ROOT / "templates" / "scene.json")
    config["samples"] = ns.samples
    config["camera"] = {"location": [4.6, -6.2, 4.0], "target": [0.0, 0.0, 0.3], "lens": 54.0}
    scene = bootstrap(config)
    register.install()  # after bootstrap: loading a file, even factory settings, empties the namespace

    shell = bh.material("Shell", bh.hex_to_linear("#b4432f"), roughness=0.3)
    trim = bh.material("Trim", bh.hex_to_linear("#d9dce1"), metallic=1.0, roughness=0.24)
    glow = bh.material("Glow", (0.02, 0.02, 0.02, 1), emission=bh.hex_to_linear("#7fd7ff"),
                       emission_strength=1.0)

    turntable = bh.new_object("Turntable")
    body = bh.box("Device", (1.5, 0.9, 0.85), location=(0, 0, 0.435), material=shell, bevel=0.16,
                  bevel_segments=5)
    face = bh.box("Face", (1.1, 0.04, 0.5), location=(0, -0.46, 0.455), material=trim, bevel=0.015)
    lamp = bh.box("Lamp", (0.62, 0.02, 0.055), location=(0, -0.49, 0.555), material=glow, bevel=0.008)
    knob = bh.cylinder("Knob", 0.2, 0.12, 64, location=(0.32, 0, 0.915), material=trim, bevel=0.025)
    mark = bh.box("Mark", (0.03, 0.13, 0.012), location=(0.32, -0.08, 0.981), material=shell)
    moving = [body, face, lamp, knob, mark]
    for part in moving:
        bh.set_parent(part, turntable)

    tick = bh.box("Tick", (0.04, 0.16, 0.02), material=trim)
    bpy.data.objects.remove(tick)  # keep the mesh, drop the template object
    mesh = bpy.data.meshes["Tick"]
    for i in range(48):
        angle = 2 * math.pi * i / 48
        obj = bh.new_object(f"Tick.{i:02d}", mesh, location=(1.55 * math.cos(angle),
                                                             1.55 * math.sin(angle), 0.011))
        obj.rotation_euler.z = angle + math.pi / 2

    # A swing that loops: frame 25 would repeat frame 1, so it is keyed but not rendered.
    bh.keyframe(turntable, "rotation_euler",
                [(1, math.radians(-28)), (13, math.radians(28)), (25, math.radians(-28))], index=2)
    # Python driver (needs register.py wherever the file renders).
    strength = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    bh.add_driver(strength, "default_value", "pulse(frame, 0.4, 9.0)")
    # Simple-expression driver: evaluates with Python auto-execution disabled.
    bh.add_driver(knob, "rotation_euler", "radians((frame - 1) * 7.5)", index=2)

    for frame in (1, 7, 13, 19):
        scene.frame_set(frame)
        report = bh.frame_coverage(scene, moving)
        if not report["in_frame"]:
            raise RuntimeError(f"frame {frame}: product leaves the frame")
    scene.frame_set(1)

    ns.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(ns.out.resolve()), compress=True)
    print("saved", ns.out.name)
    return 0


if __name__ == "__main__":
    run(main)
