# P5.3.3 Battle Recovery and Final Acceptance

**NOT ACCEPTED: 10/10 paid searches; 9 verified HOME; 8 PASS, 1 PARTIAL, 1 INTERRUPTED.**

- Source: `aa7aed06c4c0bb7be08bab6c007e3f0f323a3061`; baseline `740341d`; 149 regression tests passed before live.
- Windows + MEmu 9.5.6.1, index 2, 860x732 DPI 96; BitBlt and MEMUC guest input. One production run.bat, one Start; no game restart, focus forcing, ADB, or manual intervention by the test.
- Approximate wall time including free Home preflight: 1263.8s; only this test's searches counted.
- Independent window samples: {'background': 1214, 'foreground': 246, 'UNKNOWN': 3}; coverage {'covered_25_probes': 1215, 'visible': 248}; errors {}; active native MEmu mouse capture 0, unknown 0. These are sampled observations, not frame counts or continuous coverage. Coverage uses 25 hit probes; no overlay was imposed. Changes to user's mouse position cannot be attributed to the bot.

| Battle | Background samples | Troops | Balloon | Heroes | Rage | Freeze | Event | Reward taps | Final Army Scan | UNKNOWN | HOME | Recovery | Status |
|---|---:|---|---:|---|---:|---:|---|---:|---|---:|---|---:|---|
| [01](battle_01/) | 150/150 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_yeti=3 | 1 | See CSV | 7 | True | 1/1 | PASS |
| [02](battle_02/) | 77/77 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | N/A | 0 | See CSV | 6 | True | 1/1 | PASS |
| [03](battle_03/) | 80/86 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_cookie=8 | 1 | See CSV | 6 | True | 1/1 | PASS |
| [04](battle_04/) | 114/229 | edragon=6; dragon=1 | 2 | minion_prince; warden | 3 | 1 | event_frostmites=2 | 1 | See CSV | 21 | True | 16/16 | PARTIAL |
| [05](battle_05/) | 130/139 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_icegolem=6 | 1 | See CSV | 6 | True | 1/1 | PASS |
| [06](battle_06/) | 81/112 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_cookie=8 | 1 | See CSV | 6 | True | 1/1 | PASS |
| [07](battle_07/) | 122/122 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_cookie=8 | 1 | See CSV | 6 | True | 1/1 | PASS |
| [08](battle_08/) | 232/232 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_yeti=3; event_icegolem=6 | 2 | See CSV | 21 | True | 16/16 | PASS |
| [09](battle_09/) | 82/104 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_ice_hound=2 | 1 | See CSV | 5 | True | 1/1 | PASS |
| [10](battle_10/) | 103/162 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_icegolem=5 | 1 | See CSV | 2 | False | 0/0 | INTERRUPTED |

## Recovery and regression

- The old pending-drop handler stopped after action timeout + 6 s. Unknown/loading/search-like frames during an engaged battle now pause input within the existing 225 s battle deadline. Pending delivery verification is preserved; automatic direct retry is disabled after losing the HUD. Once stable, the existing Final Army Scan refreshes slots; a verified Result returns Home; confirmed Home without Result counts as PARTIAL. A transient Home during the Find request is not an engaged battle.
- Replayed real Warden crops from matches 5, 6 and 7 and the shifted Surrender/Overall Damage HUD from match 8. Replayed Balloon x0, Ram Rider x6, and Gold fallback from the saved Full Rock popup at (431,352). Verified Home event recognition and Pause/Resume/Stop regressions; no fabricated fault in the paid batch.
- Source changes: features/attack.py (passive bounded recovery, safe Home fallback, evidence calls), vision/screen.py (optional labels and markers on actual crops), tests/test_attack.py (pending retention, bounds, Result and Home branches). No new dependency, thread, runner, benchmark gate or timeout. The existing BitBlt, MEMUC guest input, OCR TXT and ONNX stayed unchanged.
- MyBot PHMOD: Other/IsPage.au3 (IsAttackPage, IsMainPage), Attack/ReturnHome.au3 (ReturnHome, ReturnHomeCheckObstacle), Main Screen/checkMainScreen.au3, Other/SaveDebugImage.au3, Attack/GetAttackBar.au3, Attack/Troops/SelectDropTroop.au3 and CheckHeroesHealth.au3, Android/Android.au3 (WinGetAndroidHandle). Applied independent screen cues, fresh captures and small debug crops; no automated restart. REKTBOT references retained: source/attack/deploy_zone.py, source/vision/autoit_ocr.py and error_popup_watcher.py.

## Evidence and limits

- Benchmarks show measured AttackBar, ONNX, collector detection, planning, Find-to-Home and actual recovery where present. Capture, Vision, per-action input and Return Home latency are NOT MEASURED. Reward thresholds are not inferred from timing alone.
- Crops are limited to game UI and the central map, never the desktop or account name/ID. Annotated full map crops remain local because clan text can appear within the map; confirmed placements are in results.csv. Window coverage reports 25 point samples, not whole-window or frame-by-frame certification.
- Run ending with a partial, interrupted or unobserved battle is not acceptance of ten clean battles. If no live recovery is detected, recovery evidence is regression/replay only.

## Runtime errors

- Vòng xử lý gặp lỗi

## Live exceptions and post-run fixes

- **Battle 4 (PARTIAL):** the ray-only planner returned three verified Rage targets; their closest spacing was 25 px, and all three were within 39 px of one another. Rage stopped at x1 rather than reusing a point. Final Army Scan recorded the remainder; automatic Return Home and the next Find succeeded.
- **Battle 10 (INTERRUPTED):** all troops, available Heroes, four Rage, Freeze, and five Ice Golems were verified; Final Army Scan was clear. At 11:32:34.579 ICT the render validation failed and the read-only MEMUC listvms call timed out after 1.5 s. The runner stopped; it did not send another action. A later read-only inspection reached the Battle Result screen; it is not credited as automatic Return Home. The reason Windows invalidated the cached render was not recorded.
- **Recovery:** 39/39 bounded visual recovery episodes reached a recognized state. This includes brief transitions around the normal result/return flow, not 39 independent device faults. Median 1.00 s, P95 1.328 s, max 1.344 s. One device discovery timeout was separate. No restart or manual game input in the batch.
- **Separate fix after the live batch:** source `8156556fddd90b99ba824855660a03d8962db6c6`. Wider candidate sampling only when the four Rage targets are too close or insufficient, constrained to the approach lane and eroded ONNX interior. In a synthetic narrow-mask regression, the prior planner found 3 targets; the new planner found 4 distinct targets with 75.9 px nearest spacing. This is not a live Scout replay. A pinned-instance discovery timeout now gets exactly one extra read-only attempt; a changed instance is still refused. 151 tests passed, including both regressions. No live matches were opened on this fix because the cap was already used.
- **Audit and lines:** Attack 547 to 582 lines (recovery and optional evidence only). Reused pending, deadline, final scan, deployment and PNG writer. No new runtime module/dependency/thread, no change to ONNX weights, BitBlt, MEMUC backend, or OCR templates. ONNX model SHA-256: `10fd58f9d6a21cce00b69ccbfa4228c16246befa3b7fdb503959d5bea87a4391`.
