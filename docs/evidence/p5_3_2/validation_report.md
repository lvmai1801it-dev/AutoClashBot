# P5.3.2 Stable Production Loop

**NOT ACCEPTED: 8/10 paid searches; 7 verified HOME; 4 PASS, 3 PARTIAL, 1 INTERRUPTED.**

- Source: `adddd07fc334ea7d4d4ba038c5039dc7e44ef7ed`; baseline `fad9669`; 145 regression tests passed before live.
- Windows + MEmu 9.5.6.1, index 2, 860x732 DPI 96; BitBlt and MEMUC guest input. One production run.bat, one Start; no game restart, focus forcing, ADB, or manual intervention by the test.
- Approximate wall time including free Home preflight: 744.5s; only this test's searches counted.
- Independent window samples: {'background': 707, 'foreground': 260}; coverage {'covered_25_probes': 707, 'visible': 260}; errors {}; active native MEmu mouse capture 0, unknown 0. These are sampled observations, not frame counts or continuous coverage. Coverage uses 25 hit probes; no overlay was imposed. Changes to user's mouse position cannot be attributed to the bot.

| Battle | Background samples | Troops | Balloon | Heroes | Rage | Freeze | Event | HOME | Recovery | Status |
|---|---:|---|---:|---|---:|---:|---|---|---:|---|
| [01](battle_01/) | 106/106 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_ice_minion=18 | True | 1 | PASS |
| [02](battle_02/) | 132/132 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_ice_minion=20 | True | 1 | PASS |
| [03](battle_03/) | 100/100 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_frostmites=3 | True | 1 | PASS |
| [04](battle_04/) | 71/71 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | - | True | 0 | PASS |
| [05](battle_05/) | 121/121 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_cookie=8 | True | 1 | PARTIAL |
| [06](battle_06/) | 85/200 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_yeti=2 | True | 1 | PARTIAL |
| [07](battle_07/) | 0/107 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_frostmites=3 | True | 1 | PARTIAL |
| [08](battle_08/) | 0/26 | - | 0 | - | 0 | 0 | - | False | 0 | INTERRUPTED |

## Root causes and scope

- P5.3.1 wrapped production calls in test observers. A Windows NULL foreground HWND was converted with int(), and the coverage probe asserted before guest input when it could no longer prove the artificial cover. Both could interrupt gameplay independently of MEMUC. P5.3.2 runs the normal entry point with neither wrapper nor coverage assertion. Its separate sampler reports UNKNOWN without participating in any game decision.
- File log open failure now warns on console; PNG failure warns only in the image writer. Runtime rotating file handlers already contain emit errors. Existing action/state verification and actual native mouse-capture refusal remain enabled.
- A newly validated render HWND invalidates geometry and slot hints and checks a fresh frame, keeping already-issued actions pending rather than repeating them; this exact failure was not forced during live testing.
- Final scan remains bounded and shares the deployment path. Production now logs the terminal scan and writes optional UI crops; source keeps the existing OCR TXT, ONNX and XML assets. Attack source 540 -> 548 lines; no added dependency, module, thread, isolated runner, or new timeout.
- Reference code: MyBot PHMOD v17.6 GetAttackBar.au3 / GetAttackBar, Troops/CheckHeroesHealth.au3 / CheckHeroesHealth, Troops/SelectDropTroop.au3 / SelectDropTroop, ReturnHome.au3 / ReturnHomeCheckObstacle and ReturnHomeMainPage, Android.au3 / WinGetAndroidHandle, Main Screen/checkMainScreen.au3 / checkMainScreen, Other/SetLog.au3 / SetDebugLog. REKTBOT: source/vision/autoit_ocr.py, source/attack/deploy_zone.py, source/vision/error_popup_watcher.py.

## Evidence and limitations

- See results.csv for individual deployments, final scans, Rage points, reward taps and warnings. Battle Result/Home images contain only the verified UI buttons; no desktop crops or account fields.
- See benchmark.csv for observed AttackBar, ONNX inference, collectors, planning and verified battle cycle latency. Fine-grained Capture, Vision, OCR, MEMUC and Return Home latency were not instrumented in this production run. input_validation.csv is from the independent sampler; raw cursor coordinates are excluded.
- Reward stages are not claimed unless visually identified from evidence; a reward tap is not a proof of a given 30/70/100 stage. Actual null foreground and logger write failure were not forced in a paid fight.

## Runtime errors

- Battle 8: after a verified game tap, the Surrender button text shifted to (25,588), outside its old ROI ending at y=580. The timer variants scored .829 and .891, below their thresholds. Overall Damage scored .971. A saved live HUD shows Electro Dragon x5 (one troop visibly deployed). No second tap was sent; end state was not verified by this session.
- Battles 5, 6 and 7: Warden was deployed and verified when its health bar appeared; the later scan flagged its card when the health bar disappeared. The original partial verdicts are retained.

## Post-fix retest (separate source SHA)

See the [two remaining searches](retest/validation_report.md), [results](retest/results.csv), and [metrics](retest/benchmark.csv). Source `e38aee422cc246fbe662fefaa86458ceae7f327a`; **2/2 PASS**, both auto-returned HOME, zero lifecycle errors. Deployed both Heroes, Balloon x2, Rage x4, Freeze x1, and the granted Ice Minions / Frostmites; final scans had no remaining or unknown cards. One verified [free Return Home after the interrupted battle](recovery_after_battle_08/) was performed before the retest and is not a return by the first production session.

The Surrender ROI was widened but still requires Overall Damage. The Warden fix stores a portrait only after verified deployment and rematches it only when unambiguous within that battle. Both fixes replay the original live failure crops; the exact shifted HUD failure was not forced during the two live retests. Unit tests: 147 PASS. No additional search beyond the 10 total cap. The 8 + 2 results span two SHAs, so **P5.3.2 does not meet acceptance for 10 consecutive clean battles on one version**.

Ponytail review: retain the existing runner, input, OCR and scanner; reuse the crop writer; remove the duplicate ArmyBar constant; no new module, dependency, production benchmark gate or timeout. Final Attack LOC: 547 lines versus 540 at baseline. Neither restart nor application focus was forced. Live snapshots track focus/coverage independently; zero native capture observations do not prove continuous absence. Exact reward percentage and fine-grained pipeline/input latency were not individually verified.
