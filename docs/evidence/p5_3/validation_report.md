# P5.3 Continuous Battle Stability

- Live source: `ccffab94083fc866d1c86190876c10c5e6a25807`; baseline: `a1b037fa7f0623c9f0120486d8a3711214f01a40`.
- MEmu 9.5.6.1 instance 2, 860x732 DPI 96, Windows / Python 3.12.10. BitBlt capture and MEMUC guest input only.
- 10/10 paid searches, 10 verified Return Home; 8 battle checks passed, 2 partial and 0 interrupted. One process, without restart or manual game input inside the paid batch. Started at 00:03:32, returned home and stopped at 00:24:33 ICT on 2026-12-17. 0 bounded automatic recovery attempts.
- No extra paid searches were started. A successful battle row concerns only what was observed; it does not imply full P5.3 acceptance.

|Battle|Electro|Balloon|Heroes|Rage|Event troops|Home|Status|
|---|---:|---:|---|---:|---|---|---|
|[01](battle_01/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4|event_ice_minion x21; event_yeti x2|True|FULL PASS|
|[02](battle_02/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[03](battle_03/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[04](battle_04/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[05](battle_05/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[06](battle_06/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[07](battle_07/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4|event_yeti x2|True|PARTIAL|
|[08](battle_08/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4|event_icegolem x4|True|PARTIAL|
|[09](battle_09/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4||True|FULL PASS|
|[10](battle_10/)|9/9|2/2|rc; minion_prince; duke; barbarian_king|4/4|event_ice_hound x2; event_ice_wizard x20|True|FULL PASS|

## Live verdict: P5.3 not accepted

- All ten battles deployed 90 Electro Dragons, 20 Balloons, 40 Heroes (Royal Champion, Minion Prince, Dragon Duke and Barbarian King), and 40 Rage. All spell positions were verified inside the ONNX interior, with four distinct points per battle, minimum separation across the ten battles 69.4 px. Warden was not in this lineup.
- Battle #07: Pick a Reward showed Full Rock / **Gold** / Santa's Surprise. This build only recognized Dark Elixir as the non-troop fallback for that layout. The popup expired. Yeti x2 from the earlier popup was already deployed. See [isolated reward labels](battle_07/missed_reward_labels.png).
- Battle #08: Ram Rider was recognized and a drop was sent at (615, 482), but no decrement was confirmed; the action timed out without a retry. The later Ice Golem x4 was confirmed to x0. The source of the missing Ram Rider decrement was not established.
- MEMUC input: 389 samples, zero foreground HWND changes and zero cursor changes immediately across the sampled calls. All battle frames were classified as foreground; this does not establish occluded or background reliability.
- Code: 5 files changed, +129/-11 text lines, including one new PNG. The live checkout had pre-existing, unstaged portrait asset changes listed below. The runtime loads this local catalog. The source SHA identifies the Python changes; this run is not a clean-checkout reproduction. The unrelated assets were not published in this change.

## Fix and source references

- P5.2 #7: bright terrain matched the colored card heuristic. Require periodic dashes on both sides before declaring an empty placeholder, independent of colors; replayed all eight archived attack bars.
- P5.2 #8: the missed popup was Full Rock / Dark Elixir / Santa's Surprise. Prefer supported event troops; use the positively identified free Dark Elixir card when no deployable troop reward is recognized. Replay verified this popup and retained the Ice Wizard choice in the previous failure sample.
- One bounded free menu retry after stable Home. Do not retry any uncertain paid search. A troop retry needs two fresh unchanged ticks after selection and a different safe point. Heroes are not re-tapped on already visible health bars.
- Rage points fan out across more depths within eroded ONNX interior. The 34px illustration is a visual estimate, not proof of a fixed radius. Coordinates and minimum separation are in results.csv; raw frames stay local.
- MyBot PHMOD 17.6: GetAttackBar.au3 / GetAttackBar, ReturnHome.au3 / ReturnHome and ReturnHomeCheckObstacle, Troops/SelectDropTroop.au3 / SelectDropTroop, Troops/CheckHeroesHealth.au3 / CheckHeroesHealth.
- REKTBOT: source/attack/deploy_zone.py / predict, is_safe_point; source/vision/error_popup_watcher.py / _match_center and _watcher_main. Existing event handling still uses fresh, local ROI matching rather than a new watcher.
- 138 unit tests passed before live; battle results are assessed separately.

## Remaining verification

- No dedicated, completely covered-window validation was forced. Input counters and actual foreground status are recorded; a cursor change can be from the owner.
- This lineup did not produce a scrollable or two-row AttackBar, and no generalized scrolling was added.
- Popup stages are not inferred from timing alone. If a stage cannot be read from the saved frame, its 30/70/100 label is not asserted. Exact before/after Hero and Rage frames are available under each observed battle.
- benchmark.csv separates frame capture, Vision, AttackBar, ONNX, collectors, planning and transitions. The maps differ from P5.2, so there is no causal speedup claim.

## Lines

- `features/attack.py`: 440 -> 486 lines
- `vision/screen.py`: 413 -> 441 lines
- `vision/deployment.py`: 106 -> 106 lines
- `tests/test_attack.py`: 737 -> 781 lines

## Local portrait asset state at evidence collection

- `assets/templates/heroes/barbarian_king.png`: SHA-256 `5ec5b838ddb02dc7f3ace3582752433d327acc77da990500cc2db58bb247ed70`
- `assets/templates/heroes/minion_prince.png`: SHA-256 `cfe2dfb8887426bcb49270a68db7f792f0b4cadc9e99c1d27fd27a796e972d53`
- `assets/templates/heroes/warden.png`: SHA-256 `291e2b902b5c4b25490137e4af07257c6aa8d9a277b9640dac30e861387a8d0e`
- `assets/templates/heroes/warden_live.png`: absent from the live checkout
- `assets/templates/troops/dragon.png`: SHA-256 `9ca612bbda2f6b021e97106308f488ef1ec39b5c001577a7adfb9b4d03f25fbc`
