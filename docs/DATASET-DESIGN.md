# Synthetic dataset design

Version 1 is the unchanged legacy generator used for the original measured experiment. Version 2 introduces persistent invented users and addresses, service checks, four-event sessions, multiple host types, repeated legitimate traffic, weighted HTTP statuses, local timezone offsets and different event spacing by business hour. It preserves the current brute-force and path-traversal categories.

| Profile | Background events/window | Planted events/window | Noise | Difficulty |
|---|---:|---:|---:|---|
| minimal | 12 | 4 | 0.15 | easy |
| standard | 36 | 6 | 0.25 | medium |
| noisy | 100 | 7 | 0.70 | hard |
| stress-test | 500 | 12 | 0.80 | hard |

Four windows per set, five templates per window. The settings can be adjusted with bounded CLI parameters. Auth failures from legitimate recurring sources are capped below the public brute-force threshold (four), ensuring an exact unique source answer. Benign web paths include near-miss distractors. All addresses belong to documentation blocks. All times are fixed relative to the deterministic anchor. Stress-test data is currently generated and verified, while inference is gated by the context budget until long-log support is implemented.

The generator derives exact keys from typed semantic events. The verifier independently interprets exact public template wording, parses raw text, URL-decodes paths and normalizes timezone offsets. Private predicate fields are ignored. A controlled mutation experiment includes six relevant/answer/evidence changes and two negative controls.

The quality gate checks metadata, log chronology, duplicate lines, documentation addresses, expected answer types, explicit source leakage, scope coverage, unique questions, planted evidence and profile constraints. It reports scoped evidence density, attack and question distributions, files' SHA-256 hashes and warnings for limited diversity or repetition. Errors block model execution. Warnings contextualize intentional correlations and repeated expected values.

Counterfactual sets retain each parent ID, variant ID, family, seed, original and transformed answers, line references and rejected-case reasons. They have separate file scopes and private metadata.
