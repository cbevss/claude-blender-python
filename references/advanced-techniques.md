# Advanced techniques

What separates a script that ran once from one a pipeline can rely on. Timings were taken on Blender 5.3.1, Windows, CPU, on a shared workstation: compare their ratios, not their absolute values.

## Contents

- [Bulk data with foreach_set and foreach_get](#bulk-data-with-foreach_set-and-foreach_get)
- [Instance data instead of duplicating it](#instance-data-instead-of-duplicating-it)
- [Version tolerance by feature, not by number](#version-tolerance-by-feature-not-by-number)
- [Making failures loud](#making-failures-loud)
- [Deterministic output](#deterministic-output)
- [Jobs that can be resumed](#jobs-that-can-be-resumed)
- [Assets and libraries](#assets-and-libraries)
- [Checking a render without a viewport](#checking-a-render-without-a-viewport)

## Bulk data with foreach_set and foreach_get

200,000 vertex positions:

| Operation | Time |
|---|---|
| `vertices.foreach_set("co", array)` (with `vertices.add`) | 0.05 s |
| `vertices.foreach_get("co", buffer)` | 0.009 s |
| Python loop reading `v.co.copy()` | 0.17 s |
| Python loop assigning `v.co` | 0.80 s |

A second run on a quieter machine took 0.02, 0.006, 0.08 and 0.16 s (the last assigning a constant): expect a factor of 7 to 20.

Pass flat `float32` NumPy arrays (NumPy ships with Blender): `co.astype(np.float32).ravel()`. Since 5.0 `mathutils` types expose a `float32` buffer, so `np.array(vector)` is `float32`; accumulate in `float64` yourself if that matters. Call `mesh.update()` afterwards. The same pair works for keyframe points, attributes and `image.pixels`.

## Instance data instead of duplicating it

`bpy.data.objects.new(name, existing_mesh)` creates a second user of one mesh: no geometry is copied and one edit changes all of them. Copy only what must differ (`mesh.copy()`, `material.copy()`). Delete in bulk with `bpy.data.batch_remove(list_of_ids)` rather than one `remove` per block.

## Version tolerance by feature, not by number

```python
if hasattr(scene, "compositor_effects"):            # 5.3
    effect = scene.compositor_effects.new("Comp"); effect.node_group = group
elif hasattr(scene, "compositing_node_group"):      # 5.0 to 5.2
    scene.compositing_node_group = group
else:                                               # 4.x
    scene.use_nodes = True; group = scene.node_tree
```

In 5.x a new group is empty, and a group without a Group Output makes the render finish without writing an image (observed: log line `ERROR No Group Output or File Output nodes in scene`, exit status 0). The smallest working group:

```python
for way in ("INPUT", "OUTPUT"):
    group.interface.new_socket(name="Image", in_out=way, socket_type="NodeSocketColor")
source, sink = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
group.links.new(source.outputs["Image"], sink.inputs["Image"])     # insert effect nodes here
```

This form was run on 5.3.1 with `compositor_effects`; the 5.0 to 5.2 branch is from the release notes, where the input is a Render Layers node.

Feature tests keep working in point releases and in forks. Four traps:

- `hasattr(bpy.ops.x, name)` is always true. Use `name in dir(bpy.ops.x)`.
- `hasattr(bpy.types.X, member)` is false for RNA members. Use an instance or `bpy.types.X.bl_rna.properties`.
- Static RNA enum lists can be incomplete for dynamic enums: `RenderSettings.engine` listed only `BLENDER_EEVEE` while `CYCLES` and `BLENDER_WORKBENCH` were assignable. Probe by assigning inside `try`/`except TypeError`.
- Deprecated is not missing. `prop.is_deprecated`, `deprecated_note` and `deprecated_removal_version` in RNA tell you what will break next; `api_probe.py --deprecated` lists them all.

## Making failures loud

Blender continues after errors in handlers and drivers. Three layers cover it:

1. `bpy_helpers.guard` on every handler, `check_handlers()` after rendering (`render_still` calls it).
2. Log scan for `Traceback`, `Error in PyDriver`, `restricted access disallows`, `cannot save:`.
3. Output check: delete expected files before the run, require them non-empty after it. Without the delete, last week's frame passes today's job.

Exit with `sys.exit(non-zero)` only on failure. An unconditional `sys.exit(0)` at the end of a `--python` script cancels the `-f` or `-a` that follows it.

## Deterministic output

- Set `scene.cycles.seed` (and `use_animated_seed` deliberately), samples, denoiser, threads where it matters.
- Seed Python and NumPy generators explicitly; do not iterate sets to create objects.
- Do not depend on `bpy.data.all_ids` ordering (declared an internal detail in 5.3) or on `.001` suffixes.
- `--factory-startup -Y` removes the user's preferences, add-ons and startup file from the result. Enable a needed add-on explicitly (`--addons name`).

## Jobs that can be resumed

Record, per job, a hash of the job definition, the command and the input files, written only after verification passed. Skip on rerun only when the hash matches and the outputs are intact. A file-exists test alone keeps stale renders after a script change. `batch_render.py --resume` implements this; chunked resumption of long sequences belongs to render-optimisation.

## Assets and libraries

- `bpy.data.libraries.load(path, link=True)` keeps a reference (changes in the library propagate; edit through library overrides). `link=False` appends a private copy. Missing names come back `None`.
- `bpy.data.libraries.write(path, {datablock, ...}, fake_user=True)` saves selected data-blocks to a .blend: a cheap way to publish a material or rig built by script.
- Look up linked data with `bpy.data.objects.get((name, library_path))`, local data with `(name, None)`.
- `bpy.data.file_path_foreach` (5.2 adds sequence, UDIM and cache expansion flags) is the way to collect dependencies before sending a job to another machine.

## Checking a render without a viewport

- Framing: `bpy_extras.object_utils.world_to_camera_view` per bounding-box corner (`bpy_helpers.frame_coverage`); x and y are 0 to 1 inside the frame, z is positive in front of the camera.
- Visibility: `scene.ray_cast(depsgraph, origin, direction)` returns the first object hit.
- Geometry: evaluated vertex counts and `world_bounds` against expected dimensions in metres.
- Picture: a contact sheet (`frame_sheet.py`), then look at it. Numeric checks do not see a black material.
