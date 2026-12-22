#!/usr/bin/env python3
"""Report which API names exist, are deprecated or are missing in the running Blender.

    blender -b -t 4 --factory-startup --python api_probe.py -- --out probe.json
    blender -b -t 4 --factory-startup --python api_probe.py -- --require compositor_effects
    blender -b -t 4 --factory-startup --python api_probe.py -- --deprecated
    python api_probe.py --diff probe-4.2.json probe-5.3.json

The names come from a manifest (default templates/probe_manifest.json). Entry kinds:
  type       bpy.types.<target>
  property   <Type>.<property> in RNA, with its deprecation note
  function   <Type>.<method>, in RNA or defined on the class
  operator   <module>.<name>, tested with dir(): hasattr() is True for any made-up name
  attribute  a dotted path below bpy, such as app.handlers.exit_pre
  assign     <path> = value on the default scene, then restored (dynamic enums lie in RNA)
  module     a Python module Blender can import
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bpy_cli import run  # noqa: E402

KINDS = ("type", "property", "function", "operator", "attribute", "assign", "module")
DEFAULT_MANIFEST = HERE.parent / "templates" / "probe_manifest.json"


def load_manifest(path: Path) -> list[dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    seen = set()
    for entry in entries:
        key = entry.get("id")
        if not key or key in seen:
            raise ValueError(f"missing or duplicate id: {key!r}")
        seen.add(key)
        if entry.get("kind") not in KINDS:
            raise ValueError(f"{key}: kind must be one of {', '.join(KINDS)}")
        if not entry.get("target"):
            raise ValueError(f"{key}: target is empty")
        if entry["kind"] == "assign" and "value" not in entry:
            raise ValueError(f"{key}: assign needs a value")
    return entries


def diff_reports(old: dict, new: dict) -> list[tuple[str, str, str]]:
    a = {r["id"]: r["status"] for r in old["results"]}
    b = {r["id"]: r["status"] for r in new["results"]}
    return [(key, a.get(key, "not probed"), b.get(key, "not probed"))
            for key in sorted(set(a) | set(b)) if a.get(key) != b.get(key)]


def format_table(report: dict) -> str:
    width = max((len(r["id"]) for r in report["results"]), default=2)
    lines = [f"Blender {report['blender']}"]
    for r in report["results"]:
        lines.append(f"{r['status']:10} {r['id']:{width}}  {r['target']}"
                     + (f"  [{r['detail']}]" if r.get("detail") else ""))
    return "\n".join(lines)


def probe_one(entry: dict) -> tuple[str, str]:
    """(status, detail). Needs Blender."""
    import bpy

    kind, target = entry["kind"], entry["target"]
    if kind == "type":
        return ("present" if hasattr(bpy.types, target) else "missing"), ""
    if kind in ("property", "function"):
        type_name, _, member = target.partition(".")
        cls = getattr(bpy.types, type_name, None)
        if cls is None:
            return "missing", f"no type {type_name}"
        table = cls.bl_rna.properties if kind == "property" else cls.bl_rna.functions
        item = table.get(member)
        if item is None:  # methods added in C or Python, such as temp_override, are not in RNA
            found = kind == "function" and member in dir(cls)
            return ("present", "not an RNA function") if found else ("missing", "")
        if getattr(item, "is_deprecated", False):
            return "deprecated", item.deprecated_note
        return "present", ""
    if kind == "operator":
        module, _, name = target.partition(".")
        found = module in dir(bpy.ops) and name in dir(getattr(bpy.ops, module))
        return ("present" if found else "missing"), ""
    if kind == "attribute":
        node = bpy
        for part in target.split("."):
            if not hasattr(node, part):
                return "missing", ""
            node = getattr(node, part)
        return "present", ""
    if kind == "module":
        try:
            module = importlib.import_module(target)
        except ImportError as problem:
            return "missing", str(problem)
        return "present", str(getattr(module, "__version__", ""))
    owner_path, _, name = target.rpartition(".")
    owner = bpy.context.scene
    try:
        for part in owner_path.split(".") if owner_path else []:
            owner = getattr(owner, part)
        before = getattr(owner, name)
        setattr(owner, name, entry["value"])
        setattr(owner, name, before)
    except (AttributeError, TypeError) as problem:
        return "missing", str(problem)[:160]
    return "present", ""


def deprecated_properties() -> list[dict]:
    """Every RNA property this build marks as deprecated, with the replacement note."""
    import bpy

    out = []
    for name in sorted(dir(bpy.types)):
        rna = getattr(getattr(bpy.types, name), "bl_rna", None)
        if rna is None:
            continue
        inherited = {p.identifier for p in rna.base.properties} if rna.base else set()
        for prop in rna.properties:
            if prop.identifier not in inherited and getattr(prop, "is_deprecated", False):
                out.append({"name": f"{name}.{prop.identifier}", "note": prop.deprecated_note,
                            "removal": ".".join(map(str, prop.deprecated_removal_version))})
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="api_probe.py", description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path, help="write the report as JSON")
    parser.add_argument("--require", action="append", default=[], metavar="ID",
                        help="exit 1 unless this entry is present (repeatable)")
    parser.add_argument("--deprecated", action="store_true",
                        help="also list every deprecated RNA property in this build")
    parser.add_argument("--diff", nargs=2, type=Path, metavar=("OLD", "NEW"),
                        help="compare two reports; needs no Blender")
    ns = parser.parse_args(argv)
    try:
        if ns.diff:
            old, new = (json.loads(p.read_text(encoding="utf-8")) for p in ns.diff)
            print(f"{old['blender']} -> {new['blender']}")
            for key, before, after in diff_reports(old, new):
                print(f"{key}: {before} -> {after}")
            return 0
        entries = load_manifest(ns.manifest)
    except (OSError, ValueError, KeyError) as problem:
        print(f"api_probe: {problem}", file=sys.stderr)
        return 2
    unknown = set(ns.require) - {e["id"] for e in entries}
    if unknown:
        print(f"api_probe: --require names no manifest entry: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    try:
        import bpy
    except ImportError:
        print("api_probe: run this inside Blender (only --diff works outside)", file=sys.stderr)
        return 2
    results = []
    for entry in entries:
        status, detail = probe_one(entry)
        results.append({"id": entry["id"], "kind": entry["kind"], "target": entry["target"],
                        "status": status, "detail": detail})
    report = {"blender": bpy.app.version_string, "python": sys.version.split()[0], "results": results}
    if ns.deprecated:
        report["deprecated"] = deprecated_properties()
    print(format_table(report))
    for item in report.get("deprecated", []):
        print(f"deprecated {item['name']} (removal {item['removal']}): {item['note']}")
    if ns.out:
        ns.out.parent.mkdir(parents=True, exist_ok=True)
        ns.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lacking = [r["id"] for r in results if r["id"] in ns.require and r["status"] == "missing"]
    if lacking:
        print(f"api_probe: required but missing: {', '.join(lacking)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    run(main)
