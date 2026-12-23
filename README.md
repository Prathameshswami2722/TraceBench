# TraceBench

**Reproducible evaluation of language-model reasoning over synthetic SOC logs.**

TraceBench generates synthetic server and authentication logs with planted security incidents, independently verifies exact-answer questions against raw records, and benchmarks locally hosted language models against those questions. It measures answer accuracy, counterfactual robustness and evidence grounding.

**Version 0.2.0 · Day 1 research milestone · Python 3.13 · macOS/Linux**

## Problem

Security operations teams need evidence that a model can identify suspicious activity, count events and attribute incidents accurately before relying on its findings. Real client logs are sensitive, and a correct-looking answer may be supported by incomplete evidence. TraceBench uses reproducible synthetic records and a separate raw-log verifier to make errors inspectable.

## Two-minute reviewer walkthrough

1. Read the [architecture](#architecture) and [measured results](#measured-results).
2. Verify the included 20-question dataset with the offline quick start below.
3. Inspect [a wrong answer and its supporting lines](#qualitative-failure-example).
4. Explore the [recorded experiments](examples/) and [methodology](docs/EVALUATION-METHODOLOGY.md).

The offline workflow requires Python 3.13 only. It uses the provided raw logs and genuine measured results, so an inference server or model download is unnecessary for inspecting the research.

## Implemented features

- Deterministic nginx access and Linux SSH authentication logs with brute-force and path-traversal incidents.
- Four behavioral generation profiles, exact-answer question templates, original line references and independent verification.
- Dataset fingerprints, integrity validation and controlled mutation checks.
- Local Ollama inference, strict grading, token and timing records, atomic checkpoints and resumed runs.
- Four counterfactual transformation families with paired metrics and recorded exclusions.
- Separate evidence-grounding evaluation and retrospective parser comparison.
- Reproducible charts, pinned development dependencies and offline quality checks.

## Architecture

```mermaid
flowchart TD
    S["Seed and profile"] --> G["Semantic generator"]
    G --> L["Raw synthetic logs and question manifest"]
    L --> V["Independent raw-log verifier"]
    V --> Q["Dataset quality gate"]
    Q --> P["Public question and numbered log lines"]
    P --> M["Local Ollama inference"]
    M --> R["Typed grader and run checkpoint"]
    R --> A["Accuracy, failure and evidence analysis"]
    Q --> C["Controlled counterfactual generator"]
    C --> V
```

The independent verifier derives conditions from public question wording and recomputes answers from the raw file. The prompt contains the public question and numbered original records. Expected answers and supporting line references are excluded from inference messages.

See [module responsibilities and storage design](docs/ARCHITECTURE.md).

## Installation and quick start

Clone the repository and enter its root directory. Use Python 3.13 on macOS or Linux. The core CLI has no third-party runtime dependencies.

```sh
git clone https://github.com/Prathameshswami2722/TraceBench.git
cd TraceBench
python3.13 --version
```

### Offline review

Run from the repository root (also works from a downloaded source directory):

```sh
python3.13 -m tracebench verify examples/seed23
python3.13 -m tracebench validate examples/seed23
python3.13 -m tracebench analyse examples/seed23 examples/baseline-run.json
python3.13 -m tracebench evidence-summary examples/experiments/evidence-run.json
```

Expected verification output is `Verified 20 questions from raw logs`. The failure analysis reports the original 40% accuracy and the separate retrospective comparison. The [SHA-256 manifest](examples/SHA256SUMS) records the checksums of all measured examples and the frozen dataset.

### Generate a fresh set and run a model

Install Ollama through its platform installer, then start its application or run `ollama serve` in a separate terminal. In the project terminal:

```sh
ollama pull llama3.2:3b
python3.13 -m tracebench doctor

mkdir -p data
run_dir="$(mktemp -d data/review.XXXXXX)"
python3.13 -m tracebench generate --seed 23 --profile minimal --out "$run_dir/dataset"
python3.13 -m tracebench validate "$run_dir/dataset"
python3.13 -m tracebench benchmark "$run_dir/dataset" --estimate
python3.13 -m tracebench benchmark "$run_dir/dataset" --model llama3.2:3b --out "$run_dir/runs"
```

Generation requires a new output directory. Select `--profile legacy` to reproduce the original seed 23 dataset exactly. The additional profiles are `minimal`, `standard`, `noisy` and `stress-test`. The CLI supports bounded background volume, incident density and noise controls. Large scopes can be generated and verified; inference rejects those exceeding the current context budget.

## Measured results

All experiments used the local `llama3.2:3b` model. The original dataset has 20 questions across four synthetic log windows; the transformed cases are paired with their original questions.

| Experiment | Cases | Correct | Incorrect | Unparseable | Endpoint failures | Accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Exact-answer baseline | 20 | 8 | 9 | 3 | 0 | 40.0% |
| Counterfactual variants | 78 | 33 | 36 | 9 | 0 | 42.3% |
| Evidence-grounded evaluation | 20 | 9 | 5 | 6 | 0 | 45.0% |

The baseline used 27,698 prompt tokens and 289 completion tokens in approximately 190.5 seconds. The variant experiment used 108,419 prompt tokens and 1,085 completion tokens over 685.4 seconds of summed per-case latency.

### Counterfactual reasoning

![Paired baseline and transformed accuracy across four counterfactual families](docs/charts/counterfactual.png)

The 78 valid variants cover irrelevant noise, relevant evidence modification, entity renaming and evidence position variation. Two ineffective position transformations were rejected. The paired baseline rate was 41.0%, compared with 42.3% on the variants. Noise reduced accuracy to 35% and renaming increased it to 50%. The observations are related, so these are descriptive paired findings.

### Evidence grounding

![Answer accuracy, evidence precision, recall, F1 and joint correctness](docs/charts/evidence.png)

Only **1 of 20 cases** had both the correct answer and exact canonical evidence, despite nine correct answers. Mean evidence precision was 20.25%, recall 48.57% and F1 24.20%. This illustrates the difference between returning an answer and substantiating it with the complete required evidence.

See the [experimental report](docs/DAY1-EXPERIMENTS.md) for denominators, model configuration, latency, conditional metrics, evidence policy and limitations.

### Qualitative failure example

Baseline Q01 asks how many failed SSH password records came from `203.0.113.238`.

| Field | Observation |
|---|---|
| Independently verified answer | 7 |
| Raw model response | `{"answer":"8"}` |
| Required response type | JSON integer |
| Strict verdict | Unparseable |
| Retrospective parser v2 | Incorrect |

[Raw evidence in window-1.log](examples/seed23/window-1.log) appears on lines 6, 8, 9, 11, 13, 15 and 18. The retrospective parser can recover the numeric string, but 8 is still incorrect. The original score remains 40%.

The [failure analysis](docs/FAILURE-ANALYSIS.md) reviews all 12 noncorrect baseline replies.

## Reproduce the recorded research without inference

```sh
mkdir -p data
review_dir="$(mktemp -d data/replay.XXXXXX)"
python3.13 -m tracebench generate --seed 23 --out "$review_dir/baseline"
python3.13 -m tracebench mutations "$review_dir/baseline"
python3.13 -m tracebench counterfactual "$review_dir/baseline" --out "$review_dir/variants"
python3.13 -m tracebench compare "$review_dir/baseline" "$review_dir/variants" examples/baseline-run.json examples/experiments/counterfactual-run.json
```

The recorded experiment files include prompts, raw replies, verdicts, model digest, timings and usage.

- [Baseline result](examples/baseline-run.json)
- [Counterfactual result](examples/experiments/counterfactual-run.json)
- [Evidence result](examples/experiments/evidence-run.json)

[Reproducibility instructions](docs/REPRODUCIBILITY.md) cover fresh inference, resume behavior, hashes and chart regeneration.

## Testing and engineering quality

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) for the pinned development environment.

```sh
uv sync --locked --python 3.13
uv run ruff format --check tracebench tests scripts
uv run ruff check tracebench tests scripts
uv run mypy tracebench
uv run coverage run -m pytest
uv run coverage report -m
```

Latest local checks: **35 tests passed**, 88.49% combined line-and-branch coverage, clean Ruff formatting and lint, and zero mypy issues across 13 core source files. The test suite is independent of Ollama. The [GitHub Actions workflow](.github/workflows/quality.yml) runs the same checks on Linux. The [initial publication CI run](https://github.com/Prathameshswami2722/TraceBench/actions/runs/51338665713) passed all 35 tests and quality checks.

## Current limitations and roadmap

The current benchmark covers two log formats, two incident categories, one measured model and a small correlated question bank. Canonical evidence scoring requires complete matching evidence. The runner uses a conservative short-context budget and POSIX locks. Seeded data regeneration is deterministic; model outputs can vary.

| Upcoming milestone | Planned scope |
|---|---|
| Day 2 | Windows events, four remaining incident categories, additional templates, chunking, retries and configurable chat adapters |
| Day 3 | Model comparison dashboard and timed analyst practice |
| Day 4 | Authentication, persistent web storage, health checks, Compose and model packaging |
| Day 5 | Clean installation validation, final report, release archive and demo |

For an unreachable endpoint, start Ollama and check `ollama list`. For a fingerprint error, regenerate into a new directory. Use `--resume PATH.json` with matching dataset, model, mode and endpoint settings to resume an interrupted experiment. Complete runs are immutable through the runner.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Synthetic dataset design](docs/DATASET-DESIGN.md)
- [Evaluation methodology](docs/EVALUATION-METHODOLOGY.md)
- [Experimental report](docs/DAY1-EXPERIMENTS.md)
- [Failure analysis](docs/FAILURE-ANALYSIS.md)
- [Reproducibility](docs/REPRODUCIBILITY.md)
- [Engineering audit](docs/ENGINEERING-AUDIT.md)
- [Changelog](CHANGELOG.md)
