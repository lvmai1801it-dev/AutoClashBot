# Compact x0 retest on MEmu

**INTERRUPTED**. One paid search in this retest, counted separately from the previous two.
- Runtime SHA: `2e6ce14ed8531fc179a3e42b31299d494af5a969`; 142 unit tests passed before retest.
- MEmu instance 2, 860x732: 200/200 background samples, 200/200 fully covered samples, 33 MEMUC calls.
- Across 33 MEMUC calls with readable foreground endpoints, changes recorded: 0. The other 0 were null, not classified as unchanged.
- Initial and verified deployments: {'edragon': 6, 'dragon': 1, 'balloon': 2, 'rage': 4, 'freeze': 1} / {'edragon': 6, 'dragon': 1, 'balloon': 2, 'minion_prince': 1, 'warden': 1, 'rage': 4, 'freeze': 1, 'event_yeti': 3}.
- Final scan: [[0, 'troops', 'event_yeti', 0], [2, 'troops', 'dragon', 0], [3, 'troops', 'balloon', 0], [6, 'spells', 'rage', 0], [7, 'spells', 'freeze', 0], [5, 'unknown', 'slot 6', None]]; bot-verified Return Home: False.
- Remaining unresolved actions at outcome: unknown.
- This one retest does not certify ten consecutive matches or an unobserved reward type.
- Runtime stop: Fully covered frame no longer established

## Follow-up after this run

The compact x0 fix was verified live: Balloon x2 to x1 to x0. The foreground telemetry did not reproduce the earlier crash. The bot stopped on lost cover proof before observing Result or Return Home. In the last safe frame the Warden (already deployed) had moved into slot 6 behind the Yeti insert. The follow-up recognizer requires its live health bar plus an already-verified Hero portrait before dismissing that unknown slot. The exact saved frame replays without an unknown card; this follow-up has not been tested in a paid battle.
