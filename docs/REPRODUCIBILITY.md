# Reproducing Day 1 experiments

Install Python 3.13, Ollama and optionally uv. Runtime uses the standard library. The development dependency lock includes pytest, Ruff, mypy, coverage and Matplotlib.

```sh
uv sync --locked --python 3.13
uv run ruff format --check tracebench tests scripts
uv run ruff check tracebench tests scripts
uv run mypy tracebench
uv run coverage run -m pytest
uv run coverage report -m
```

The included example mirrors the original measured dataset and result. Verify the [artifact checksums](../examples/SHA256SUMS) from the repository root using `shasum -a 256 -c examples/SHA256SUMS` on macOS or `sha256sum -c examples/SHA256SUMS` on Linux.

```sh
python3.13 -m tracebench verify examples/seed23
mkdir -p data
review_dir="$(mktemp -d data/reproduce.XXXXXX)"
python3.13 -m tracebench generate --seed 23 --out "$review_dir/baseline"
python3.13 -m tracebench validate "$review_dir/baseline"
python3.13 -m tracebench mutations examples/seed23
python3.13 -m tracebench counterfactual examples/seed23 --seed 2026 --out "$review_dir/variants"
python3.13 -m tracebench benchmark "$review_dir/variants" --estimate
```

For new measured runs, start Ollama separately with the installed model available, then run:

```sh
python3.13 -m tracebench benchmark "$review_dir/variants" --out "$review_dir/experiments"
python3.13 -m tracebench benchmark examples/seed23 --mode evidence --out "$review_dir/evidence"
```

Resume an interrupted or endpoint-failed experiment by passing its saved path and the identical dataset, model, endpoint and mode with `--resume PATH`. A finished complete run is immutable. Previous endpoint failure attempts are retained in retry history during resume; an interrupted model call without a checkpoint can be repeated. A lock prevents two active processes from scoring the same path. Model digest and saved metadata must agree.

Recompute reports directly from the included measured runs. These commands do not contact a model endpoint.

```sh
python3.13 -m tracebench compare examples/seed23 "$review_dir/variants" examples/baseline-run.json examples/experiments/counterfactual-run.json --out "$review_dir/comparison.json"
python3.13 -m tracebench analyse examples/seed23 examples/baseline-run.json --out "$review_dir/failure-analysis.json"
python3.13 -m tracebench evidence-summary examples/experiments/evidence-run.json --out "$review_dir/evidence-summary.json"
```

To compare newly executed experiments, substitute the generated run JSON paths printed by the CLI. Model, digest, prompt version and inference options must match for a paired comparison.

The example run SHA-256 is `f70229aab16fdd407a769b37c972859501d492cf074bacf4b279d9867dbbfd47`. The seed 23 legacy dataset ID is `5086bc1c855c4b0718bd878669c3b740b8d22b1ac07c4da059720c4477c55634`. Dataset IDs are deterministic; inference response bytes and latency are potentially nondeterministic. The original log files and result are preserved and the public example copies use the same bytes.

To regenerate the charts directly from the included actual experimental runs:

```sh
mkdir -p data
chart_dir="$(mktemp -d data/charts.XXXXXX)"
python3.13 -m tracebench counterfactual examples/seed23 --out "$chart_dir/variants"
MPLCONFIGDIR="$chart_dir/mpl" uv run python -m scripts.charts examples/seed23 examples/baseline-run.json --variants "$chart_dir/variants" --counterfactual examples/experiments/counterfactual-run.json --evidence examples/experiments/evidence-run.json --out "$chart_dir/output"
```

The counterfactual dataset fingerprint is `e5ad6a81f87e2124c43cded1df70d48a0784bda289a67b404b60a74888389254`. Rebuilding it locally matched this saved fingerprint.
