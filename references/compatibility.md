# Compatibility

Statuses: **Tested** (run here), **Documented, not tested** (from release notes or manuals), **Conceptual** (reasoned).

## Environments

| Environment | Status | Notes |
|---|---|---|
| Blender 5.3.1, Windows 11, background, CPU | Tested | scripts, examples, Blender tests |
| Python 3.13 (Blender 5.3.1's bundled and the host's) | Tested | |
| Blender 4.2 LTS to 4.5 LTS | Documented, not tested | helpers branch on features; no 4.x build was available |
| Blender 5.0 to 5.2 | Documented, not tested | |
| Linux, macOS with Blender | Documented, not tested | pure-logic tests are written to run on Linux |
| EEVEE rendering in background mode | Documented, not tested | needs a usable GPU context; all renders here are Cycles CPU or Workbench |
| `bpy` as a Python module from PyPI | Documented, not tested | each release is tied to one Python version |

## Behaviour by version

| Topic | 4.2 LTS to 4.5 | 5.0 | 5.1 | 5.2 | 5.3 |
|---|---|---|---|---|---|
| Bundled Python | 3.11 | 3.11 | 3.13 | 3.13 | 3.13 (Tested) |
| EEVEE engine id | `BLENDER_EEVEE_NEXT` | `BLENDER_EEVEE` | same | same | Tested |
| Actions | slots from 4.4; `action.fcurves` still present | legacy API removed | same | same | Tested: removed |
| Compositor tree | `scene.node_tree` | `scene.compositing_node_group` | same | same | deprecated for `scene.compositor_effects` (Tested) |
| `use_nodes` on scene, material, world | real switch | deprecated, always true | same | same | Tested |
| `media_type` before `file_format` | not present | required | same | same | Tested |
| `bpy.props` data via `obj["name"]` | works | removed | same | same | Tested: `KeyError` |
| Geometry Nodes modifier inputs | `modifier["Socket_2"]` | same | same | `modifier.properties.inputs.<id>.value` | Tested |
| VSE strip types | `Sequence` to 4.3, `Strip` from 4.4 | old property names removed | time properties renamed, old deprecated | same | `Strip` (Tested) |
| `bgl` module | deprecated | removed | | | Tested: absent |
| `exit_pre` handler, `bpy.app.cachedir` | no | no | added | present | Tested |
| `gpu.init()` in background | no | no | no | added | Documented, not tested |
| `compositor_effects`, built-in `OpenEXR` and `opentimelineio` modules | no | no | no | no | Tested |

The 4.2 to 4.5 and 5.0 to 5.2 cells come from the release notes listed in `sources.md`, except where marked. `bpy_helpers.py` uses syntax valid for Python 3.11.

To check a build you have:

```bash
blender -b --factory-startup --python scripts/api_probe.py -- --out probe.json --deprecated
python scripts/api_probe.py --diff probe-old.json probe.json
```
