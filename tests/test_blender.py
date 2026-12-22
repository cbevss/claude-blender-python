"""Behaviour that only a real Blender can confirm. Skipped when none is found.

Blender is taken from $BLENDER (an executable or a .py launcher) or PATH.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import batch_render as br

ROOT = Path(__file__).resolve().parents[1]
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
# Raise it on slow or shared machines, where launches can queue.
TIMEOUT = os.environ.get("BLENDER_TEST_TIMEOUT", "1800")
pytestmark = pytest.mark.skipif(BLENDER is None, reason="Blender not found (set BLENDER)")


def blender(*args, cwd=None):
    command = [*br.find_blender(BLENDER), "-b", "-t", "2", "--factory-startup", *map(str, args)]
    env = br.child_env(br.find_blender(BLENDER), {"PYTHONDONTWRITEBYTECODE": "1"})
    return subprocess.run(command, capture_output=True, text=True, errors="replace",
                          timeout=float(TIMEOUT), cwd=cwd, env=env)


@pytest.fixture(scope="module")
def checks(tmp_path_factory):
    out = tmp_path_factory.mktemp("checks") / "results.json"
    done = blender("--python-exit-code", "1", "--python", ROOT / "tests" / "blender_checks.py",
                   "--", "--out", out)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    return json.loads(out.read_text(encoding="utf-8"))


NAMES = [
    "lazy_updates_and_parenting", "apply_mirrored_transform_keeps_normals_outward",
    "join_applies_modifiers_and_keeps_materials", "evaluated_mesh_after_subdivision",
    "operator_overrides", "keyframes_slots_and_drivers", "frame_change_handler_signature_and_guard",
    "output_and_engine_helpers", "still_render_writes_exact_path_and_camera_framing",
    "geometry_nodes_input_by_name", "hasattr_is_useless_for_operators",
    "frame_current_does_not_evaluate_and_update_handler_arguments", "save_copy_keeps_the_session_path",
    "compositor_tree_can_be_attached", "export_needs_the_stored_selection",
    "bootstrap_applies_light_colour_and_eevee_samples",
]


@pytest.mark.parametrize("name", NAMES)
def test_in_blender(checks, name):
    assert checks[name] is True, checks[name]


@pytest.mark.parametrize("order, expected", [("before", 9), ("after", 0)])
def test_python_exit_code_only_covers_later_scripts(tmp_path, order, expected):
    script = tmp_path / "boom.py"
    script.write_text("raise RuntimeError('boom')\n")
    flag, run = ["--python-exit-code", "9"], ["--python", script]
    done = blender(*(flag + run if order == "before" else run + flag))
    assert done.returncode == expected


def test_runner_reports_status_inside_blender(tmp_path):
    script, result = tmp_path / "job.py", tmp_path / "r.json"
    script.write_text("import sys\nimport bpy\nsys.exit(4)\n")
    done = blender("--python", ROOT / "scripts" / "run_script.py", "--", "--result", result, script)
    record = json.loads(result.read_text(encoding="utf-8"))
    assert done.returncode == 4 and record["exit_code"] == 4 and record["blender"]


def test_batch_driver_catches_a_failure_that_exits_zero(tmp_path):
    code = br.main([str(ROOT / "examples" / "intermediate" / "jobs.broken.json"),
                    "--out", str(tmp_path), "--blender", BLENDER, "--threads", "2", "--timeout", TIMEOUT])
    job = json.loads((tmp_path / "results.json").read_text())["jobs"][0]
    assert code == 1 and job["exit_code"] == 0, job
    assert any("Traceback" in p for p in job["problems"])
    assert (tmp_path / "frame.png").is_file()


def test_probe_in_this_blender(tmp_path):
    out = tmp_path / "probe.json"
    done = blender("--python", ROOT / "scripts" / "api_probe.py", "--", "--out", out,
                   "--require", "temp_override", "--require", "made_up_operator", "--deprecated")
    assert done.returncode == 1, "a missing required name must fail"
    status = {r["id"]: r["status"] for r in json.loads(out.read_text())["results"]}
    assert status["temp_override"] == "present" and status["made_up_operator"] == "missing"
    version = json.loads(out.read_text())["blender"]
    if int(version.split(".")[0]) >= 5:
        assert status["legacy_action_fcurves"] == "missing"
        assert status["eevee_id"] == "present" and status["eevee_next_id"] == "missing"


def test_negative_frame_numbers_count_from_the_end(tmp_path):
    script = tmp_path / "setup.py"
    script.write_text("import bpy\ns = bpy.context.scene\ns.render.engine = 'BLENDER_WORKBENCH'\n"
                      "s.render.resolution_x = s.render.resolution_y = 16\ns.frame_start, s.frame_end = 1, 20\n")
    done = blender("--python", script, "-o", tmp_path / "f_####", "-x", "1", "-f", "-3")
    assert done.returncode == 0
    assert [p.name for p in tmp_path.glob("f_*")] == ["f_0018.png"]


def test_driver_function_needs_registration_before_the_file_loads(tmp_path):
    jobs = ROOT / "examples" / "advanced" / "jobs.json"
    out = tmp_path / "adv"
    args = [str(jobs), "--out", str(out), "--blender", BLENDER, "--threads", "2", "--timeout", TIMEOUT]
    assert br.main(args + ["--only", "build"]) == 0
    assert br.main(args + ["--only", "verify"]) == 0, (out / "logs" / "verify.log").read_text(errors="replace")
    probe = tmp_path / "probe.py"
    probe.write_text("import bpy\nbpy.context.scene.frame_set(13)\n")
    done = blender("-Y", out / "shot.blend", "--python-exit-code", "1", "--python", probe)
    assert done.returncode == 0
    assert "Error in PyDriver" in done.stdout + done.stderr
