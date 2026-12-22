# Troubleshooting

Symptom, cause, fix. Entries marked (seen) were reproduced on Blender 5.3.1.

## Running

| Symptom | Cause | Fix |
|---|---|---|
| Script failed but the pipeline is green (seen) | exit status is 0 without `--python-exit-code`, or the flag came after `--python` | put `--python-exit-code 1` before every `--python`; use `bpy_cli.run` |
| Nothing renders after a successful script (seen) | the script called `sys.exit(0)`, which quits Blender | return normally on success |
| `ModuleNotFoundError` for a file next to the script (seen) | the script folder is not on `sys.path` | `sys.path.insert(0, str(Path(__file__).resolve().parent))` or `run_script.py` |
| `PYTHONPATH` has no effect (seen) | Blender isolates its Python | `--python-use-system-env`, or edit `sys.path` |
| Arguments reach `argparse` as `blender -b ...` | parsing `sys.argv[1:]` | take what follows `--` |
| Output lands in `C:\` when using `//name` from Git Bash (seen) | MSYS rewrites `//` to `/` | `MSYS2_ARG_CONV_EXCL="*"`, or launch from Python |
| Edits made by `--python` vanish | the .blend was given after the script and replaced the data | order: register script, .blend, edit script, output flags, render |
| `print` output appears above Blender's banner | separate buffers | flush, and search the whole log, not its tail |

## Context and data

| Symptom | Cause | Fix |
|---|---|---|
| `poll() failed, context is incorrect` / `Context missing active object` (seen) | operator run without the context it expects | data API, or `temp_override` |
| Exported GLB is empty, or no OBJ appears, after `{'FINISHED'}` (seen) | exporter reads the stored selection, not `temp_override` | `bpy_helpers.stored_selection` |
| `bpy.context.area` is `None` (seen) | no area is active in background mode | override with an area and region from `window_manager.windows` |
| New object not found in `view_layer.objects` (seen) | view layer not yet synced | `bpy.context.view_layer.update()`, or keep the reference |
| `matrix_world` is the identity or stale (seen) | lazy evaluation | `view_layer.update()` or read from the evaluated object |
| Child jumps when parented (seen) | no parent inverse | set `matrix_parent_inverse` |
| Modifiers missing from vertex data (seen) | reading original data | `evaluated_get(depsgraph).to_mesh()` |
| `ReferenceError: StructRNA of type Object has been removed` (seen) | stale wrapper | do not reuse references after removal, file load or undo |

## Versions

| Symptom | Cause | Fix |
|---|---|---|
| `enum "BLENDER_EEVEE_NEXT" not found` (seen) | renamed back in 5.0 | `bpy_helpers.set_engine` |
| `enum "FFMPEG" not found` (seen) | media type is still `IMAGE` | set `media_type = 'VIDEO'` first |
| `'Action' object has no attribute 'fcurves'` | legacy API removed in 5.0 | channelbags, `bpy_helpers.fcurves` |
| `KeyError: 'key "cycles" not found'` (seen) | `bpy.props` data is no longer in custom properties | use the attribute |
| `id properties not supported for this type` on a Geometry Nodes modifier (seen) | 5.2 moved inputs to RNA | `modifier.properties.inputs.<identifier>.value` |
| `'Scene' object has no attribute 'node_tree'` | removed in 5.0 | compositor node group |

## Animation and drivers

| Symptom | Cause | Fix |
|---|---|---|
| Action assigned, nothing moves (seen) | no slot bound | `action_slot = action_suitable_slots[0]` |
| `Error in PyDriver: expression failed` / `restricted access disallows name` (seen) | custom function not available when the file loaded | persistent `load_post` registration placed before the .blend |
| `NameError` in a driver with `-y` (seen) | loading the file emptied `driver_namespace` | same |
| Driver function missing although the script registered it (seen) | `read_factory_settings` or `open_mainfile` ran afterwards | register after the last load |
| Driver stays broken after registering (seen) | failure is cached on the driver | reassign `driver.expression`, or register before load |
| Handler gone after opening a file (seen) | not `@persistent` | decorate it |
| Handler error, exit 0, frames written (seen) | Blender swallows handler exceptions | `guard` and `check_handlers`; scan the log |

## Rendering from a script

| Symptom | Cause | Fix |
|---|---|---|
| Still saved as `name_####.png` (seen) | `write_still` does not substitute `#` | `scene.render.frame_path(frame=n)` or `bpy_helpers.frame_path` |
| `Cannot render, no camera` (seen) | empty scene | create a camera and assign `scene.camera` |
| Render returns `FINISHED` or exits 0 but writes no image (seen) | compositor group without a Group Output (`ERROR No Group Output or File Output nodes in scene`) | build the group as in `advanced-techniques.md`, or remove the effect |
| `Parse errors in path` (seen) | unknown `{name}` in the output path | path templates: use a known variable or double the braces |
| Batch says `missing output` although frames exist | the .blend saves another format, so the extension differs | set `"extension": ".exr"` (or the right one) on the job |
| `cannot save:` (seen) | path not creatable | create parent folders, check permissions and drive |
| Black frame | no lights, no world, or camera inside geometry | set a world, ray-cast from the camera |
