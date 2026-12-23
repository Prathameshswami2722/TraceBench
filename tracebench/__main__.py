"""TraceBench CLI for synthetic generation, verification and measured research."""

import argparse
import json
import platform
from pathlib import Path
from typing import Any

from .analysis import evidence_summary, failure_analysis, paired_metrics
from .benchmark import request_json
from .counterfactual import build
from .domain import Dataset
from .experiments import estimate, execute
from .generator import generate
from .mutations import mutation_report
from .profiles import PROFILES, generate_profile, profile
from .quality import report, require_valid
from .verify import verify


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def emit(value: Any, path: Path | None = None) -> None:
    content = json.dumps(value, indent=2) + "\n"
    if path is None:
        print(content, end="")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Saved {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("generate", help="Generate and validate a seeded set")
    create.add_argument("--seed", type=int, required=True)
    create.add_argument("--out", type=Path, required=True)
    create.add_argument("--profile", choices=["legacy", *PROFILES], default="legacy")
    create.add_argument("--background", type=int)
    create.add_argument("--incident-events", type=int)
    create.add_argument("--noise", type=float)
    check = commands.add_parser("verify", help="Recompute every answer from raw records")
    check.add_argument("dataset", type=Path)
    for name in ("validate", "mutations"):
        sub = commands.add_parser(name)
        sub.add_argument("dataset", type=Path)
        sub.add_argument("--out", type=Path)
    bench = commands.add_parser("benchmark", help="Run or resume an Ollama experiment")
    bench.add_argument("dataset", type=Path)
    bench.add_argument("--model", default="llama3.2:3b")
    bench.add_argument("--endpoint", default="http://127.0.0.1:11434")
    bench.add_argument("--out", type=Path, default=Path("data/runs"))
    bench.add_argument("--mode", choices=["exact", "evidence"], default="exact")
    bench.add_argument("--resume", type=Path)
    bench.add_argument("--estimate", action="store_true")
    cf = commands.add_parser("counterfactual", help="Build validated paired variants")
    cf.add_argument("dataset", type=Path)
    cf.add_argument("--seed", type=int, default=2026)
    cf.add_argument("--out", type=Path, required=True)
    fail = commands.add_parser("analyse", help="Analyse measured failures and parser v2")
    fail.add_argument("dataset", type=Path)
    fail.add_argument("run", type=Path)
    fail.add_argument("--out", type=Path)
    compare = commands.add_parser("compare", help="Compare baseline and variant experiment")
    for name in ("parent", "variants", "baseline", "transformed"):
        compare.add_argument(name, type=Path)
    compare.add_argument("--out", type=Path)
    summary = commands.add_parser("evidence-summary")
    summary.add_argument("run", type=Path)
    summary.add_argument("--out", type=Path)
    doctor = commands.add_parser("doctor", help="Check environment and configured Ollama endpoint")
    doctor.add_argument("--endpoint", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    try:
        match args.command:
            case "generate":
                if args.profile == "legacy":
                    if any(
                        v is not None for v in (args.background, args.incident_events, args.noise)
                    ):
                        raise ValueError("Select a behavioral profile to customize settings")
                    dataset = generate(args.seed)
                else:
                    dataset = generate_profile(
                        args.seed,
                        profile(args.profile, args.background, args.incident_events, args.noise),
                    )
                require_valid(dataset)
                dataset.export(args.out)
                print(f"Dataset {dataset.id}: {len(dataset.questions)} verified questions")
            case "verify":
                print(f"Verified {verify(Dataset.load(args.dataset))} questions from raw logs")
            case "validate":
                validation = report(Dataset.load(args.dataset))
                emit(validation, args.out)
                return int(not validation["valid"])
            case "mutations":
                mutations = mutation_report(Dataset.load(args.dataset))
                emit(mutations, args.out)
                return int(not all(r["passed"] for r in mutations))
            case "counterfactual":
                dataset = build(Dataset.load(args.dataset), args.seed)
                require_valid(dataset)
                dataset.export(args.out)
                print(
                    f"{len(dataset.questions)} valid variants of {len(dataset.variants)} attempted"
                )
                emit(estimate(dataset))
            case "benchmark":
                dataset = Dataset.load(args.dataset)
                if args.estimate:
                    emit(estimate(dataset, args.mode))
                else:
                    result = execute(
                        dataset, args.model, args.endpoint, args.out, args.mode, args.resume
                    )
                    return int(result["status"] != "complete")
            case "analyse":
                emit(failure_analysis(Dataset.load(args.dataset), load_json(args.run)), args.out)
            case "compare":
                emit(
                    paired_metrics(
                        Dataset.load(args.parent),
                        Dataset.load(args.variants),
                        load_json(args.baseline),
                        load_json(args.transformed),
                    ),
                    args.out,
                )
            case "evidence-summary":
                emit(evidence_summary(load_json(args.run)), args.out)
            case "doctor":
                result = {
                    "python": platform.python_version(),
                    "architecture": platform.machine(),
                    "os": platform.system(),
                    "endpoint": args.endpoint,
                }
                try:
                    result["ollama"] = request_json(
                        args.endpoint.rstrip("/") + "/api/version", timeout=5
                    )
                    result["models"] = [
                        m["name"]
                        for m in request_json(args.endpoint.rstrip("/") + "/api/tags", timeout=5)[
                            "models"
                        ]
                    ]
                except (ValueError, OSError, KeyError) as exc:
                    result["error"] = str(exc)
                emit(result)
                return int("error" in result)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
