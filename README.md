<p align="center">
  <img src="assets/banner.svg" alt="Blender Python: Reliable headless Blender automation with bpy" width="100%">
</p>

# Blender Python

> With this skill installed, Claude writes Blender automation that runs headless, works across the 4.x to 5.x API changes, and reports failure when something fails.

[![Validate](https://github.com/cbevss/claude-blender-python/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-blender-python/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-blender-python?sort=semver)](https://github.com/cbevss/claude-blender-python/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A `bpy` script can work in the text editor and fail on a render machine, or worse, succeed there with the wrong picture: Blender exits 0 after an error in a handler or a blocked driver. This skill covers the parts of Blender scripting that decide whether automation can be trusted: the data API and when an operator is unavoidable, context overrides, the dependency graph, command-line order, drivers and handlers in background renders, batch jobs, and the API differences between versions.

It ships working tools: a runner for arguments after `--`, context-free helpers, a scene bootstrap, a batch driver with per-job logs and verdicts, and a probe that reports which API names exist in the Blender you actually have.

![Four colourways of a cylindrical speaker rendered by the batch example](assets/previews/colourways.png)

Rendered by `examples/intermediate/variant.py` through `scripts/batch_render.py`, assembled by `scripts/frame_sheet.py`. Blender 5.3.1, Cycles CPU, 48 samples.

## What it does

- Chooses between `bpy.data`, `bpy.ops` with `temp_override`, and `bmesh`, with the reasons.
- Writes command lines in the order Blender executes them, with arguments after `--` and meaningful exit codes.
- Handles evaluated data, lazy view-layer updates, parenting, slotted actions, drivers and handlers without a UI.
- Runs variant and frame batches with a log per job, timeouts, resume, and checks that files were written by this run.
- Ports 4.x scripts to 5.x and probes a build for missing or deprecated names.

## Use cases

- Rendering product colourways or localised versions from one parameterised script.
- A render step in a pipeline that must go red when a frame is wrong or missing.
- Upgrading a studio's scripts from 4.x to 5.x.
- Diagnosing `poll() failed, context is incorrect`.
- Handing a `.blend` with driven animation to another machine.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-blender-python --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-blender-python --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-blender-python.git ~/.claude/skills/blender-python
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-blender-python.git "$HOME\.claude\skills\blender-python"`. For a single project, clone into `.claude/skills/blender-python` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/blender-python`.

To update: `npx skills update blender-python --global`. To remove: `npx skills remove blender-python --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a task matches its description, or call it with `/blender-python` followed by the task.

```text
Turn this Blender script into one that runs headless and takes the colour and output path as arguments.
My render job says it succeeded but three frames are missing. Find out why and make it fail properly.
This add-on script breaks in Blender 5: AttributeError: 'Action' object has no attribute 'fcurves'. Port it.
bpy.ops.object.join() says context is incorrect when run with -b. Fix it.
Render these 20 label variants overnight, resume if the machine restarts, and give me a summary.
The driver works when I open the file but the farm renders the light black.
Which of these API names exist in our Blender 4.2 and which in 5.3?
```

## Example output

The advanced example builds a shot, saves it, verifies its drivers in a second process with scripts blocked, then renders 24 frames.

![Looping turntable swing of a small device with a pulsing light bar](assets/previews/teaser.gif)

Produced by `examples/advanced/jobs.json` through `scripts/batch_render.py` and `scripts/frame_sheet.py`. Blender 5.3.1, Cycles CPU, 24 samples.

![A plinth with a blue block and a brass-coloured sphere](assets/previews/basic_still.png)

`examples/basic/plinth_still.py`, which refuses to render unless the subject is inside the frame. Blender 5.3.1, Cycles CPU, 48 samples.

The batch driver on a job whose render handler raises, where Blender itself exits 0:

```text
failed  silent-failure (324.12 s)
        Traceback (most recent call last):
0 of 1 jobs passed or were already done
```

The time includes queueing for a shared Blender; Blender's own log shows the frame saved 1.5 seconds after launch.

Part of `api_probe.py` on Blender 5.3.1:

```text
Blender 5.3.1
missing    legacy_action_fcurves      Action.fcurves
present    temp_override              Context.temp_override  [not an RNA function]
deprecated compositing_node_group     Scene.compositing_node_group  [Use compositor_effects instead.]
present    compositor_effects         Scene.compositor_effects
present    eevee_id                   render.engine
missing    eevee_next_id              render.engine
missing    obj_export_legacy          export_scene.obj
missing    bgl_module                 bgl  [No module named 'bgl']
```

## Compatibility

| Item | Status | Detail |
|---|---|---|
| Blender 5.3.1, Windows 11, background, Cycles CPU | Tested | scripts, examples, Blender tests |
| Python 3.13 | Tested | host tools and Blender's interpreter |
| Blender 4.2 LTS to 5.2 | Documented, not tested | from release notes; helpers branch on features |
| Linux and macOS with Blender | Documented, not tested | |
| EEVEE in background mode | Documented, not tested | |

The version-by-version table is in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code. Nothing else.

To run the scripts:

- Blender 4.2 LTS or newer on `PATH`, or `BLENDER` set to the executable (only 5.3.1 was tested).
- Python 3.10 or newer for `batch_render.py` and `frame_sheet.py`.
- Pillow for `frame_sheet.py`.

## Repository structure

```text
SKILL.md                    working manual Claude loads
references/
  fundamentals.md           CLI order, exit codes, data and context, depsgraph, drivers, handlers
  workflows.md              new script, batch, 4.x to 5.x port, poll errors, handoff
  advanced-techniques.md    bulk data, instancing, version tolerance, loud failures, resume
  troubleshooting.md        symptom, cause, fix
  quality-control.md        sign-off checks
  compatibility.md          version matrix
  sources.md                research record
scripts/
  bpy_cli.py                arguments after -- and exit codes
  run_script.py             run a script inside Blender with a result record
  bpy_helpers.py            context-free data-API helpers
  bootstrap_scene.py        empty file to lit scene from JSON
  batch_render.py           job runner with logs, verdicts and resume
  api_probe.py              which API names exist or are deprecated
  frame_sheet.py            contact sheet and GIF
  validate.py               repository validator
templates/                  scene preset, job file and schema, probe manifest
examples/                   basic, intermediate, advanced
tests/                      pytest; Blender tests skip without Blender
assets/                     banner and rendered previews
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

`tests/test_logic.py` covers argument splitting, frame naming, colour decoding, primitive winding, job validation and schema, command order, batch verdicts and resume (against a stand-in launcher), the probe manifest, and `--help` for every script. `tests/test_blender.py` checks the Blender behaviour the guidance relies on; it uses `BLENDER` or `blender` on `PATH` and skips otherwise. `BLENDER_TEST_TIMEOUT` (seconds) raises the per-launch limit on a busy machine. CI runs the validator and pytest on Ubuntu without Blender, so there the Blender tests are skipped.

Local run on 2026-12-22 (Windows 11, Blender 5.3.1, Python 3.13, pytest 9.2.0, Pillow 13.0.0): 68 passed, 0 failed, 0 skipped. Without Blender, as in CI, 45 pass and 23 skip. All three example tiers, the bootstrap command and the probe were also run from the command line.

Not tested: any Blender 4.x or 5.0 to 5.2 build, Linux or macOS with Blender, EEVEE, and the `bpy` PyPI module.

## Troubleshooting

- **Green pipeline, wrong render.** Add `--python-exit-code 1` before every `--python`, and scan the log: handler and driver errors exit 0.
- **`ModuleNotFoundError` for a neighbouring file.** Blender does not add the script folder to `sys.path`.
- **Files appear in the drive root from Git Bash.** `//` was rewritten; set `MSYS2_ARG_CONV_EXCL="*"`.
- **`Blender not found`.** Set `BLENDER` or pass `--blender`.

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Why not just use operators, as the Info editor shows them?** They read context, return only a status, and slow down as the scene grows. In one measurement here, 500 cubes took 2.4 to 6 s with operators and under 0.02 s with the data API.

**Do I need `--factory-startup`?** For generated scenes, yes: otherwise the user's startup file and preferences change the result. When editing an artist's file it mainly keeps their add-ons out.

**Is it safe to open any `.blend` with `-Y`?** It blocks the file's own scripts, but do not treat it as a sandbox, especially if your process registers functions that drivers can call.

**Does it render on a GPU?** The bootstrap sets Cycles to CPU. Device selection belongs to Blender Cycles Rendering.

## Known limitations

- Only Blender 5.3.1 was available; 4.x behaviour is from documentation.
- The log scan looks for known failure lines. An error a script catches and prints in another form is not detected.
- `--resume` hashes the job, command and files named on it, not imported modules, textures or linked libraries.
- A job's timeout stops the process it launched. If `BLENDER` points to a wrapper script, Blender itself may keep running.
- `apply_transform` does not compensate children, and `join_meshes` does not carry over shape keys or vertex groups by name.

## Related skills

- [blender-cycles-rendering](https://github.com/cbevss/claude-blender-cycles-rendering): sampling, denoising, passes and colour management.
- [blender-geometry-nodes](https://github.com/cbevss/claude-blender-geometry-nodes): node trees from Python.
- [blender-procedural-modelling](https://github.com/cbevss/claude-blender-procedural-modelling): bmesh modelling, bevels and mesh hygiene.
- [blender-camera-rigging](https://github.com/cbevss/claude-blender-camera-rigging): camera rigs and moves.
- [cinematic-lighting](https://github.com/cbevss/claude-cinematic-lighting): lighting design.
- [render-optimisation](https://github.com/cbevss/claude-render-optimisation): render budgets and resumable sequences.

The full collection: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections backed by documentation or a reproducible run are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party assets are bundled; all preview images are procedural renders made by this repository's code.
