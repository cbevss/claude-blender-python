# Advanced: a looping teaser that renders from a saved .blend

Three jobs, in order:

1. `build`: `build_shot.py` creates the device, 48 linked-data tick marks, a parented turntable keyed on a slotted action, a simple-expression driver on the knob and a Python driver on the lamp, checks framing on four frames and saves `shot.blend`.
2. `verify`: opens the file in a new process with scripts blocked (`-Y`), `register.py` loaded first, and compares evaluated emission and rotation against the formulas.
3. `frames`: renders frames 1 to 24 with the same registration.

```bash
python scripts/batch_render.py examples/advanced/jobs.json --out out/teaser --threads 4
python scripts/frame_sheet.py out/teaser/frames --gif out/teaser/teaser.gif --fps 24 --width 480
```

Expected: three jobs pass, `checks.json` with no failures, 24 frames. Frame 25 would equal frame 1, so the GIF loops without a repeated frame.

To see why `register.py` matters, open the file without it:

```bash
blender -b -t 4 -Y out/teaser/shot.blend -o //bare_#### -f 13
```

Blender prints `Error in PyDriver`, renders the lamp dark and still exits 0.

Status: Tested, Blender 5.3.1, Windows, Cycles CPU (the last command's behaviour is asserted by `tests/test_blender.py`).
