# P5.3.1 Final Army Verification

**Verdict: NOT ACCEPTED. 2/10 paid searches, 0 Full Pass.**

- Live source: `3495f4b5f5f6ce17c5d5d34dfe8e18a117764fbc`; baseline: `5c855b289b157d894cd4ba3a8a7460f86ccaa842`.
- MEmu 9.5.6.1 instance 2, 860x732 DPI 96, Windows / Python 3.12.10. BitBlt capture and MEMUC guest input only.
- 2/10 paid searches, 1 verified Return Home; 0 battle checks passed, 1 partial and 1 interrupted. One process and unchanged source. No manual game inputs were used by this test. The runner stopped after the second paid search; the remaining eight were not used. One Final Army Scan recovery; no additional paid activity.
- No extra paid searches were started. A successful battle row concerns only observed behavior. Reward stage and status still require review.

|Battle|Electro|Balloon|Heroes|Rage|Event troops|Home|Status|Background frames|Covered frames|Remaining|Recovery|
|---|---:|---:|---|---:|---|---|---|---:|---:|---|---:|
|[01](battle_01/)|6/6|1/2|minion_prince; warden|4/4|event_yeti x3|True|PARTIAL|945/945|0/945|[[2, 'troops', 'dragon', None]]|1|
|[02](battle_02/)|6/6|1/2|minion_prince; warden|3/4||False|INTERRUPTED|88/88|0/88|Not scanned|0|

## Observed failures and live coverage

- Battle 01 (PARTIAL): verified 6/6 Electro Dragon, 1/1 Dragon, 1/2 Balloon, 2/2 Heroes (Minion Prince and Grand Warden), 4/4 Rage, 1/1 Freeze and 3/3 Yeti. The final scan first flagged slot 5 as unknown, then re-scanned after the reward and verified the three Yeti. A later scan still read Dragon's quantity as unknown after the bar shifted; the second Balloon deployment remained unverified. Manual inspection of the final AttackBar crop shows the Balloon card grey at x0. The second Balloon was not missed visually; the bot did not verify the decrement. The battle stays PARTIAL. The bot returned to Home.
- Battle 02 (INTERRUPTED): verified 6/6 Electro Dragon, 1/1 Dragon, 1/2 Balloon, 2/2 Heroes, and 3 Rage before stopping. The reporting adapter used `int(GetForegroundWindow())` after a guest call; Windows briefly returned a null handle. The adapter raised after the call, so its last action is not counted as verified. This was an instrumentation error, not evidence of MEMUC capture failure. The test-only adapter now records null without conversion; it has not been re-run in a paid match.
- Both real fights were unfocused: 1,033/1,033 recorded frames. No fully covered **battle** was reached. Free preflight did verify HOME to ATTACK_MENU and back to HOME unoccluded, half covered and fully covered, with stable foreground on six calls. Coverage probes under the temporary window: 4/6 for partial and 6/6 for full. A moving physical cursor is not proof of bot interference.
- Gold fallback and Ram Rider x6 were replayed from earlier real frames; neither was demonstrated in these paid fights. No evidence is asserted for unobserved 30/70/100 stages. No second batch was started.
- Tracked source and assets matched the tested commit. No raw full-screen errors or uncropped personal/account surfaces are included.

## Fix and source references

- Real Home announcement Complete Your Set!: verified classification and one Dismiss tap returning to Home without changing foreground or cursor; no paid operation.
- P5.3 #7: raw replay of Full Rock / Gold / Santa's Surprise yielded Gold (431,352). P5.2 Dark Elixir and Ice Wizard replays retained correct choices.
- P5.3 #8: archived final bar independently recognized Ram Rider x6 at the second slot. A two-frame Final Army Scan reuses the normal selected-card deployment when troops remain.
- Rage placement uses the existing ONNX mask and spread planner. The 34px circle is annotated and not an assertion about game spell radius.
- MyBot PHMOD 17.6: GetAttackBar.au3 / GetAttackBar, ReturnHome.au3 / ReturnHome and ReturnHomeCheckObstacle, Troops/SelectDropTroop.au3 / SelectDropTroop, Troops/CheckHeroesHealth.au3 / CheckHeroesHealth.
- REKTBOT: source/attack/deploy_zone.py / predict, is_safe_point; source/vision/error_popup_watcher.py / _match_center and _watcher_main. Existing event handling still uses fresh, local ROI matching rather than a new watcher.
- 141 unit tests passed before live; battle results are assessed separately.

