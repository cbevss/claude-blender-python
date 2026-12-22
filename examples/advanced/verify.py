#!/usr/bin/env python3
"""Open-file check: do drivers and keyframes evaluate to the intended numbers here?

    blender -b -Y --python register.py shot.blend --python verify.py -- --report checks.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "scripts"), str(HERE)]
from bpy_cli import run  # noqa: E402


def main(argv):
    parser = argparse.ArgumentParser(prog="verify.py", description="Check evaluated animation.")
    parser.add_argument("--report", type=Path, required=True)
    ns = parser.parse_args(argv)

    import bpy
    from register import pulse

    scene = bpy.context.scene
    rows, failures = [], []
    for frame in (1, 7, 13, 19, 24):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        glow = bpy.data.materials["Glow"].evaluated_get(depsgraph)
        value = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value
        knob = bpy.data.objects["Knob"].evaluated_get(depsgraph).rotation_euler.z
        swing = math.degrees(bpy.data.objects["Turntable"].evaluated_get(depsgraph).rotation_euler.z)
        row = {"frame": frame, "emission": round(value, 4), "knob_deg": round(math.degrees(knob), 3),
               "swing_deg": round(swing, 3)}
        rows.append(row)
        if abs(value - pulse(frame, 0.4, 9.0)) > 1e-4:
            failures.append(f"frame {frame}: emission {value:.3f}")
        if abs(math.degrees(knob) - (frame - 1) * 7.5) > 1e-3:
            failures.append(f"frame {frame}: knob")
    bad = [d.data_path for m in bpy.data.materials if m.node_tree and m.node_tree.animation_data
           for d in m.node_tree.animation_data.drivers if not d.driver.is_valid]
    failures += [f"invalid driver {p}" for p in bad]
    ns.report.parent.mkdir(parents=True, exist_ok=True)
    ns.report.write_text(json.dumps({"rows": rows, "failures": failures}, indent=2) + "\n",
                         encoding="utf-8")
    for row in rows:
        print(row)
    for failure in failures:
        print("verify:", failure, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    run(main)
