#!/usr/bin/env python3
"""Run a list of Blender jobs from a JSON file: one process and one log per job, real verdicts.

    python batch_render.py jobs.json --out out/batch

Run with ordinary Python, not inside Blender. A job passes only if Blender exits 0, the log
has no known failure line, and every expected file was written by this run.
Exit status: 0 all jobs passed, 1 at least one failed, 2 the job file or setup is wrong.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bpy_helpers import frame_path  # noqa: E402  (pure function, no Blender needed)

# Lines Blender prints while still exiting 0 (seen with 5.3.1) or that mean a lost frame.
FAILURE_PATTERNS = (
    r"^Traceback \(most recent call last\)",
    r"Error in PyDriver",
    r"restricted access disallows",
    r"cannot save:",
    r"Error: frame number must follow",
)
JOB_KEYS = {"id", "blend", "register", "script", "args", "output", "extension", "frames", "expect",
            "factory_startup", "autoexec", "timeout_s", "env"}
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def parse_frames(spec) -> list[int]:
    """"1-4,9" -> [1, 2, 3, 4, 9].

    Negative frames are refused: Blender's -f reads "-3" as the third frame from the end of the scene range.
    """
    frames: list[int] = []
    for part in str(spec).split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*(?:-|\.\.)\s*(\d+))?\s*", part)
        if not match:
            raise ValueError(f"bad frame specification {spec!r}: use 1-24 or 1,12,24 (no negative frames)")
        first = int(match.group(1))
        last = int(match.group(2)) if match.group(2) is not None else first
        if last < first:
            raise ValueError(f"frame range runs backwards in {spec!r}")
        frames += range(first, last + 1)
    return sorted(set(frames))


def frame_argument(frames: list[int]) -> str:
    """[1, 2, 3, 9] -> "1..3,9". Ranges keep long shots under the Windows command-line limit."""
    parts, start = [], 0
    for i in range(1, len(frames) + 1):
        if i == len(frames) or frames[i] != frames[i - 1] + 1:
            first, last = frames[start], frames[i - 1]
            parts.append(str(first) if first == last else f"{first}..{last}")
            start = i
    return ",".join(parts)


def load_jobs(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list) or not data["jobs"]:
        raise ValueError('the job file needs a non-empty "jobs" list')
    defaults = data.get("defaults", {})
    jobs, seen = [], set()
    for number, raw in enumerate(data["jobs"]):
        job = {"factory_startup": True, "autoexec": False, "timeout_s": 1800, **defaults, **raw}
        where = f"job {number} ({job.get('id', 'no id')})"
        unknown = set(job) - JOB_KEYS
        if unknown:
            raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
        if not isinstance(job.get("id"), str) or not ID_RE.fullmatch(job["id"]):
            raise ValueError(f"{where}: id must be letters, digits, '.', '_' or '-'")
        if job["id"].lower() in seen:
            raise ValueError(f"{where}: duplicate id")
        seen.add(job["id"].lower())
        if not (job.get("script") or (job.get("blend") and job.get("frames"))):
            raise ValueError(f"{where}: needs a script, or a blend with frames")
        if job.get("frames") is not None:
            parse_frames(job["frames"])
            if not job.get("output"):
                raise ValueError(f"{where}: frames need an output pattern such as frames/f_####")
        elif not job.get("expect"):
            raise ValueError(f'{where}: list the files it must write in "expect"')
        if not isinstance(job.get("args", []), list):
            raise ValueError(f"{where}: args must be a list, one item per argument")
        jobs.append(job)
    return jobs


def fill(text: str, job: dict, job_dir: Path, out_dir: Path) -> str:
    return (str(text).replace("{job_dir}", str(job_dir)).replace("{out_dir}", str(out_dir))
            .replace("{id}", job["id"]))


def resolve(text: str, job: dict, job_dir: Path, out_dir: Path, base: Path) -> Path:
    path = Path(fill(text, job, job_dir, out_dir))
    return path if path.is_absolute() else base / path


def expected_files(job: dict, job_dir: Path, out_dir: Path) -> list[Path]:
    """Inputs resolve against the job file's folder; outputs against the output folder."""
    files = [resolve(e, job, job_dir, out_dir, out_dir) for e in job.get("expect", [])]
    if job.get("frames") is not None:
        pattern = str(resolve(job["output"], job, job_dir, out_dir, out_dir))
        files += [Path(frame_path(pattern, f, job.get("extension", ".png")))
                  for f in parse_frames(job["frames"])]
    return files


