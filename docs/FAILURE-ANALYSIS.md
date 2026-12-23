# Original-run failure analysis

All twelve noncorrect responses from the frozen llama3.2:3b run were reviewed. The observable categories describe output mismatches; internal model reasoning remains unknown. Full evidence records and raw replies are in [failure-analysis.json](records/failure-analysis.json).

| Question | Incident / operation | Raw response | Expected | Parsed (v1) | Evidence lines | Observable category |
|---|---|---|---|---|---|---|
| Q01 | brute_force / count | `{"answer":"8"}` | `7` | `None` | 6, 8, 9, 11, 13, 15, 18 | output formatting failure |
| Q02 | brute_force / ip | `{"answer":"198.51.100.22"}` | `203.0.113.238` | `198.51.100.22` | 6, 8, 9, 11, 13, 15, 18 | incorrect source attribution |
| Q04 | brute_force / last | `{"answer":"2026-01-01T08:01:49+00:00"}` | `2026-01-01T08:02:24+00:00` | `2026-01-01T08:01:49+00:00` | 18 | temporal reasoning error |
| Q06 | path_traversal / count | `{"answer":8}` | `7` | `8` | 2, 5, 7, 8, 10, 11, 12 | counting error |
| Q07 | path_traversal / ip | `{"answer":"2"}` | `203.0.113.95` | `None` | 2, 5, 7, 8, 10, 11, 12 | output formatting failure |
| Q09 | path_traversal / last | `{"answer":"2026-01-01T09:01:46Z"}` | `2026-01-01T09:02:24+00:00` | `2026-01-01T09:01:46+00:00` | 12 | temporal reasoning error |
| Q11 | brute_force / count | `{"answer":8}` | `7` | `8` | 2, 4, 5, 7, 10, 12, 14 | counting error |
| Q12 | brute_force / ip | `{"answer":"198.51.100.126"}` | `203.0.113.200` | `198.51.100.126` | 2, 4, 5, 7, 10, 12, 14 | incorrect source attribution |
| Q14 | brute_force / last | `{"answer":"2026-01-01T10:02:53+00:00"}` | `2026-01-01T10:02:24+00:00` | `2026-01-01T10:02:53+00:00` | 14 | temporal reasoning error |
| Q16 | path_traversal / count | `{"answer":8}` | `7` | `8` | 3, 5, 8, 11, 13, 14, 17 | counting error |
| Q17 | path_traversal / ip | `{"answer":"3,5,7,13,17,19,21,23,25"}` | `203.0.113.228` | `None` | 3, 5, 8, 11, 13, 14, 17 | output formatting failure |
| Q19 | path_traversal / last | `{"answer":"2026-01-01T11:00:30+00:00"}` | `2026-01-01T11:02:24+00:00` | `2026-01-01T11:00:30+00:00` | 17 | temporal reasoning error |

## Individual findings

- **Q01** — Canonical numeric string can be recovered with parser v2; value is scored independently. Confidence: high for observable mismatch; internal cause unknown.
- **Q02** — Returned IP appears in unrelated background records. Confidence: high for observable mismatch; internal cause unknown.
- **Q04** — Returned timestamp differs from the required extreme. Confidence: high for observable mismatch; internal cause unknown.
- **Q06** — Returned count differs from recomputed number of matching records. Confidence: high for observable mismatch; internal cause unknown.
- **Q07** — Reply does not contain a valid typed answer. Confidence: high for observable mismatch; internal cause unknown.
- **Q09** — Returned timestamp differs from the required extreme. Confidence: high for observable mismatch; internal cause unknown.
- **Q11** — Returned count differs from recomputed number of matching records. Confidence: high for observable mismatch; internal cause unknown.
- **Q12** — Returned IP appears in unrelated background records. Confidence: high for observable mismatch; internal cause unknown.
- **Q14** — Returned timestamp differs from the required extreme. Confidence: high for observable mismatch; internal cause unknown.
- **Q16** — Returned count differs from recomputed number of matching records. Confidence: high for observable mismatch; internal cause unknown.
- **Q17** — Reply does not contain a valid typed answer. Confidence: high for observable mismatch; internal cause unknown.
- **Q19** — Returned timestamp differs from the required extreme. Confidence: high for observable mismatch; internal cause unknown.

## Parser comparison

| Method | Correct | Incorrect | Unparseable | Accuracy |
|---|---:|---:|---:|---:|
| Original strict v1 | 8 | 9 | 3 | 40% |
| Retrospective v2 | 8 | 10 | 2 | 40% |

Q01 is recoverable as integer 8 under the v2 canonical decimal-string rule, but the verified count is 7. Q07 returns a string containing 2 for an IP question; it remains invalid under v2. Q17 returns a comma-separated list of line numbers in the answer field for an IP question; it remains invalid. There is no evidence that any original unparseable answer is correct. The original run file is unchanged. The comparison does not rerun inference.
