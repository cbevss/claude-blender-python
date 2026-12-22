"""Pure logic and command-line behaviour. No Blender needed."""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

import api_probe
import batch_render as br
import bootstrap_scene
import bpy_cli
import bpy_helpers as bh
import frame_sheet
import run_script

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted((ROOT / "scripts").glob("*.py"))


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_help_exits_zero(script):
    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout.lower()


def test_script_args_inside_blender_takes_only_what_follows_the_double_dash():
    argv = ["/opt/blender/blender", "-b", "--python", "x.py", "--", "--name", "a b", "--"]
    assert bpy_cli.script_args(argv, in_blender=True) == ["--name", "a b", "--"]
    assert bpy_cli.script_args(argv[:4], in_blender=True) == []


def test_script_args_outside_blender():
    assert bpy_cli.script_args(["x.py", "--a", "1"], in_blender=False) == ["--a", "1"]
    assert bpy_cli.script_args(["x.py", "--", "--a"], in_blender=False) == ["--a"]


@pytest.mark.parametrize("main, expected", [
    (lambda argv: 3, 3), (lambda argv: (_ for _ in ()).throw(ValueError("x")), 1)])
def test_run_maps_outcomes_to_exit_codes(main, expected):
    with pytest.raises(SystemExit) as stop:
        bpy_cli.run(main, ["x.py"])
    assert stop.value.code == expected


def test_run_returns_normally_on_success_so_later_blender_actions_still_happen():
    assert bpy_cli.run(lambda argv: 0, ["x.py"]) is None


@pytest.mark.parametrize("pattern, frame, ext, expected", [
    ("a/f_####", 7, ".png", "a/f_0007.png"),
    ("a/f_##_v", 123, "", "a/f_123_v"),
    ("a/f_", 5, ".png", "a/f_0005.png"),
    ("a/f_###.png", 12, ".png", "a/f_012.png"),
    ("##/f_##", 3, "", "##/f_03"),
])
def test_frame_path(pattern, frame, ext, expected):
    assert bh.frame_path(pattern, frame, ext) == expected


def test_srgb_decoding_known_values():
    assert bh.srgb_to_linear(0.0) == 0.0
    assert bh.srgb_to_linear(1.0) == pytest.approx(1.0)
    assert bh.srgb_to_linear(0.5) == pytest.approx(0.214041, abs=1e-6)
    assert bh.hex_to_linear("#FF0000") == pytest.approx((1.0, 0.0, 0.0, 1.0))
    with pytest.raises(ValueError):
        bh.hex_to_linear("#12")


