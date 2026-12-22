# Basic: one staged still, composition asserted

Demonstrates a scene built entirely through the data API from `templates/scene.json`, run through `run_script.py`, with the framing checked numerically before rendering.

From the skill root:

```bash
blender -b -t 4 --factory-startup --python scripts/run_script.py -- \
    --result out/basic/result.json examples/basic/plinth_still.py --out out/basic/still.png
```

Expected: `framing {... 'in_frame': True}`, `rendered still.png`, exit 0, and `result.json` with `"exit_code": 0`. Move the camera too close in a copy of the config and pass it with `--config`: the command exits non-zero with the reason.

Status: Tested, Blender 5.3.1, Windows, Cycles CPU.