def build_command(job: dict, blender: list[str], threads: int, job_dir: Path, out_dir: Path) -> list[str]:
    """Order matters: Blender executes its command line left to right."""
    command = [*blender, "-b", "-t", str(threads)]
    if job["factory_startup"]:
        command.append("--factory-startup")
    command.append("-y" if job["autoexec"] else "-Y")
    command += ["--python-exit-code", "1"]  # must precede every --python
    if job.get("register"):  # before the blend, so load_post handlers see the file arrive
        command += ["--python", str(resolve(job["register"], job, job_dir, out_dir, job_dir))]
    if job.get("blend"):
        command.append(str(resolve(job["blend"], job, job_dir, out_dir, job_dir)))
    if job.get("script"):
        command += ["--python", str(resolve(job["script"], job, job_dir, out_dir, job_dir))]
    if job.get("frames") is not None:  # after the blend, which would otherwise reset the path
        command += ["-o", str(resolve(job["output"], job, job_dir, out_dir, out_dir)), "-x", "1",
                    "-f", frame_argument(parse_frames(job["frames"]))]
    command += ["--", *(fill(a, job, job_dir, out_dir) for a in job.get("args", []))]
    return command


def reported_errors(text: str) -> list[str]:
    """Blender's own ERROR reports. They explain a failure but do not decide it: a script may
    provoke and handle one."""
    found = re.findall(r"^\S+\s+\S+\s+\| (ERROR .+)$", text, flags=re.MULTILINE)
    return [line.strip()[:200] for line in dict.fromkeys(found)][:5]


def scan_log(text: str) -> list[str]:
    found = []
    for line in text.splitlines():
        if any(re.search(p, line.strip()) for p in FAILURE_PATTERNS):
            found.append(line.strip()[:200])
    return found[:10]


def fingerprint(job: dict, command: list[str]) -> str:
    """Changes when the job, the command or any input file named on it changes."""
    digest = hashlib.sha256(json.dumps([{k: v for k, v in job.items() if k != "timeout_s"}, command[1:]], sort_keys=True).encode())
    for item in command[1:]:
        path = Path(item)
        if path.suffix.lower() in (".py", ".blend", ".json") and path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def find_blender(flag: str | None) -> list[str]:
    value = flag or os.environ.get("BLENDER") or shutil.which("blender")
    if not value:
        raise ValueError("Blender not found: put it on PATH, set BLENDER, or pass --blender")
    if not Path(value).is_file():
        found = shutil.which(value)
        if not found:
            raise ValueError(f"no Blender executable at {value}")
        value = found
    # A .py launcher (a wrapper that adds its own flags) is run with this Python.
    return [sys.executable, value] if value.lower().endswith(".py") else [value]


def child_env(blender: list[str], extra: dict) -> dict:
    env = {**os.environ, "PYTHONUNBUFFERED": "1", **{k: str(v) for k, v in extra.items()}}
    if blender[-1].lower().endswith(".py"):
        env.pop("BLENDER", None)  # a launcher that reads BLENDER must not find itself
    return env