def signed_volume(verts, faces):
    total = 0.0
    for face in faces:
        a = verts[face[0]]
        for i in range(1, len(face) - 1):
            b, c = verts[face[i]], verts[face[i + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    return total


def test_primitive_faces_point_outwards():
    # Positive signed volume means counter-clockwise faces seen from outside.
    assert signed_volume(*bh.box_geometry((2, 3, 4))) == pytest.approx(24.0)
    n = 96
    expected = 0.5 * n * math.sin(2 * math.pi / n) * 1.5 ** 2 * 0.3
    assert signed_volume(*bh.cylinder_geometry(1.5, 0.3, n)) == pytest.approx(expected)
    with pytest.raises(ValueError):
        bh.cylinder_geometry(1, 1, 2)


def test_parse_frames():
    assert br.parse_frames("1-4,9,3") == [1, 2, 3, 4, 9]
    assert br.parse_frames("5..6") == [5, 6]
    assert br.frame_argument([1, 2, 3, 9, 11, 12]) == "1..3,9,11..12"
    assert br.frame_argument([7]) == "7"
    assert len(br.frame_argument(br.parse_frames("1-20000"))) < 20
    for bad in ("", "-3", "-3--1", "4-1", "a", "1-2-3"):
        with pytest.raises(ValueError):
            br.parse_frames(bad)


def write_jobs(folder, jobs, defaults=None):
    path = folder / "jobs.json"
    path.write_text(json.dumps({"defaults": defaults or {}, "jobs": jobs}), encoding="utf-8")
    return path


@pytest.mark.parametrize("job, message", [
    ({"id": "a b", "script": "s.py", "expect": ["x"]}, "id must be"),
    ({"id": "a", "expect": ["x"]}, "needs a script"),
    ({"id": "a", "script": "s.py"}, "expect"),
    ({"id": "a", "blend": "s.blend", "frames": "1"}, "output pattern"),
    ({"id": "a", "script": "s.py", "expect": ["x"], "blnd": 1}, "unknown keys"),
    ({"id": "a", "script": "s.py", "expect": ["x"], "args": "--x 1"}, "args must be a list"),
])
def test_job_validation(tmp_path, job, message):
    with pytest.raises(ValueError, match=message):
        br.load_jobs(write_jobs(tmp_path, [job]))


def test_duplicate_ids_rejected(tmp_path):
    job = {"id": "a", "script": "s.py", "expect": ["x"]}
    with pytest.raises(ValueError, match="duplicate"):
        br.load_jobs(write_jobs(tmp_path, [job, {**job, "id": "A"}]))


def test_command_order_matches_blender_left_to_right_execution(tmp_path):
    job = br.load_jobs(write_jobs(tmp_path, [{
        "id": "shot", "blend": "{out_dir}/s.blend", "register": "reg.py", "script": "prep.py",
        "frames": "1-3", "output": "f/s_####", "args": ["--tag", "{id}"]}]))[0]
    cmd = br.build_command(job, ["blender"], 4, tmp_path, tmp_path / "out")
    order = [cmd.index("--python-exit-code"), cmd.index(str(tmp_path / "reg.py")),
             cmd.index(str(tmp_path / "out" / "s.blend")), cmd.index(str(tmp_path / "prep.py")),
             cmd.index("-o"), cmd.index("-f"), cmd.index("--")]
    assert order == sorted(order)
    assert cmd[cmd.index("-f") + 1] == "1..3"
    assert cmd[cmd.index("--") + 1:] == ["--tag", "shot"]
    assert "-Y" in cmd and "-y" not in cmd
    files = br.expected_files(job, tmp_path, tmp_path / "out")
    assert [f.name for f in files] == ["s_0001.png", "s_0002.png", "s_0003.png"]


def test_log_scan_finds_failures_blender_exits_zero_on():
    log = ("00:01 render | Saved\nTraceback (most recent call last):\n  x\n"
           "Error in PyDriver: expression failed: wob(frame)\n")
    assert len(br.scan_log(log)) == 2
    assert br.scan_log("00:01 render | Saved: 'x.png'\n") == []


def test_blender_error_reports_are_extracted_for_the_summary():
    log = ("00:01.140  blend            | Read blend: x\n"
           "00:01.140  reports          | ERROR No Group Output or File Output nodes in scene\n")
    assert br.reported_errors(log) == ["ERROR No Group Output or File Output nodes in scene"]


FAKE_BLENDER = '''
import pathlib, sys
args = sys.argv[sys.argv.index("--") + 1:]
mode, out = args[0], pathlib.Path(args[1])
if mode in ("ok", "traceback"):
    out.write_text("image")
if mode == "traceback":
    print("Traceback (most recent call last):")
sys.exit(1 if mode == "crash" else 0)
'''


def test_batch_verdicts_and_resume(tmp_path, capsys):
    launcher = tmp_path / "fake_blender.py"
    launcher.write_text(FAKE_BLENDER, encoding="utf-8")
    (tmp_path / "job.py").write_text("# v1\n", encoding="utf-8")
    modes = ("ok", "traceback", "silent", "crash")
    jobs = write_jobs(tmp_path, [{"id": m, "script": "job.py", "args": [m, "{out_dir}/{id}.png"],
                                  "expect": ["{id}.png"]} for m in modes])
    out = tmp_path / "out"
    out.mkdir()
    (out / "silent.png").write_text("stale file from last week")
    call = [str(jobs), "--out", str(out), "--blender", str(launcher), "--resume"]
    assert br.main(call) == 1
    results = {r["id"]: r for r in json.loads((out / "results.json").read_text())["jobs"]}
    assert results["ok"]["status"] == "passed"
    assert any("Traceback" in p for p in results["traceback"]["problems"])
    assert any("missing output" in p for p in results["silent"]["problems"])
    assert "exit code 1" in results["crash"]["problems"]
    assert br.main(call + ["--only", "ok"]) == 0
    assert json.loads((out / "results.json").read_text())["jobs"][0]["status"] == "skipped"
    (tmp_path / "job.py").write_text("# v2\n", encoding="utf-8")
    assert br.main(call + ["--only", "ok"]) == 0
    assert json.loads((out / "results.json").read_text())["jobs"][0]["status"] == "passed"
    capsys.readouterr()


def test_launcher_script_does_not_inherit_a_blender_variable_pointing_at_itself(monkeypatch):
    monkeypatch.setenv("BLENDER", "wrap.py")
    assert "BLENDER" not in br.child_env([sys.executable, "wrap.py"], {})
    assert br.child_env(["blender"], {"N": 1})["BLENDER"] == "wrap.py"


def test_batch_setup_errors_exit_2(tmp_path):
    assert br.main([str(tmp_path / "absent.json")]) == 2
    jobs = write_jobs(tmp_path, [{"id": "a", "script": "s.py", "expect": ["x"]}])
    assert br.main([str(jobs), "--blender", str(tmp_path / "nope")]) == 2


def test_run_script_executes_with_imports_and_argv(tmp_path):
    (tmp_path / "sibling_mod.py").write_text("VALUE = 41\n")
    script = tmp_path / "job.py"
    script.write_text("import sys, sibling_mod\n"
                      "assert sys.argv[1:] == ['--', '--x', '1']\n"
                      "sys.exit(sibling_mod.VALUE - 36)\n")
    record = run_script.execute(script, ["--x", "1"], [])
    assert record["exit_code"] == 5 and record["error"] is None
    script.write_text("raise KeyError('k')\n")
    assert run_script.execute(script, [], [])["exit_code"] == 1
    assert run_script.execute(tmp_path / "none.py", [], [])["exit_code"] == 2


def test_guarded_handler_errors_fail_the_run(tmp_path):
    bh.HANDLER_ERRORS.clear()

    def stamp():
        raise KeyError("label")

    with pytest.raises(KeyError):
        bh.guard(stamp)()
    with pytest.raises(RuntimeError, match="stamp"):
        bh.check_handlers()
    script = tmp_path / "job.py"
    script.write_text("x = 1\n")
    assert run_script.execute(script, [], [])["exit_code"] == 1
    bh.HANDLER_ERRORS.clear()


def test_scene_config_validation():
    assert bootstrap_scene.validate_config({}) == []
    assert bootstrap_scene.merge(bootstrap_scene.DEFAULTS, {"camera": {"lens": 35}})["camera"]["target"]
    bad = bootstrap_scene.validate_config(
        {"engine": "LUXCORE", "frames": [9, 1], "samples": 0, "resolution": [0, 1]})
    assert len(bad) == 4
    assert "unknown key" in bootstrap_scene.validate_config({"sample": 4})[0]
    light = {"location": [1, 1, 1], "power": 10}
    assert bootstrap_scene.validate_config({"lights": [{**light, "color": "#ffb070"}], "ground": None}) == []
    for config, message in [({"camera": {"focal": 50}}, "camera.focal"),
                            ({"lights": [{**light, "watts": 5}]}, "lights[0].watts"),
                            ({"lights": [{**light, "color": "warm"}]}, "lights[0].color"),
                            ({"world": {"color": "#12"}}, "world.color")]:
        assert message in bootstrap_scene.validate_config(config)[0]


def test_bootstrap_check_needs_no_blender():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "bootstrap_scene.py"), "--check",
                           "--config", str(ROOT / "templates" / "scene.json")],
                          capture_output=True, text=True)
    assert done.returncode == 0 and json.loads(done.stdout)["seed"] == 7


