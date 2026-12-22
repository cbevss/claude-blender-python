# Production workflows

## Contents

- [1. Write a new headless script](#1-write-a-new-headless-script)
- [2. Batch render variants or shots](#2-batch-render-variants-or-shots)
- [3. Port a 4.x script to 5.x](#3-port-a-4x-script-to-5x)
- [4. Fix an operator that will not run](#4-fix-an-operator-that-will-not-run)
- [5. Hand a .blend with drivers to a render machine](#5-hand-a-blend-with-drivers-to-a-render-machine)
- [6. Change an existing .blend safely](#6-change-an-existing-blend-safely)

## 1. Write a new headless script

1. Record the target: `blender --version` on the machine that will run the final job, not only yours.
2. Decide the starting state. Generating from nothing: `--factory-startup` plus `bpy_helpers.reset_scene()`. Editing an artist's file: open it and change only named data.
3. Put pure decisions (layouts, naming, frame lists, colour conversion) in functions without `bpy` so they can be tested with ordinary Python.
4. Parse arguments after `--` with `argparse`, with `prog=` set (otherwise the usage line says `blender`).
5. Build with `bpy.data`. Reach for an operator only for import, export, render, save, or a tool with no data equivalent.
6. Set every value the result depends on: engine, resolution and percentage, fps, frame range, samples, seed, view transform, output media type and format, world.
7. Assert instead of looking: object counts, `frame_coverage` for framing, evaluated vertex counts, file size of outputs.
8. Run with `--python-exit-code 1`, then read the whole log once. Deprecation warnings name the next breakage.

Exit check: the command exits 0 from a clean checkout on a second run, and exits non-zero when you break an input on purpose.

## 2. Batch render variants or shots

1. One script that takes every difference as an argument. No editing the script per job.
2. Write a job file (`templates/jobs.example.json`, schema `templates/jobs.schema.json`). Each job lists what it must produce (`expect`, or `frames` with `output`).
3. Preview the commands: `python scripts/batch_render.py jobs.json --dry-run`.
4. Smoke test one job at low samples: `--only <id>`.
5. Run all. Jobs run one at a time unless `--parallel` is given; keep 1 when a later job reads an earlier job's output. When running several at once, set `--threads` to cores divided by jobs.
6. Read `results.json`, then look at the images: `python scripts/frame_sheet.py out/*.png --sheet sheet.png`.
7. After fixing a failure, rerun with `--resume`: jobs whose command and input files are unchanged and whose outputs are intact are skipped. `--resume` does not notice changes to modules that a job script imports or to textures and linked libraries; drop the flag after editing those.

Decision: one process per job (default, isolates crashes and state) or one process looping over variants (saves load time when the scene is heavy; then reset changed properties between variants and verify outputs per variant).

## 3. Port a 4.x script to 5.x

1. Run `api_probe.py --deprecated --out probe.json` on the new version, and the same manifest on the old one, then `--diff`.
2. Search the script for these and replace:

| Found in script | Replace with |
|---|---|
| `scene.node_tree`, `scene.use_nodes = True` | a `CompositorNodeTree` node group; 5.0 introduced `scene.compositing_node_group`, which 5.3 marks deprecated in favour of `scene.compositor_effects.new(name)` and `effect.node_group` |
| `action.fcurves`, `action.groups`, `action.id_root` | channelbag of the slot (`anim_utils.action_get_channelbag_for_slot`) |
| `'BLENDER_EEVEE_NEXT'` | `'BLENDER_EEVEE'` (try both, `bpy_helpers.set_engine`) |
| `file_format = 'FFMPEG'` | set `image_settings.media_type = 'VIDEO'` first |
| `scene['cycles']`, `obj['my_addon_prop']` for `bpy.props` data | attribute access; dict access raises `KeyError` |
| `modifier["Socket_2"] = v` (Geometry Nodes, 5.2+) | `modifier.properties.inputs.Socket_2.value = v` |
| `material.use_nodes = True`, `world.use_nodes = True` | delete; node trees always exist, the property is deprecated |
| `bpy.types.Sequence`, `.sequences` | `Strip`, `.strips` |
| `import bgl` | the `gpu` module |
| `'FAST'` boolean solver | `'FLOAT'` |
| File Output `base_path`, `file_slots` | `directory`, `file_name`, `file_output_items` |
| `import rna_info`, `bl_ui_utils` and similar bundled modules | they are private since 5.0; remove the import |
| `GreasePencil` meaning annotations | `Annotation`; `GreasePencil` is now the drawing object type |

3. Render one frame on old and new and compare visually; default shading behaviour changed between versions even where names did not.

Exit check: no `DeprecationWarning` in the log, or each one is listed with a reason.

## 4. Fix an operator that will not run

1. Read the message. `... poll() failed, context is incorrect` or a specific reason such as `Context missing active object`.
2. Look for a data-API equivalent first. Most object, mesh, material, collection and keyframe operators have one.
3. If the operator is needed, give it what its poll asks for with `temp_override`: active object, selection, or window + area + region. `bpy_helpers.with_selection` and `view3d_context` cover the usual cases.
4. Check the return value: `{'CANCELLED'}` is not an exception.
5. Exporting a subset: `temp_override` is not enough. Use `bpy_helpers.stored_selection`, then re-import the file in a fresh scene and compare object count and `world_bounds`; an empty GLB is 132 bytes, so a non-empty-file check passes it.
6. Edit-mode operators need an active mesh and `mode_set`; prefer `bmesh` operating on the mesh data, which needs neither.

## 5. Hand a .blend with drivers to a render machine

1. Keep drivers simple expressions where possible (`driver.is_simple_expression`).
2. If you need Python functions, keep them in one registration script with a `@persistent load_post` handler and ship it next to the .blend.
3. Render with that script before the file: `--python register.py shot.blend`.
4. Verify in the rendering configuration by reading evaluated values at a few frames against the formula (`examples/advanced/verify.py`).
5. Fail the job if the log contains `Error in PyDriver` or `restricted access`.

## 6. Change an existing .blend safely

1. Never save over the input. `bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)` writes a copy without changing the session's file path.
2. Open with `-Y` unless you trust the file.
3. List what exists before touching it; fail if a name you expect is missing rather than creating a new one with that name.
4. Append or link assets with `bpy.data.libraries.load`; a requested name that does not exist comes back as `None`, not an error (observed). Check each entry.

```python
with bpy.data.libraries.load(path, link=False) as (src, dst):
    missing = set(wanted) - set(src.materials)
    dst.materials = [n for n in wanted if n in src.materials]
```
