# P5.4.1 — Review of ten live MEmu searches and local fixes

The authorized cap was 10; 10 used; 0 remain. No search was started for P5.4.1. Never combine these two source versions into one consecutive PASS batch.

| Live source | Used | Audited PASS | PARTIAL | INTERRUPTED | Notes |
|---|---:|---:|---:|---:|---|
| `19c15be` | 3 | 1 | 1 | 1 | #2 left Ice Wizard x17. #3 left x19 and never verified Result/HOME in the same session after losing render and two MEMUC discovery timeouts. |
| `05e91df` | 7 | 5 | 2 | 0 | #3 left Ice Wizard x17, #5 left x18, despite production reporting PASS. All seven verified Result and HOME. |
| Total across both | 10 | 6 | 3 | 1 | No unused searches. |

## Rage result (unchanged)

All 7 battles on `05e91df` used all 4 Rage, at 28 OCR-verified placements overall. Every battle had four distinct points on one row parallel to the troop edge. Worst perpendicular relative error 0.74 px, minimum point separation 52.01 px. That is placement, not gameplay spell-radius coverage. The seven-battle continuation lacked independent foreground/occlusion telemetry.

## Cause and validation

- The Ice Wizard portrait was confirmed as an event grant, but the pale card top did not pass the saturation gate of the small ImgXML portrait path. Final Army Scan omitted the still-visible occupied slot. Use a strong matched portrait with a readable positive count as an alternative to the saturation gate for counted cards only; empty slots and Hero validation retain their existing guards.
- Keep a verified event grant unresolved until depletion is confirmed. A missing card in the final scan is not proof of x0. The two-pixel left trim removes the OCR artifact that turned x19 into x119 on the older interrupted round.
- Replay on all ten final-army crops reproduced the five plus one clear bars and the four visible Ice Wizard leftovers x17/x19/x17/x18. In each leftover case, the real final-scan code on the crop scheduled the recognized slot for recovery without sending input. The subsequent live placement and x0 transition on this patch are not yet verified.
- For the prior MEmu interruption: after the two existing read-only discovery timeouts, try native handle resolution for the exact pinned PID and main HWND, following the native-lookup principle in MyBot. No focus forcing, emulator restart or extra MEMUC timeout. Different or unavailable windows still stop safely. Tested against the actual 860x732 render with both discovery timeouts injected, no input or window/focus change. A natural render-loss recurrence was not reproduced.
- Free live smoke: verified inactivity dialog, one guest Reload Game, then HOME. First menu tap after reload did not verify; the subsequent free smoke on stable HOME opened Attack Menu in 0.93s and returned in 0.93s. Existing foreground stayed unchanged. No Find or desktop mouse input.
- 157 unit tests passing; git diff --check clean. The fix has no new paid live run because the original budget is exhausted.

The earlier P5.4 report and runtime log are retained as historical records, not current full-army verdicts. Only sanitized army bar crops are versioned here. Do not publish before separately validating the corrected build on MEmu.
