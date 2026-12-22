---
name: blender-python
description: "Writes and fixes headless Blender bpy automation: data API vs operators, temp_override, depsgraph, drivers, handlers, args after --, batch jobs with logs and exit codes, 4.x to 5.x porting. Use for poll() context errors, AttributeError after upgrading, silent exit 0 failures, or scripts that only work in the UI. Not for Cycles sampling (blender-cycles-rendering) or geometry nodes (blender-geometry-nodes)."
license: MIT
compatibility: "Scripts need Blender 4.2 LTS or newer (tested on 5.3.1 only) and, for the host-side tools, Python 3.10+; frame_sheet.py also needs Pillow."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: blender
---

# Blender Python

Write Blender automation that gives the same result on a render machine as on the author's, and that fails loudly when it fails. Core principle: **change data, not the interface; then prove the result, because Blender exits 0 on several kinds of failure.**

## Settle first

- `blender --version` of the machine that runs the job. 4.x and 5.x differ in names, not only features.
- Is the script creating a scene, or editing an artist's .blend (never save over the input)?
- What files must exist afterwards, at what size and frame count?
- Is the .blend trusted? Does it use Python drivers, handlers or add-ons?

Inspect before writing: existing scripts (`bpy.ops` and `bpy.context.active_object` use, version branches), how they are launched (flag order, exit status handling), and one log.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Create, link, move, delete, material, keyframe | `bpy.data` and object methods | `bpy.ops` in loops (500 cube adds took 2.4 to 6 s vs under 0.02 s here) |
| Import, export, render, save | operators, checking the result | assuming `{'FINISHED'}` means the file is right |
| Operator that needs a selection or viewport | `bpy.context.temp_override` (`with_selection`, `view3d_context`) | setting selection state and hoping |
| Export of chosen objects | `stored_selection` (real selection, restored), or the exporter's `collection` option | `temp_override`: glTF and OBJ return `FINISHED` with an empty or missing file |
| Edit mesh topology | `bmesh` or `from_pydata` | edit mode operators |
| Geometry after modifiers or nodes | `obj.evaluated_get(depsgraph).to_mesh()` | `obj.data` |
| Value driven by a formula | simple driver expression | Python driver unless unavoidable |
| Per-frame Python | `frame_change_post` handler, guarded | `timers` or `msgbus` in background |
| Many renders | one process per job, `batch_render.py` | one long process with unchecked state |
| Works on 4.x and 5.x | feature tests (`hasattr` on data, `dir` on ops) | comparing version strings |

## Command line

```bash
blender -b -t 4 --factory-startup -Y --python-exit-code 1 --python register.py shot.blend \
  --python edit.py -o //frames/f_#### -x 1 -f 1..24 -- --colour "#b4432f"
```

Executed left to right. `--python-exit-code` before every `--python`; output flags after the .blend and before `-f`/`-a`; script arguments after `--`. In Git Bash set `MSYS2_ARG_CONV_EXCL="*"` or `//` paths are rewritten.

Skeleton for a new script (the `run` wrapper supplies the arguments after `--` and the exit code):

```python
import argparse, sys
sys.path.insert(0, r"${CLAUDE_SKILL_DIR}/scripts")
from bpy_cli import run

def main(argv):
    parser = argparse.ArgumentParser(prog="job.py")
    parser.add_argument("--out", required=True)
    ns = parser.parse_args(argv)
    import bpy_helpers as bh
    from bootstrap_scene import bootstrap, load_config
    scene = bootstrap(load_config(None))      # or a Path to a scene.json
    subject = [bh.box("Box", (1, 1, 1), location=(0, 0, 0.5), material=bh.material("Paint", bh.hex_to_linear("#1f6f8b")))]
    if not bh.frame_coverage(scene, subject)["in_frame"]:
        raise RuntimeError("subject is cropped")
    bh.render_still(scene, ns.out)

if __name__ == "__main__":
    run(main)
```

## Workflow

1. **Fix the starting state.** `--factory-startup` and an explicit file or `bpy_helpers.reset_scene()`. Exit check: the script runs on a machine with no preferences.
2. **Separate logic from `bpy`.** Layout, naming, frame lists and colour maths in plain functions; arguments with `argparse` after `--` (`scripts/bpy_cli.py`). Exit check: `--help` works and bad input exits non-zero.
3. **Build with the data API.** Keep returned references; link every object; set sockets by name. Exit check: no `bpy.context.active_object` or `select_all` in the script without a stated reason.
4. **Set everything the output depends on.** Engine, resolution and percentage, fps, range, samples, seed, view transform, media type then format, camera, world. Exit check: nothing inherited from a startup file.
5. **Verify numerically.** `view_layer.update()`, then evaluated counts, `world_bounds`, `frame_coverage`, driver values at sample frames. Exit check: assertions raise.
6. **Run and judge.** Exit status, log scan (`Traceback`, `Error in PyDriver`, `cannot save:`), expected files new and non-empty. Exit check: all three pass.
7. **Look.** Contact sheet of the outputs. Exit check: you have seen the pixels.

## Rules and reasons