## Remaining verification

- Foreground and fully covered frames are measured in the per-battle table. A cursor change can be from the owner.
- This lineup did not produce a scrollable or two-row AttackBar, and no generalized scrolling was added.
- Popup stages are not inferred from timing alone. If a stage cannot be read from the saved frame, its 30/70/100 label is not asserted. Exact before/after Hero and Rage frames are available under each observed battle.
- Benchmark.csv separates frame capture, Vision, AttackBar, ONNX, collectors, planning and transitions. The maps differ from P5.2, so there is no causal speedup claim.

## Lines

- `features/attack.py`: 486 -> 536 lines
- `vision/screen.py`: 441 -> 449 lines
- `vision/deployment.py`: 106 -> 106 lines
- `tests/test_attack.py`: 781 -> 823 lines

## Runtime warnings

- Skipped army slot 3: Thả quân: not verified; no retry
- Final Army Scan found remaining or unreadable slots: [(4, 'unknown', 'slot 5', None)]
- Final Army Scan found remaining or unreadable slots: [(2, 'troops', 'dragon', None)]
- Skipped army slot 3: Thả quân: not verified; no retry

## Runtime stop

- int() argument must be a string, a bytes-like object or a real number, not 'NoneType'

## Runtime template SHA-256

- `assets/templates/heroes/barbarian_king.png`: `5ec5b838ddb02dc7f3ace3582752433d327acc77da990500cc2db58bb247ed70`
- `assets/templates/heroes/duke.png`: `1567cb38612c2d7c2cc67ffbb1b56d70e527ff9c410ec94243da06f6018b96f4`
- `assets/templates/heroes/minion_prince.png`: `cfe2dfb8887426bcb49270a68db7f792f0b4cadc9e99c1d27fd27a796e972d53`
- `assets/templates/heroes/rc.png`: `09fc4084b42933e4e3589e3f30f0a55e625cb05bcd1426cf2d41c6953bb30ae2`
- `assets/templates/heroes/warden.png`: `291e2b902b5c4b25490137e4af07257c6aa8d9a277b9640dac30e861387a8d0e`
- `assets/templates/popups/battle_reward_dark_elixir.png`: `ce5c0f5cacbb6a09e8eb07e81055e3208fb910bef9d74db2d1933b0294a89473`
- `assets/templates/popups/battle_reward_elixir.png`: `78b22ebf07308cb39012aaa178df7da4c890d113366eb8536d4d5d79449971f4`
- `assets/templates/popups/battle_reward_gold.png`: `3cc22908218cbc85b23594d8e7cbe3045bf63e996c91692215b063705e5f37f8`
- `assets/templates/popups/battle_reward_troop_cookie.png`: `9f2368860747b68e35524a78646184aed6ec6e593457f1375f1b265c47d11cbb`
- `assets/templates/popups/battle_reward_troop_frost_yeti.png`: `ce4a66458927018fc99be500e5763b833aa458800177c9397501a4208b2cb2ef`
- `assets/templates/popups/battle_reward_troop_frostmites.png`: `8e1bcc4be9e3eececcff336d79a82768a09fb36a29d68177666af67f48fb347f`
- `assets/templates/popups/battle_reward_troop_ice_hound.png`: `364f14eb9f6b2a62c43468c2026e27cc0f3366ee28385fe6461babd5505df0cf`
- `assets/templates/popups/battle_reward_troop_ice_minion.png`: `207c12ee9e070001ccaedd93b1ad19c3c1ba52f28b56c5ea1143e6572899f30f`
- `assets/templates/popups/battle_reward_troop_ice_wizard.png`: `b3aa866388c8ebb2eef72b9aa491619e6193d5cdf7986562c0dc8845e786f51a`
- `assets/templates/popups/battle_reward_troop_icegolem.png`: `a73b9d27d9454a1c8e27e7f2f382cedc44be9dee8f0407f8260805bdf4baf2f7`
- `assets/templates/popups/battle_reward_troop_ramrider.png`: `50bf31a807f812cbec81050fd84ea579ed90542deebb367b25603124fd163a2a`
- `assets/templates/popups/connection.png`: `87babfaaf3200ee08fc4651ca4b0dcabb83443823bf3532596f87a2ae1de2912`
- `assets/templates/popups/currency.png`: `fdb57a724f8511877041ab5b9c89abda68d93108809d2801b1ff13a380f93b26`
- `assets/templates/popups/currency_compact.png`: `727ea9a94b9d00544be4904136786b0978c10a99b9a7f45e76613ce28116d907`
- `assets/templates/popups/full.png`: `41daa74408ceea4145b10ab71021a253155d1f8ebc19aec06f34e77925cd6c34`
- `assets/templates/popups/home_event_dismiss.png`: `71d898e2d196f754f1ca11138c3a4a65af23eeaae4097d748e139f9f81f751dd`
- `assets/templates/popups/home_event_title.png`: `132e145627fa20542059ee9c1fda38d52de1e17cee6547132d4fb497e299d962`
- `assets/templates/popups/inactivity.png`: `5bcfb19f17c58ab78e144df42f703a544a5798b29ddc187d64dbe94d02b8ccfa`
- `assets/templates/popups/inactivity_android.png`: `f5543b0436ed7e7729d9438415dd50a84f4ff37531aaadac260dd2909ae5aa7e`
- `assets/templates/popups/reward.png`: `10d6f5aeb49c698778d774ee793f59f54d914e4c0e2bdd8c7de03e3481321bff`
- `assets/templates/popups/reward_end.png`: `d9bbf5d1349bc4bd579f5b5a66a9e7bb0813515337226dbed1641007dc6e3f33`
- `assets/templates/spells/freeze.png`: `f28028c9892912dbc3832d399effc31624516f737f9ceb581313024cef8d1d34`
- `assets/templates/spells/rage.png`: `0c338d12cdefaea8239753ca101af256e5c31bddf8e6e76ed49350c9e0a79f15`
- `assets/templates/troops/balloon.png`: `40d8f3a11e06dc48ca2e9f2af0fcc44ef259df6fc9cd24fe3c02734e9adc0662`
- `assets/templates/troops/barbarian.png`: `f6c066906e6d99f9fe748cb1a6395b30288b4d1c2e3e35d3a840028e63c1a3d0`
- `assets/templates/troops/dragon.png`: `9ca612bbda2f6b021e97106308f488ef1ec39b5c001577a7adfb9b4d03f25fbc`
- `assets/templates/troops/edragon.png`: `b7d3b995287b2d46f14b24f1dc1984a8278e0de388849873d5a6a5920d7d0caa`
- `assets/templates/troops/event_cookie.png`: `dc69307d561937464b56ad32c6af413f0eb38736ccfcd09763b2163c42128a7e`
- `assets/templates/troops/event_elephantrider.png`: `b8b00ac1804491009653258a8bfc683a592fb5d276898c525f822823506a5e72`
- `assets/templates/troops/event_frostmites.png`: `96f20c50aa01ddb155ab65d5ae198ea5ca7b3bfc653cd64084801e17cf672a50`
- `assets/templates/troops/event_ice_hound.png`: `b0a4ca428c83f4f8bdd6e8d3347829d6bea1a5bdc6f8f1a104417ab9fc875cd8`
- `assets/templates/troops/event_ice_minion.png`: `9097bf673cb41edcc95cf37b8d5686e8b7f6b9e08cd6748d019c2b68df9b3832`
- `assets/templates/troops/event_icegolem.png`: `34a876a2dbef93d275f3fe7de802e8842bf51a27366fe8795cd2f2e8ad66bc21`
- `assets/templates/troops/event_ramrider.png`: `4b730b6d79717dc399fb86838fe662e24c7cbb22e2671592fb4ec9e4e6dd5059`
- `assets/templates/troops/event_yeti.png`: `c7b5eb2fcb08a41c88ed527e5eccd4bd2f5be785deb12e786362cb01ef7f6be3`
- `assets/templates/troops/valkyrie.png`: `1364ec1fb2e6b5b80376a203cd21e3d3852cd4130cdfea5edee2e68e0615d3a7`
