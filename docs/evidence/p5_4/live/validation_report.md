# P5.4 Live Battles After Refactor

**NOT ACCEPTED: 3/10 paid searches; 2 verified HOME; 2 PASS, 0 PARTIAL, 1 INTERRUPTED.**

- Source: `19c15be455de95aeb7836b26a35429bdcf3213cb`; baseline `835e75a`; 153 regression tests passed before live.
- Windows + MEmu 9.5.6.1, index 2, 860x732 DPI 96; BitBlt and MEMUC guest input. One production run.bat, one Start; no game restart, focus forcing, ADB, or manual intervention by the test.
- Approximate wall time including free Home preflight: 358.2s; only this test's searches counted.
- Independent window samples: {'background': 359, 'UNKNOWN': 5, 'foreground': 27}; coverage {'covered_25_probes': 361, 'visible': 28, 'UNKNOWN': 2}; errors {'RuntimeError': 2}; active native MEmu mouse capture 0, unknown 2. These are sampled observations, not frame counts or continuous coverage. Coverage uses 25 hit probes; no overlay was imposed. Changes to user's mouse position cannot be attributed to the bot.

| Battle | Background samples | Troops | Balloon | Heroes | Rage | Freeze | Event | Reward taps | Final Army Scan | UNKNOWN | HOME | Recovery | Status |
|---|---:|---|---:|---|---:|---:|---|---:|---|---:|---|---:|---|
| [01](battle_01/) | 49/72 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_cookie=9 | 1 | See CSV | 6 | True | 1/1 | PASS |
| [02](battle_02/) | 232/232 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | N/A | 1 | See CSV | 21 | True | 16/16 | PASS |
| [03](battle_03/) | 74/83 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | N/A | 1 | See CSV | 2 | False | 0/0 | INTERRUPTED |

## Scope and limitations

- These are new authorized searches after P5.4; the earlier free smoke is not part of the count. The unchanged production run.bat used an explicit budget of 10.
- PASS is the production verdict cross-checked against the clear final army scan, Result and HOME crops. Rage points are taken only from verified decrements, not click requests; separation is in screenshot pixels and does not prove that in-game spell radii never overlap.
- See results.csv for per-battle evidence, UNKNOWN transitions and recovery. Recovery counts include short legitimate UI transitions, not necessarily distinct failures.
- Benchmark uses only observed values. Fine-grained capture/vision/input timings and exact event percentage are NOT individually measured on this run.
- Window coverage uses point samples, not continuous or frame-by-frame proof. Annotated full map crops remain local because clan text can appear within the map; verified Rage placements remain in results.csv.

## Runtime errors

- Vòng xử lý gặp lỗi
- At 11:55 ICT in battle 03, the render handle became invalid and both read-only MEMUC listvms attempts timed out. Army depletion was observed, but Result and HOME were not verified in the same session.
- After the stop, fresh captures detected the inactivity popup. No automated reload or additional paid search was sent. Seven authorized searches were unused.
- All three battles verified four Rage decrements, but the coordinates were not collinear. This batch does not validate the separate straight-row fix.
