# Changelog

All notable changes to this skill are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] - 2026-12-22

### Added

- `SKILL.md` working manual for headless bpy automation: approach table, command-line order, workflow with exit checks, rules, failure table, acceptance criteria.
- References: fundamentals, workflows (including 4.x to 5.x porting), advanced techniques, troubleshooting, quality control, compatibility and sources.
- Scripts: `bpy_cli.py`, `run_script.py`, `bpy_helpers.py`, `bootstrap_scene.py`, `batch_render.py`, `api_probe.py`, `frame_sheet.py`.
- Templates: scene preset, batch job example and schema, API probe manifest.
- Examples: staged still, colourway batch with a deliberate silent failure, looping teaser with drivers rendered from a saved .blend.
- Tests for the pure logic and, where Blender is available, for the documented Blender behaviour.
- Previews rendered by the examples.