def test_probe_manifest_and_diff(tmp_path):
    entries = api_probe.load_manifest(api_probe.DEFAULT_MANIFEST)
    assert len(entries) > 30
    old = {"blender": "a", "results": [{"id": "x", "status": "present"}, {"id": "y", "status": "missing"}]}
    new = {"blender": "b", "results": [{"id": "x", "status": "missing"}, {"id": "y", "status": "missing"}]}
    assert api_probe.diff_reports(old, new) == [("x", "present", "missing")]
    bad = tmp_path / "m.json"
    bad.write_text(json.dumps({"entries": [{"id": "a", "kind": "assign", "target": "t"}]}))
    with pytest.raises(ValueError, match="value"):
        api_probe.load_manifest(bad)


@pytest.mark.parametrize("path", ["templates/jobs.example.json", "examples/intermediate/jobs.json",
                                  "examples/intermediate/jobs.broken.json", "examples/advanced/jobs.json"])
def test_job_files_match_schema_and_loader(path):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "templates" / "jobs.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(json.loads((ROOT / path).read_text(encoding="utf-8")), schema)
    assert br.load_jobs(ROOT / path)


def test_schema_keys_match_the_loader():
    schema = json.loads((ROOT / "templates" / "jobs.schema.json").read_text(encoding="utf-8"))
    assert set(schema["$defs"]["job"]["properties"]) == br.JOB_KEYS


def test_contact_sheet_and_gif(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    for i, colour in enumerate(("red", "green", "blue")):
        Image.new("RGB", (64, 36), colour).save(tmp_path / f"f_{i}.png")
    sheet, gif = tmp_path / "out" / "sheet.png", tmp_path / "out" / "a.gif"
    assert frame_sheet.main([str(tmp_path), "--sheet", str(sheet), "--gif", str(gif),
                             "--columns", "2", "--width", "64"]) == 0
    with Image.open(sheet) as image:
        assert image.size == (64 * 2 + 8 * 3, (36 + 18) * 2 + 8 * 3)
    with Image.open(gif) as image:
        assert image.n_frames == 3
    assert frame_sheet.main([str(tmp_path / "nothing*.png"), "--sheet", str(sheet)]) == 1
