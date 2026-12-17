# P5.3.2 post-fix live retest

**Separate post-fix retest: 2/2 remaining searches; 2 verified HOME; 2 PASS, 0 PARTIAL, 0 INTERRUPTED.**

- Source: `e38aee422cc246fbe662fefaa86458ceae7f327a`; parent campaign `adddd07`; 147 regression tests passed before live.
- Windows + MEmu 9.5.6.1, index 2, 860x732 DPI 96; BitBlt and MEMUC guest input. One production run.bat, one Start; no game restart, focus forcing, ADB, or manual intervention by the test.
- Approximate wall time including free Home preflight: 198.5s; only this test's searches counted.
- Independent window samples: {'foreground': 127, 'background': 137}; coverage {'visible': 127, 'covered_25_probes': 137}; errors {}; active native MEmu mouse capture 0, unknown 0. These are sampled observations, not frame counts or continuous coverage. Coverage uses 25 hit probes; no overlay was imposed. Changes to user's mouse position cannot be attributed to the bot.

| Battle | Background samples | Troops | Balloon | Heroes | Rage | Freeze | Event | HOME | Recovery | Status |
|---|---:|---|---:|---|---:|---:|---|---|---:|---|
| [01](battle_01/) | 0/103 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_ice_minion=17 | True | 1 | PASS |
| [02](battle_02/) | 137/153 | edragon=6; dragon=1 | 2 | minion_prince; warden | 4 | 1 | event_frostmites=2 | True | 1 | PASS |

## Scope

- Separate production run on the two remaining approved searches after the first run stopped on search 8. Never combine the two source SHAs into a claim of ten consecutive matches.
- Same main Python entry point. The widened Surrender ROI still requires the Overall Damage anchor; verified-Hero portraits are rematched only in the same battle and only when the candidate is unambiguous.
- Offline regression uses original safe HUD and AttackBar crops from battles 5 to 8; no previous results were reclassified.
- Stats are actual samples; the existing observer does not gate capture, focus or input.
