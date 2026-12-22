#!/usr/bin/env python3
"""Command-line plumbing shared by Blender scripts: arguments after `--` and exit codes.

Import it from a Blender script (Blender does not put the script's folder on sys.path):

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # or the folder holding bpy_cli.py
    from bpy_cli import run

    def main(argv: list[str]) -> int:
        ...
        return 0

    if __name__ == "__main__":
        run(main)

Run directly it shows how an argument vector is split, which helps when quoting goes wrong:

    python bpy_cli.py blender -b --python job.py -- --name "two words"
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from typing import Callable, Sequence


def script_args(argv: Sequence[str] | None = None, *, in_blender: bool | None = None) -> list[str]:
    """Return the arguments meant for the script.

    Blender keeps its whole command line in sys.argv and ignores everything after `--`.
    Outside Blender (tests, `--help` from a terminal) the usual sys.argv[1:] applies.
    """
    argv = list(sys.argv if argv is None else argv)
    if in_blender is None:
        in_blender = _inside_blender(argv)
    if in_blender:
        return argv[argv.index("--") + 1:] if "--" in argv else []
    rest = argv[1:]
    return rest[1:] if rest[:1] == ["--"] else rest


def _inside_blender(argv: Sequence[str]) -> bool:
    bpy = sys.modules.get("bpy")
    if bpy is not None and getattr(getattr(bpy, "app", None), "binary_path", ""):
        return True
    return bool(argv) and os.path.basename(argv[0]).lower().startswith("blender")


def run(main: Callable[[list[str]], int | None], argv: Sequence[str] | None = None) -> None:
    """Call main(args) and turn the outcome into a process exit code.

    An uncaught exception exits 1 even if the caller forgot `--python-exit-code`.
    Success returns normally on purpose: `sys.exit(0)` inside Blender ends the process,
    so any later command-line actions such as `-f 1` would silently never run.
    """
    try:
        code = main(script_args(argv))
    except SystemExit as stop:  # argparse --help and usage errors
        code = stop.code
    except KeyboardInterrupt:
        code = 130
    except BaseException:  # noqa: BLE001 - the exit code is the whole point
        traceback.print_exc()
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    if code:
        sys.exit(code)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="bpy_cli.py", description="Show which arguments a Blender script would receive.")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="a full command line to split")
    ns = parser.parse_args(argv[:1] if argv[:1] in (["-h"], ["--help"]) else ["--", *argv])
    command = ns.command[1:] if ns.command[:1] == ["--"] else ns.command
    print(json.dumps(script_args(command, in_blender=True)))
    return 0


if __name__ == "__main__":
    run(main)
