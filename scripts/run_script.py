#!/usr/bin/env python3
"""Run a Python script inside Blender with its own arguments, imports and exit code.

    blender -b -t 4 --python run_script.py -- [--result FILE] [--path DIR] SCRIPT [script args...]

What it adds to a bare `--python SCRIPT`:
  * the script's folder (and each --path DIR) goes on sys.path, so sibling imports work;
  * the script sees sys.argv == [SCRIPT, "--", its own arguments];
  * an exception or a non-zero sys.exit becomes the process exit code;
  * errors in handlers wrapped with bpy_helpers.guard make the run fail and are listed under
    handler_errors; Blender only prints errors from unwrapped handlers and drivers, so scan the log;
  * --result writes a JSON record a pipeline can read.

Options for this runner must come before SCRIPT; everything after SCRIPT belongs to the script.
"""
from __future__ import annotations

import argparse
import json
import runpy
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bpy_cli import run  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_script.py", description="Run SCRIPT inside Blender and report how it ended.")
    parser.add_argument("--result", type=Path, help="write a JSON record of the run here")
    parser.add_argument("--path", action="append", default=[], type=Path,
                        help="extra folder for sys.path (repeatable)")
    parser.add_argument("script", type=Path, help="Python file to run")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments passed to SCRIPT")
    return parser


def execute(script: Path, args: list[str], extra_paths: list[Path]) -> dict:
    """Run one script and describe the outcome. Usable without Blender for testing."""
    record = {"script": script.name, "args": args, "exit_code": 0, "error": None,
              "handler_errors": []}
    if not script.is_file():
        record.update(exit_code=2, error=f"script not found: {script}")
        return record
    saved_argv, saved_path = sys.argv, list(sys.path)
    sys.path[:0] = [str(script.resolve().parent), *(str(p.resolve()) for p in extra_paths)]
    sys.argv = [str(script), "--", *args]
    started = time.perf_counter()
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as stop:
        if isinstance(stop.code, int):
            record["exit_code"] = stop.code
        elif stop.code is not None:
            record.update(exit_code=1, error=str(stop.code))
    except BaseException as problem:  # noqa: BLE001
        traceback.print_exc()
        record.update(exit_code=1, error=f"{type(problem).__name__}: {problem}")
    finally:
        sys.argv, sys.path[:] = saved_argv, saved_path
        record["seconds"] = round(time.perf_counter() - started, 3)
    helpers = sys.modules.get("bpy_helpers")
    if helpers is not None and helpers.HANDLER_ERRORS:
        record["handler_errors"] = list(helpers.HANDLER_ERRORS)
        record["exit_code"] = record["exit_code"] or 1
    return record


def main(argv: list[str]) -> int:
    ns = build_parser().parse_args(argv)
    args = ns.args[1:] if ns.args[:1] == ["--"] else ns.args
    record = execute(ns.script, args, ns.path)
    bpy = sys.modules.get("bpy")
    record["blender"] = bpy.app.version_string if bpy else None
    if record["error"]:
        print(f"run_script: {record['error']}", file=sys.stderr)
    if ns.result:
        ns.result.parent.mkdir(parents=True, exist_ok=True)
        ns.result.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record["exit_code"]


if __name__ == "__main__":
    run(main)
