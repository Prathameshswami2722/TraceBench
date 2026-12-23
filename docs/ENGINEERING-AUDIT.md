# Day 1 engineering audit

Reviewed the original domain, generator, verifier, benchmark, CLI, tests and local documentation before changes. The baseline is a functional vertical slice with no runtime dependencies and a measured 20-item run. The original run SHA-256 is `f70229aab16fdd407a769b37c972859501d492cf074bacf4b279d9867dbbfd47`.

| Finding | Consequence | Action |
|---|---|---|
| Frozen dataclasses contain mutable nested collections | Instances can change, so fingerprints are calculated on demand | Retain compatibility, verify on persistence and treat exports as immutable |
| Generator version fixed at module level | Changes would invalidate historic files | Preserve version 1, introduce explicit version/config for new sets |
| Verifier trusts private predicate, and any unknown incident falls through to traversal | Public question and answer key can disagree | Derive observable conditions from exact supported public templates and reject unknown wording |
| Timestamp parsing accepts naive auth timestamps through local timezone | Cross-machine ambiguity | Reject naive times; normalize offsets |
| No quality gate, duplicate question checks or structural checks | Bad datasets can pass answer checks | Add quality report with fatal errors and warnings |
| Background IPs never recur, traffic uniform, no persistent sessions | Weak behavioral realism | Add deterministic profiles and recurring fictional identities while preserving original generator |
| JSON accepts duplicate keys | Ambiguous response can pass | Reject duplicate keys in new parser; preserve original measured verdicts |
| No resume identity checks or duplicate prevention | Interrupted runs must restart | Versioned checkpoint runner, verify immutable configuration plus model digest |
| No context guard or completion metadata | Potential silent context truncation | Conservative context budget for research sets, record completion status and token usage |
| Existing tests exercise 100 seeds but no public predicate tamper checks | Generator/verifier agreement could hide a flaw | Test mutations independently and include negative controls |
| No explicit development tooling or CI | Inconsistent local checks | Pin development tools, run offline CI |
| Public scope and numbered raw records projected explicitly in prompt | Strong existing leakage control | Preserve prompt v1 exactly and independently test variants |
| JSON checkpoints use fixed temporary filename | Concurrent writes could collide | Use exclusive run lock plus atomic writes |
| No structured empirical failure analysis | Review cannot inspect model behavior systematically | Review all 12 original failures, retain original score and compare versioned parsing |
| Few tiny correlated questions | Weak external validity | Paired counterfactual analysis with per-transformation denominators and explicit limitations |

## Review decisions

- Retain the original legacy generator and grading interface for replay. Both the CLI and compatibility benchmark.run entry point route to the versioned quality-gated experiment runner; the duplicated legacy execution loop was removed.
- Put dependency and developer tooling versions in pyproject.toml and uv.lock. The runtime remains dependency-free; charts are a development dependency.
- Use canonical LF bytes for exported logs and reject missing/extra files, noncanonical log bytes, duplicate JSON keys and malformed manifest structure on load.
- Public query interpretation is deliberately restricted to supported exact templates. This makes the verifier fail closed on unfamiliar wording. It recomputes without a private predicate; quality checking additionally compares labels and exact stored values.
- Keep evidence and answer accuracy separate. Evidence arrays with invalid types are scored as malformed evidence, while a valid answer in the structured object can still be scored.
- Preserve the original strict grader for comparable exact-answer experiments. Parser v2 is explicitly retrospective and recovers canonical decimal strings without fuzzy extraction.
- Quality checks reparse each short scope per question; the five questions per scope and current bounds keep this simple and inspectable. Checkpoint rewrite cost grows with the run JSON size. If larger datasets become a bottleneck, use parsed-record caching and transactional storage during later milestones.
- POSIX file locking supports the intended local macOS/Linux environment. Cross-platform locking remains a later packaging consideration.

The workflow runs the same checks as the local review. The initial [GitHub Actions publication run](https://github.com/Prathameshswami2722/TraceBench/actions/runs/51338665713) passed on Linux; clean-machine release installation and packaging remain future checks.

## Publication-readiness fixes

- Report commands reject incompatible experiment modes. This avoids interpreting exact-answer replies as grounding results or retrospectively regrading an evidence-format response with an incompatible schema.
- A resumed run recomputes aggregate counts before writing its updated checkpoint. Counterfactual noise generation records a rejection when no benign unrelated event is available.
- Git attributes enforce LF for deterministic data and mark PNG charts binary. Published examples retain the original recorded bytes.
- Private instructions, local working records, model-run duplicates, virtual environments and caches are excluded from publication.

The publication preview was staged into an isolated Git index and checked out without private instructions or local data. A fresh virtual environment was installed from the pinned, cached dependencies, then the documented quality checks ran successfully: 35 offline tests passed, Ruff format/lint passed, mypy reported no issues, and combined coverage was 88.49%. Offline report recomputation exactly matched the saved JSON reports. All five PNGs reproduced pixel-for-pixel in the pinned environment. This verifies the selected source files on the local macOS environment. The subsequent publication CI workflow passed on Linux; a clean-machine inference installation remains a future check.
