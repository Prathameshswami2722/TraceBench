# Architecture

The core is a dependency-free Python package. The research tooling uses local JSON artifacts, preserving the original result as a separate immutable run.

```mermaid
flowchart TD
    A[Seed and versioned profile] --> B[Semantic synthetic events]
    B --> C[Raw logs and private manifest]
    C --> D[Public question parser and raw-log verifier]
    D --> E[Dataset quality gate]
    E --> F[Public prompt projection]
    F --> G[Local Ollama]
    G --> H[Typed grading and checkpoint]
    H --> I[Paired metrics and evidence analysis]
    E --> J[Controlled counterfactual builder]
    J --> D
```

| Module | Responsibility |
|---|---|
| domain | Dataset serialization and version-aware fingerprints |
| generator | Original v1 generation, preserved for replay |
| profiles | v2 behavior profiles and semantic answer generation |
| verify | Public question interpretation and independent raw record parsing |
| quality | Dataset validity and descriptive warnings |
| counterfactual | Controlled paired transformations |
| benchmark | Original prompting, strict grading, Ollama transport and compatible runner entry point |
| experiments | Versioned experiment runner, resume and checkpoints |
| evidence | Evidence scoring and structured output |
| analysis | Paired metrics, observed failure classification and parser comparison |
| mutations | Controlled verifier fault and negative-control checks |
| __main__ | Validated CLI entry points |

Filesystem artifacts are appropriate for a single-machine benchmark and reproducible research. SQLite is planned for multi-user practice and dashboard persistence. The CLI uses POSIX advisory file locking on macOS/Linux. Dataset exports use a deterministic canonical JSON fingerprint and canonical UTF-8 LF records. Run checkpoints use atomic file replacement. Completed experiments are immutable through the runner.

The final application will add Windows-style events, additional incidents, long-log chunking and endpoint adapters, browser workflows, authentication, database persistence and Compose packaging.