1. Exit status 0 proves little: handler errors, blocked drivers and a missing `-f` number all exit 0.
2. Do not end a successful script with `sys.exit(0)`: Blender quits and later `-f`/`-a` never run.
3. The script's folder is not on `sys.path`, and `PYTHONPATH` is ignored.
4. View layer and matrices update lazily. Call `bpy.context.view_layer.update()` before reading them.
5. `parent =` alone moves the child. Set `matrix_parent_inverse`.
6. Linear colour in sockets: convert hex values.
7. `hasattr(bpy.ops.x, "anything")` is always true, and `hasattr(bpy.types.Scene, "camera")` is false. Test `dir(bpy.ops.x)`, an instance, or `bl_rna.properties`.
8. `write_still` saves `name_####.png` literally; build the name with `frame_path`.
9. Assigning an action may leave no slot; bind `action_slot` or nothing moves.
10. Python drivers need their function installed by a `@persistent load_post` handler **before** the .blend loads; a failed driver stays failed.
11. Set `image_settings.media_type` before `file_format` (5.0+).
12. Open untrusted .blend files with `-Y`; it is not a sandbox for your own registered functions.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| `poll() ... context` error | operator without its context | data API or `temp_override` |
| `enum "BLENDER_EEVEE_NEXT" not found` | 5.0 rename | `set_engine` |
| `enum "FFMPEG" not found` | media type `IMAGE` | `media_type = 'VIDEO'` |
| no `Action.fcurves` | removed in 5.0 | slot channelbag, `bh.fcurves` |
| no `Scene.node_tree` | removed in 5.0 | compositor node group; 5.3 uses `scene.compositor_effects` |
| GN modifier rejects `mod["Socket_2"]` | 5.2 change | `mod.properties.inputs.Socket_2.value` |
| `ReferenceError ... has been removed` | stale wrapper | look the data up again |
| exported file is empty, operator said `FINISHED` | exporter ignores `temp_override` selection | `stored_selection`; re-import and measure |
| no image after adding a compositor group | group has no Group Output | add `Image` in/out sockets, Group Input and Group Output, link them |
| batch "succeeds", frames old or missing | exit status trusted | delete expected files first, check after |

## Acceptance criteria

- Runs with `-b --factory-startup --python-exit-code 1` from a clean checkout, exit 0, no unexplained `DeprecationWarning`.
- A deliberately broken input gives a non-zero status and names the problem.
- Every expected file was written by this run; frame count equals the request.
- Sampled animation values are within 0.001 of intent; subject inside the camera frame.
- The result states the Blender version tested and what was not.

## Scripts

Blender scripts import each other; from your own script add `${CLAUDE_SKILL_DIR}/scripts` to `sys.path`.

| Script | Does | Command |
|---|---|---|
| `scripts/bpy_cli.py` | arguments after `--`, exit codes (`run(main)`) | `python "${CLAUDE_SKILL_DIR}/scripts/bpy_cli.py" blender -b -- --x 1` |
| `scripts/run_script.py` | run a script with imports, argv, exit status, result JSON | `blender -b -t 4 --python "${CLAUDE_SKILL_DIR}/scripts/run_script.py" -- --result r.json job.py --flag v` |
| `scripts/bpy_helpers.py` | data-API objects, parenting, transforms, join, keyframes, drivers, guard, render_still | `python "${CLAUDE_SKILL_DIR}/scripts/bpy_helpers.py"` lists them |
| `scripts/bootstrap_scene.py` | empty file to lit, framed scene from JSON | `blender -b -t 4 --python "${CLAUDE_SKILL_DIR}/scripts/bootstrap_scene.py" -- --config scene.json --subject --save s.blend --render s.png` |
| `scripts/batch_render.py` | jobs with logs, timeouts, verdicts, resume | `python "${CLAUDE_SKILL_DIR}/scripts/batch_render.py" jobs.json --out out --resume` |
| `scripts/api_probe.py` | which names exist or are deprecated in this build | `blender -b -t 4 --factory-startup --python "${CLAUDE_SKILL_DIR}/scripts/api_probe.py" -- --out probe.json --deprecated` |
| `scripts/frame_sheet.py` | contact sheet or GIF of outputs (Pillow) | `python "${CLAUDE_SKILL_DIR}/scripts/frame_sheet.py" out --sheet sheet.png` |

`batch_render.py` finds Blender from `--blender`, `$BLENDER` or PATH. When an API name is in doubt, probe it rather than recall it.

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | you need the model: CLI order, exit codes, data vs context, depsgraph, drivers, handlers |
| `references/workflows.md` | writing a new script, batching, porting 4.x to 5.x, fixing a poll error, handing off a .blend |
| `references/advanced-techniques.md` | bulk data, instancing, version tolerance, resume, libraries |
| `references/troubleshooting.md` | something failed: symptom to fix |
| `references/quality-control.md` | before declaring the automation finished |
| `references/compatibility.md` | targeting a version other than 5.3, or claiming support |
| `references/sources.md` | checking where a claim comes from |
| `examples/basic/README.md` | one staged still with a framing assertion |
| `examples/intermediate/README.md` | colourway batch, and a failure that exits 0 |
| `examples/advanced/README.md` | animated teaser with drivers saved to .blend and rendered elsewhere |
| `templates/scene.json`, `templates/jobs.example.json`, `templates/jobs.schema.json`, `templates/probe_manifest.json` | writing a scene preset, job file or probe list |

## Related skills

- `blender-cycles-rendering`: sampling, denoising, passes, colour management in depth.
- `blender-geometry-nodes`: building node trees from Python.
- `blender-procedural-modelling`: bmesh, bevels, booleans, mesh hygiene.
- `blender-camera-rigging`: camera rigs and moves.
- `cinematic-lighting`: lighting design.
- `render-optimisation`: time budgets, chunked and resumable sequences.

If a neighbour is not installed, say that its depth is outside this skill, apply the basics here (bootstrap camera and lights, `from_pydata`, explicit samples) and continue.