def run_job(job: dict, blender: list[str], threads: int, job_dir: Path, out_dir: Path,
            resume: bool) -> dict:
    command = build_command(job, blender, threads, job_dir, out_dir)
    files = expected_files(job, job_dir, out_dir)
    log = out_dir / "logs" / f"{job['id']}.log"
    stamp = out_dir / "logs" / f"{job['id']}.done"
    result = {"id": job["id"], "status": "passed", "exit_code": None, "seconds": 0.0,
              "log": log.relative_to(out_dir).as_posix(), "problems": []}
    digest = fingerprint(job, command)
    if resume and stamp.is_file() and stamp.read_text(encoding="utf-8") == digest \
            and all(f.is_file() and f.stat().st_size for f in files):
        result["status"] = "skipped"
        return result
    log.parent.mkdir(parents=True, exist_ok=True)
    stamp.unlink(missing_ok=True)
    for path in files:  # a stale file from an earlier run must not count as output
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
    env = child_env(blender, job.get("env", {}))
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    started = time.perf_counter()
    with log.open("wb") as handle:
        handle.write((json.dumps(command) + "\n").encode())
        handle.flush()
        try:
            result["exit_code"] = subprocess.run(
                command, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=env, timeout=job["timeout_s"], creationflags=flags).returncode
        except subprocess.TimeoutExpired:
            result["problems"].append(f"timed out after {job['timeout_s']} s")
        except OSError as problem:
            result["problems"].append(f"could not start Blender: {problem}")
    result["seconds"] = round(time.perf_counter() - started, 2)
    if result["exit_code"] not in (0, None):
        result["problems"].append(f"exit code {result['exit_code']}")
    text = log.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    result["problems"] += scan_log(text)
    missing = [f.name for f in files if not (f.is_file() and f.stat().st_size)]
    if missing:
        result["problems"].append(f"missing output: {', '.join(missing[:8])}"
                                  + (f" and {len(missing) - 8} more" if len(missing) > 8 else ""))
    if result["problems"]:
        result["status"] = "failed"
        result["problems"] += reported_errors(text)
    else:
        stamp.write_text(digest, encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Blender jobs from JSON with logs and exit codes.")
    parser.add_argument("jobs", type=Path, help="job file (see templates/jobs.schema.json)")
    parser.add_argument("--out", type=Path, default=Path("out/batch"), help="output folder")
    parser.add_argument("--blender", help="Blender executable or .py launcher (default: $BLENDER, PATH)")
    parser.add_argument("--threads", type=int, default=0, help="-t for each job; 0 means all cores")
    parser.add_argument("--parallel", type=int, default=1, help="jobs to run at once")
    parser.add_argument("--only", action="append", help="run only this job id (repeatable)")
    parser.add_argument("--timeout", type=float, help="override timeout_s for every job, in seconds")
    parser.add_argument("--resume", action="store_true",
                        help="skip jobs that passed before with identical inputs and intact output")
    parser.add_argument("--dry-run", action="store_true", help="print the commands and stop")
    ns = parser.parse_args(argv)
    try:
        jobs = load_jobs(ns.jobs)
        if ns.only:
            unknown = set(ns.only) - {j["id"] for j in jobs}
            if unknown:
                raise ValueError(f"no such job: {', '.join(sorted(unknown))}")
            jobs = [j for j in jobs if j["id"] in ns.only]
        if ns.timeout is not None:
            if ns.timeout <= 0:
                raise ValueError("--timeout must be positive")
            for job in jobs:
                job["timeout_s"] = ns.timeout
        blender = ["blender"] if ns.dry_run and not ns.blender else find_blender(ns.blender)
    except (OSError, ValueError) as problem:
        print(f"batch_render: {problem}", file=sys.stderr)
        return 2
    job_dir, out_dir = ns.jobs.resolve().parent, ns.out.resolve()
    if ns.dry_run:
        for job in jobs:
            print(json.dumps({"id": job["id"],
                              "command": build_command(job, blender, ns.threads, job_dir, out_dir)}))
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, ns.parallel)) as pool:
        futures = [pool.submit(run_job, j, blender, ns.threads, job_dir, out_dir, ns.resume) for j in jobs]
        results = []
        for future in futures:
            item = future.result()
            results.append(item)
            print(f"{item['status']:7} {item['id']} ({item['seconds']} s)"
                  + "".join(f"\n        {p}" for p in item["problems"]), flush=True)
    failed = sum(r["status"] == "failed" for r in results)
    (out_dir / "results.json").write_text(
        json.dumps({"failed": failed, "jobs": results}, indent=2) + "\n", encoding="utf-8")
    print(f"{len(results) - failed} of {len(results)} jobs passed or were already done")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
