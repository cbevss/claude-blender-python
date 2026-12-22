#!/usr/bin/env python3
"""Build a known scene from an empty file, then save it and/or render it, with no UI.

    blender -b -t 4 --python bootstrap_scene.py -- --config scene.json --subject \
        --save out/scene.blend --render out/still.png

Every setting a render depends on is written explicitly, so the result does not depend on the
user's startup file or preferences. `--check` validates the configuration with plain Python.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bpy_cli import run  # noqa: E402

DEFAULTS = {
    "engine": "CYCLES",
    "resolution": [960, 540],
    "fps": 24,
    "frames": [1, 24],
    "samples": 64,
    "denoise": True,
    "seed": 0,
    "view_transform": "AgX",
    "look": "None",
    "world": {"color": "#202226", "strength": 1.0},
    "camera": {"location": [4.6, -6.2, 4.0], "target": [0.0, 0.0, 0.45], "lens": 48.0},
    "lights": [
        {"name": "Key", "location": [-3.0, -4.0, 5.0], "power": 600.0, "size": 2.0},
        {"name": "Rim", "location": [3.5, 3.0, 3.5], "power": 300.0, "size": 1.0},
    ],
    "ground": {"size": 40.0, "color": "#6b6d70", "roughness": 0.7},
}
ENGINES = ("CYCLES", "BLENDER_EEVEE", "BLENDER_WORKBENCH")


def merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _vector(value, label, errors):
    if not (isinstance(value, list) and len(value) == 3
            and all(isinstance(v, (int, float)) for v in value)):
        errors.append(f"{label} must be three numbers")


LIGHT_KEYS = {"name", "location", "power", "size", "color"}


def _hex(value, label, errors):
    if not (isinstance(value, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", value)):
        errors.append(f"{label} must be #RRGGBB")


def validate_config(config: dict) -> list[str]:
    errors = [f"unknown key {k!r}" for k in config if k not in DEFAULTS and not k.startswith("$")]
    for section in ("world", "camera", "ground"):  # a misspelt nested key must not be ignored
        value = config.get(section, {})
        if section == "ground" and value is None:
            continue
        if not isinstance(value, dict):
            errors.append(f"{section} must be an object")
        else:
            errors += [f"unknown key {section}.{k}" for k in value if k not in DEFAULTS[section]]
    lights = config.get("lights", [])
    if not (isinstance(lights, list) and all(isinstance(light, dict) for light in lights)):
        errors.append("lights must be a list of objects")
    else:
        errors += [f"unknown key lights[{i}].{k}" for i, light in enumerate(lights)
                   for k in light if k not in LIGHT_KEYS]
    if errors:
        return errors
    c = merge(DEFAULTS, config)
    if c["engine"] not in ENGINES:
        errors.append(f"engine must be one of {', '.join(ENGINES)}")
    res = c["resolution"]
    if not (isinstance(res, list) and len(res) == 2 and all(isinstance(v, int) and v >= 4 for v in res)):
        errors.append("resolution must be [width, height] integers of at least 4")
    frames = c["frames"]
    if not (isinstance(frames, list) and len(frames) == 2 and all(isinstance(v, int) for v in frames)
            and frames[0] <= frames[1]):
        errors.append("frames must be [start, end] with start <= end")
    for key in ("fps", "samples"):
        if not (isinstance(c[key], int) and c[key] > 0):
            errors.append(f"{key} must be a positive integer")
    _vector(c["camera"].get("location"), "camera.location", errors)
    _vector(c["camera"].get("target"), "camera.target", errors)
    if c["camera"].get("location") == c["camera"].get("target"):
        errors.append("camera.location and camera.target must differ")
    for i, light in enumerate(c["lights"]):
        _vector(light.get("location"), f"lights[{i}].location", errors)
        if not light.get("power", 0) > 0:
            errors.append(f"lights[{i}].power must be positive (watts)")
        _hex(light.get("color", "#ffffff"), f"lights[{i}].color", errors)
    _hex(c["world"]["color"], "world.color", errors)
    if c["ground"]:
        _hex(c["ground"]["color"], "ground.color", errors)
    return errors


def load_config(path: Path | None) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path else {}
    errors = validate_config(data)
    if errors:
        raise ValueError("; ".join(errors))
    return merge(DEFAULTS, {k: v for k, v in data.items() if not k.startswith("$")})


def bootstrap(config: dict):
    """Create the scene described by a merged configuration and return it. Needs Blender."""
    import bpy
    import bpy_helpers as bh

    scene = bh.reset_scene()
    render = scene.render
    bh.set_engine(scene, config["engine"])
    render.resolution_x, render.resolution_y = config["resolution"]
    render.resolution_percentage = 100
    render.fps, render.fps_base = config["fps"], 1.0
    scene.frame_start, scene.frame_end = config["frames"]
    scene.frame_set(config["frames"][0])
    bh.set_output_format(scene, "PNG")
    render.image_settings.color_mode = "RGB"
    render.film_transparent = False
    if config["engine"] == "CYCLES":
        scene.cycles.samples = config["samples"]
        scene.cycles.use_denoising = config["denoise"]
        scene.cycles.seed = config["seed"]
        scene.cycles.device = "CPU"
    elif config["engine"] == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = config["samples"]
    scene.view_settings.view_transform = config["view_transform"]
    scene.view_settings.look = config["look"]
    world = config["world"]
    bh.set_world(scene, bh.hex_to_linear(world["color"]), world["strength"])
    cam = config["camera"]
    bh.add_camera(scene, cam["location"], cam["target"], cam["lens"])
    for spec in config["lights"]:
        bh.add_area_light(scene, spec["location"], cam["target"], power=spec["power"],
                          size=spec.get("size", 1.0),
                          color=bh.hex_to_linear(spec.get("color", "#ffffff"))[:3], name=spec.get("name", "Area"))
    ground = config["ground"]
    if ground:
        mat = bh.material("Ground", bh.hex_to_linear(ground["color"]), roughness=ground["roughness"])
        half = ground["size"] / 2
        bh.mesh_object("Ground", [(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)],
                       [(0, 1, 2, 3)], material=mat)
    bpy.context.view_layer.update()
    return scene


def demo_subject(scene) -> list:
    """A plinth, a bevelled block and a sphere: enough to judge framing, shading and contact."""
    import bpy_helpers as bh

    stone = bh.material("Plinth", bh.hex_to_linear("#d9d5cc"), roughness=0.6)
    paint = bh.material("Paint", bh.hex_to_linear("#1f6f8b"), roughness=0.3)
    metal = bh.material("Metal", bh.hex_to_linear("#d8b46a"), metallic=1.0, roughness=0.22)
    return [
        bh.cylinder("Plinth", 1.5, 0.3, 96, location=(0, 0, 0.15), material=stone, bevel=0.03),
        bh.box("Block", (0.9, 0.9, 1.3), location=(-0.35, 0.1, 0.95), material=paint, bevel=0.08),
        bh.sphere("Ball", 0.42, location=(0.65, -0.35, 0.72), material=metal),
    ]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="bootstrap_scene.py",
                                     description="Build a scene from an empty file and save or render it.")
    parser.add_argument("--config", type=Path, help="JSON file; keys override the built-in defaults")
    parser.add_argument("--subject", action="store_true", help="add a small demo subject")
    parser.add_argument("--save", type=Path, help="write a .blend here")
    parser.add_argument("--render", type=Path, help="render the first frame to this .png")
    parser.add_argument("--check", action="store_true", help="validate the config and exit; no Blender")
    ns = parser.parse_args(argv)
    try:
        config = load_config(ns.config)
    except (OSError, ValueError) as problem:
        print(f"bootstrap_scene: {problem}", file=sys.stderr)
        return 2
    if ns.check:
        print(json.dumps(config, indent=2))
        return 0
    try:
        import bpy
    except ImportError:
        print("bootstrap_scene: run this inside Blender, or use --check", file=sys.stderr)
        return 2
    import bpy_helpers as bh

    scene = bootstrap(config)
    subject = demo_subject(scene) if ns.subject else []
    if subject:
        report = bh.frame_coverage(scene, subject)
        print("framing " + json.dumps({k: round(v, 3) if isinstance(v, float) else v
                                       for k, v in report.items()}))
    if ns.save:
        ns.save.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(ns.save.resolve()), compress=True)
        print(f"saved {ns.save.name}")
    if ns.render:
        bh.render_still(scene, ns.render)
        print(f"rendered {ns.render.name}")
    return 0


if __name__ == "__main__":
    run(main)
