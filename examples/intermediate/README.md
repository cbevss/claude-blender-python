# Intermediate: colourway batch, and a failure that exits 0

`variant.py` takes every difference as an argument after `--`; `jobs.json` lists four colourways; `batch_render.py` runs one Blender per job, writes a log for each and verifies the files.

From the skill root (set `BLENDER` or put `blender` on PATH):

```bash
python scripts/batch_render.py examples/intermediate/jobs.json --out out/colourways --threads 4
python scripts/frame_sheet.py out/colourways/*.png --sheet out/colourways_sheet.png --columns 2 --width 472
```

Expected: `4 of 4 jobs passed or were already done`, four PNGs, `results.json`, `logs/`. Add `--resume` to a second run and all four are skipped.

Then the trap:

```bash
python scripts/batch_render.py examples/intermediate/jobs.broken.json --out out/broken
```

`broken_handler.py` raises in a `render_pre` handler. Blender writes the frame and exits 0; the driver reports `failed` with the traceback line and itself exits 1. That is the expected result.

Status: Tested, Blender 5.3.1, Windows (Cycles CPU; the broken case uses Workbench).
