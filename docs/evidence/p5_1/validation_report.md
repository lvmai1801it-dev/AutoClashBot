# P5.1 — Windows/MEmu live validation, 2026-12-16

**Incomplete: 6/10 paid searches, five confirmed returns, four verified army-bar + Home outcomes, one partial and one interrupted.** This is not ten consecutive full passes. No Rage card appeared; casting Rage on a real match remains unverified. All six searches used the same Python code commit 9b860c747bfaca9bb454ee2bb8c316d48fec4108 on MEmu index 2 at 860×732 / DPI 96. Local ImgXML and four locally edited portraits were present; those assets are not part of the code commit. No Gem, purchase, Ranked, account switch or emulator restart was performed by the runner.

| Battle | Result | Notes |
|---|---|---|
| 1 | Army bar + Home | 8 Dragon to x0; 3 hero portrait transitions; Frost Mites x3 to x0. |
| 2 | Army bar + Home | Dragon to x0 and 3 hero portrait transitions; Chest Opening → Skip Confirm cleared before battle 3. |
| 3 | Army bar + Home | Dragon to x0 and 3 hero portrait transitions. No reward popup observed. |
| 4 | Partial | First Dragon placement not verified; no blind retry; remaining hero actions and Return Home continued. |
| 5 | Army bar + Home | Dragon to x0 and 3 hero portrait transitions. |
| 6 | Interrupted | Ordinary troops reached x0 and 3 hero portrait transitions observed. No recognized choice at the timed reward overlay; process stopped before seeing the result or Home. |

See [per-battle evidence](results.csv) and the [before](battle_01_army_before.png) / [final visible](battle_01_army_final_visible.png) battle bar crops. The raw map and popup frames are local-only: crops of the map can contain clan labels. No player names, account IDs, raw trace, or third-party asset pack are checked in. Hero evidence is the current portrait transition, not an independent health/ability detector. Do not treat that signal or an absent Rage slot as complete P5.1 coverage. Foreground/background coverage is limited to the observed run; fully covered and simultaneous user-input cases were not rerun.

## Measured

- 114 guest tap calls: median 353.35 ms, max 774.70 ms, including process overhead. The process launch itself was not measured separately.
- 6 guest zoom commands: median 2258.43 ms, max 2318.53 ms, excluding the one-time touchscreen discovery. Before/after scout captures retained locally.
- 6 ONNX + point-selection calls: median 4340.48 ms, max 4514.91 ms.
- 126 troop count OCR calls: median 7.57 ms, max 23.85 ms.
- No mouse capture errors or sampled foreground changes in the six paid runs. Measurements are sampled, not a guarantee about unobserved intervals.

## Implementation and remaining work

MyBot PHMOD v17.6 AttackBar / SelectDropTroop informed slot-based selection; REKTBOT's symmetric pinch is kept through MEMUC (no Windows mouse injection). The commit uses a single ONNX edge even when no collector is matched, retains interior-only spell points, removes the fixed 60-drop cap, and does not count empty/unverified decks as success. Collector-free fallback is regression-tested, not established by these live opponents. The post-run patch waits for a recognized timed reward to resolve without guessing a target, marks a missed verified choice as partial, and still stops on timeout; this is unit-tested, not verified in another paid run. Windows unit suite: 131 PASS including the post-run regression. Four search slots remain unused. Dedicated Continue taps, stricter hero/UI verification, and live Rage still require evidence.
