# Fundamentals

Behaviour marked "observed" was run on Blender 5.3.1 on Windows; the rest follows the linked documentation in `sources.md`.

## Contents

- [The process: one command line, executed left to right](#the-process-one-command-line-executed-left-to-right)
- [Exit codes](#exit-codes)
- [Data API, context and operators](#data-api-context-and-operators)
- [Linking, collections and view layers](#linking-collections-and-view-layers)
- [Dependency graph](#dependency-graph)
- [Transforms and parenting](#transforms-and-parenting)
- [Animation data: slotted actions](#animation-data-slotted-actions)
- [Drivers](#drivers)
- [Handlers](#handlers)
- [Colour, units and names](#colour-units-and-names)

## The process: one command line, executed left to right

```text
blender -b -t 4 --factory-startup -Y --python-exit-code 1 --python register.py shot.blend \
        --python prepare.py -o //frames/f_#### -x 1 -f 1..24 -- --colour "#b4432f"
```

| Argument | Meaning | Position rule |
|---|---|---|
| `-b` | no UI | first |
| `-t 4` | render and task threads (0 = all) | before the render |
| `--factory-startup` (`-X`) | skip the user's `startup.blend` | before anything that depends on the scene |
| `-y` / `-Y` | allow or block Python stored in .blend files | before the .blend |
| `--python-exit-code N` | uncaught exception becomes exit status N | before every `--python` it should cover |
| `file.blend` | load; replaces the scene and render settings | before `-o`, `-E` and scripts that edit the file |
| `--python file.py` | run now | where its effects are needed |
| `-o`, `-F`, `-x` | output path, format, extension | after the .blend, before `-f`/`-a` |
| `-s`, `-e`, `-j` then `-a` | animation range, then render | range before `-a` |
| `-f 1..24` or `-f 1,5` | render these frames; `-3` means third from the end of the range, not frame -3 (observed) | after `-o` |
| `--` | Blender stops reading; the rest is yours | last |

`sys.argv` inside the script is Blender's whole command line (observed: `blender.exe`, `-b`, ... `--`, `--a`, `1`). Take `sys.argv[sys.argv.index("--") + 1:]`, and use an empty list when there is no `--`. `scripts/bpy_cli.py` does this.

Python run this way does not get the script's folder on `sys.path` (observed: a sibling `import` fails), and `PYTHONPATH` is ignored unless `--python-use-system-env` is given. Insert the folder yourself or use `scripts/run_script.py`.

Inside a .blend path, a leading `//` means "relative to the .blend". In Git Bash and MSYS2 an argument starting with `//` is rewritten to `/` before Blender sees it, so `-o //frames/f_` writes to the drive root (observed). Set `MSYS2_ARG_CONV_EXCL="*"` (this also stops `/c/...` paths being converted, so write `C:/...`), or launch from Python with a list of arguments.

Braces in an output path are templates since 4.5: `{blend_name}` is filled in, and an unknown name such as `{sku}` stops the render with exit status 1 (observed). Double them (`{{`) for literal braces.

## Exit codes

All observed on 5.3.1.

| Situation | Exit status |
|---|---|
| Script raises, no `--python-exit-code` | **0** |
| `--python-exit-code 9` before `--python`, script raises or has a syntax error, or file is missing | 9 |
| `--python-exit-code 9` placed after `--python` | **0** |
| `sys.exit(3)` in a script | 3, and later command-line actions never run (`-f`, `-a`) |
| `sys.exit("message")` | 1 |
| `-f` cannot save its image; `-E` names no engine; .blend does not exist | 1 |
| `-f` with no frame number after it | **0**, nothing rendered |
| Exception inside a render or frame-change handler | **0**, frame still written |
| Python driver blocked or failing | **0**, the property keeps a wrong value |

So the exit status is necessary and not sufficient: also read the log for `Traceback` and `Error in PyDriver`, and check that the expected files exist and are new. `scripts/batch_render.py` does all three.

## Data API, context and operators

| Layer | What it is | Use for |
|---|---|---|
| `bpy.data` | every data-block in the file | creating, finding, linking, deleting; the default |
| `bpy.context` | what is active *right now* (scene, view layer, object, area) | reading the scene and view layer; little else in batch code |
| `bpy.ops` | the actions behind menus and shortcuts | import/export, rendering, saving, a few tools with no data equivalent |

An operator takes no object arguments: it reads them from context, returns only `{'FINISHED'}` or `{'CANCELLED'}`, and raises `RuntimeError` when its `poll()` fails (`Context missing active object`, `Expected a view3d region`). Each call also triggers scene updates, so loops get slower as the scene grows. Observed: 500 `primitive_cube_add` calls took 2.4 s and 6.0 s in two runs on a shared machine; 500 linked objects through `bpy.data` under 0.02 s.

Background mode still has a window and, with factory settings, a 3D viewport, but `bpy.context.area` and `region` are `None` (observed). That is why view-dependent operators fail until they are given a context:

```python
with bpy.context.temp_override(window=win, area=area, region=region):
    bpy.ops.view3d.view_selected()

with bpy.context.temp_override(active_object=a, selected_editable_objects=[a, b, c]):
    bpy.ops.object.join()          # works with nothing selected (observed)
```

The override changes what the operator reads from `context`, not the selection stored in the view layer. Exporters read the stored one: with `temp_override(selected_objects=[a])`, `export_scene.gltf(use_selection=True)` returned `{'FINISHED'}` with no nodes in the file, and `wm.obj_export(export_selected_objects=True)` wrote no file at all (observed). Use `bpy_helpers.stored_selection`, or pass `collection="Name"` to the glTF exporter.

A region must belong to the area passed (or the current one), and the area to the window. Overrides nest and are restored when the block ends, unless the data they named is gone (for example after loading a file).

`hasattr(bpy.ops.object, "anything")` is always `True` (observed). Test `"join" in dir(bpy.ops.object)`. The opposite trap: `hasattr(bpy.types.Scene, "camera")` is `False`, because RNA members are not class attributes. Test an instance, or `"camera" in bpy.types.Scene.bl_rna.properties`.

## Linking, collections and view layers

```text
Scene -> collection tree (objects linked into collections; an object may be in several)
      -> view layers -> LayerCollection tree (per-layer exclude, holdout, indirect only)
```

- `bpy.data.objects.new()` creates an orphan. It does not render until linked into a collection of the scene.
- View-layer object lists are refreshed lazily. Right after linking, `view_layer.objects.get(name)` returned `None` until `view_layer.update()` (observed), while `scene.objects` already contained the object.
- `LayerCollection.exclude` removes the collection from that view layer (`visible_get()` is `False`). `Collection.hide_render` removes it from renders in all layers without changing each object's `hide_render`.
- Reach a layer collection by walking `view_layer.layer_collection.children[...]`, not through `bpy.data.collections`.

## Dependency graph

Blender keeps the data you edit (original) and a computed copy (evaluated) with animation, drivers, constraints and modifiers applied.

```python
depsgraph = bpy.context.evaluated_depsgraph_get()   # brings the graph up to date
evaluated = obj.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()                          # after modifiers and geometry nodes
count = len(mesh.vertices)
evaluated.to_mesh_clear()                           # mesh is invalid after this
baked = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)  # a permanent copy
```

A default cube with a level-2 subdivision modifier reports 8 vertices on `obj.data` and 98 on the evaluated mesh (observed).

Updates are lazy: after setting `location`, `matrix_world` still holds the old value until `bpy.context.view_layer.update()` or a depsgraph evaluation. `scene.frame_set(n)` evaluates; assigning `scene.frame_current` does not run the frame change.

References do not survive everything. After `objects.remove(o)`, touching `o` raises `ReferenceError`. Do not keep wrappers across file loads or undo; keep names, or your own mapping, and look them up again.

## Transforms and parenting

`child.parent = parent` keeps the child's local values and therefore moves it: a child at x=1 under a parent at x=5 lands at x=6 (observed). To keep it where it is:

```python
bpy.context.view_layer.update()
child.parent = parent
child.matrix_parent_inverse = parent.matrix_world.inverted()
```

Applying scale without an operator is `mesh.transform(obj.matrix_basis)` followed by `obj.matrix_basis = Matrix()`, with `mesh.flip_normals()` when the determinant is negative, and a `mesh.copy()` first when the mesh is shared (`bpy_helpers.apply_transform`).

## Animation data: slotted actions

Since 4.4 an Action holds **slots** (who is animated), **layers** and **strips**; F-Curves live in a **channelbag** per slot. `Action.fcurves`, `groups` and `id_root` were removed in 5.0.

```python
from bpy_extras import anim_utils
obj.keyframe_insert("location", frame=1)            # still works and creates everything
anim = obj.animation_data
bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
for curve in bag.fcurves:
    ...
curve = action.fcurve_ensure_for_datablock(obj, "location", index=2)   # after assigning action
```

Assigning an existing action to a second object may leave `action_slot` as `None`, and then nothing moves (observed: auto slot `None`, one suitable slot). Set `anim.action_slot = anim.action_suitable_slots[0]` (`bpy_helpers.assign_action`).

## Drivers

```python
curve = obj.driver_add("location", 0)
curve.driver.expression = "frame * 0.5"            # simple expression
var = curve.driver.variables.new(); var.name = "fps"; var.type = "SINGLE_PROP"
var.targets[0].id_type = "SCENE"                   # set id_type before id
var.targets[0].id = scene
var.targets[0].data_path = "render.fps"
```

- **Simple expressions** (literals, `frame`, arithmetic, comparisons, conditional, common maths, `lerp`, `clamp`, `smoothstep`) are evaluated by Blender itself, even with Python auto-execution off. Check `driver.is_simple_expression`. Prefer them.
- Anything else is Python. A function you add to `bpy.app.driver_namespace` must exist **before the file is loaded** in the rendering process. Observed on 5.3.1: opening a file whose driver calls an unregistered or newly blocked function prints `Error in PyDriver`, leaves the value at 0 and exits 0; registering afterwards does not revive the driver until its expression is assigned again; loading a file empties the namespace.
- `bpy.ops.wm.read_factory_settings` is a file load too: register after it, not before (observed: a function installed before `reset_scene()` was gone when the driver ran).
- The reliable recipe: a registration script with a `@persistent` `load_post` handler, placed on the command line before the .blend. Observed to evaluate correctly, also without `-y`. Do not treat auto-execution settings as a sandbox for files you do not trust.

## Handlers

`bpy.app.handlers` are lists of functions. The useful ones for batch work:

| Handler | Fires | Arguments received |
|---|---|---|
| `frame_change_pre` | before evaluation on each frame change | `(scene, None)` |
| `frame_change_post` | after evaluation | `(scene, depsgraph)` |
| `render_init`, `render_complete` | once per render job | two arguments, accept `*args` |
| `render_pre`, `render_post`, `render_write` | per frame | two arguments |
| `load_post` | after a file loads | file path string |
| `save_pre`, `render_cancel` | before saving; on a cancelled render | not observed here, accept `*args` |
| `depsgraph_update_post` | after data changes are evaluated | `(scene, depsgraph)` |
| `exit_pre` (5.1+) | before Blender quits | see the API reference |

- Loading a file removes every handler not marked `@persistent` (observed).
- An animation render calls the frame-change handlers for each frame, then again when it restores the original frame.
- Exceptions inside handlers are printed and swallowed. Wrap them with `bpy_helpers.guard` and call `check_handlers()` after rendering.
- In background scripts `bpy.app.timers` callbacks do not run while your script is running (observed: not called during a 0.3 s sleep), and a `msgbus` subscription did not fire for a change made from Python. Do not build batch logic on either.

## Colour, units and names

- Colour sockets and light colours are scene-linear. A picked hex colour must be decoded: `c/12.92` below 0.04045, else `((c+0.055)/1.055)^2.4` (`bpy_helpers.hex_to_linear`).
- Angles are radians; lengths are metres at the default unit scale; light power is watts (`energy`), multiplied by `2^exposure`.
- A name you ask for may not be the name you get: duplicates gain `.001` and long names are cut (observed: 255 bytes on 5.3). Keep the returned reference.
