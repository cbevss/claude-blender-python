# Sources

The documentation hosts docs.blender.org and developer.blender.org refused automated requests, so the same text was read from the Blender project's source repositories, which those sites are built from.

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Python API release notes 5.0 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.0/python_api.md | Blender 5.0 | removals and renames: actions, EEVEE id, media type, bpy.props storage, compositor | 2026-12-22 |
| Python API release notes 5.1 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.1/python_api.md | Blender 5.1 | Python 3.13, exit_pre, cachedir, strip property renames | 2026-12-22 |
| Python API release notes 5.2 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.2/python_api.md | Blender 5.2 | Geometry Nodes modifier inputs, gpu.init, file_path_foreach, all_ids | 2026-12-22 |
| Python API release notes 5.3 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.3/python_api.md | Blender 5.3 | OpenEXR and opentimelineio modules, all_ids ordering, interop_id | 2026-12-22 |
| Python API release notes 4.2 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/4.2/python_api.md | Blender 4.2 | EEVEE identifier, typed IDProperties | 2026-12-22 |
| Python API release notes 4.4 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/4.4/python_api.md | Blender 4.4 | slotted actions, strip renames | 2026-12-22 |
| Python API release notes 4.5 | https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/4.5/python_api.md | Blender 4.5 | deprecations ahead of 5.0, path templates | 2026-12-22 |
| Context.temp_override example | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/doc/python_api/examples/bpy.types.Context.temp_override.1.py | 5.3 branch | override rules: region, area, window; nesting; restoration | 2026-12-22 |
| Application handlers example | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/doc/python_api/examples/bpy.app.handlers.1.py | 5.3 branch | persistent handlers | 2026-12-22 |
| Depsgraph example | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/doc/python_api/examples/bpy.types.Depsgraph.1.py | 5.3 branch | original and evaluated data | 2026-12-22 |
| Gotchas: using operators | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/doc/python_api/rst/info_gotchas_operators.rst | 5.3 branch | poll failures, operator limits | 2026-12-22 |
| Gotchas: internal data and Python objects | https://projects.blender.org/blender/blender/raw/branch/blender-v5.3-release/doc/python_api/rst/info_gotchas_internal_data_and_python_objects.rst | 5.3 branch | stale references, names, lazy updates | 2026-12-22 |
| Manual: command-line arguments | https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.3-release/manual/advanced/command_line/arguments.rst | 5.3 branch | argument meanings and ordering | 2026-12-22 |
| Manual: file paths and path templates | https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.3-release/manual/files/file_paths.rst | 5.3 branch | template variables in output paths | 2026-12-22 |
| Manual: drivers panel | https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.3-release/manual/animation/drivers/drivers_panel.rst | 5.3 branch | driver types, simple expressions | 2026-12-22 |
| Manual: script security | https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.3-release/manual/advanced/scripting/security.rst | 5.3 branch | auto-execution flags | 2026-12-22 |

Behaviour described as observed or tested was run on Blender 5.3.1 (build 6dba84d904e6) and takes precedence where it is more specific than the documentation, for example the exit status cases, driver registration order and view-layer synchronisation.
