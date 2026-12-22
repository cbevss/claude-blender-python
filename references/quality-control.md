# Quality control

Sign-off checks for Blender automation. A script is not done until the applicable rows pass.

## The script

| Check | Pass criterion |
|---|---|
| Clean run | `blender -b --factory-startup --python-exit-code 1 ...` exits 0 from a fresh checkout |
| Failure is visible | break one input (bad path, bad colour, missing object): exit status is non-zero |
| Arguments | `--help` works; a value containing spaces survives; unknown options fail |
| No hidden state | no reliance on the startup file, preferences, selection or a saved UI layout |
| Operators | each `bpy.ops` call has a reason (no data-API equivalent) and its context is supplied |
| Deprecations | the log has no `DeprecationWarning`, or each is listed with a plan |
| Repeatability | two runs produce the same object names, transforms and render settings |

## The batch

| Check | Pass criterion |
|---|---|
| Logs | one per job, containing the command line |
| Verdict | exit status, log scan and output check all pass |
| Stale output | expected files are removed before the job starts |
| Timeout | every job has one, shorter than the delivery window |
| Frame count | files present equals frames requested; none are zero bytes |
| Summary | machine-readable results file written even when jobs fail |

## The output

| Check | Pass criterion |
|---|---|
| Resolution and fps | equal to the brief; `resolution_percentage` is 100 |
| Colour | view transform and look set explicitly; input colours converted to linear |
| Framing | subject inside the frame on first, middle and last frame; margin of at least 5% where the brief asks for safe area |
| Animation | evaluated values at sample frames match the intended numbers within 0.001 |
| Loop | the frame after the last equals the first (key it, do not render it) |
| Exports | re-imported in an empty scene: object count and size in metres match the source |
| Eyes | a contact sheet has been looked at |

## Handing over a .blend

| Check | Pass criterion |
|---|---|
| Opens with scripts blocked | state what stops working with `-Y`; nothing should, unless documented |
| Registration | any driver or handler functions ship as a script with `@persistent` registration |
| Paths | textures and libraries are relative (`//`) or packed |
| Version | the Blender version that saved it is recorded; older versions may not open it |
