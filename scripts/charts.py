"""Reproduce research charts from actual saved run artifacts."""

import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from tracebench.analysis import evidence_summary, failure_analysis, paired_metrics
from tracebench.domain import Dataset


def load(path):
    return json.loads(path.read_text())


def bar(output, title, labels, values, ylabel, percentage=False):
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    colors = ["#146C94", "#19A7A0", "#526D82", "#D97706", "#7983A3"]
    bars = ax.bar(labels, values, color=[colors[i % len(colors)] for i in range(len(values))])
    ax.set_title(title, loc="left", fontsize=14, weight="bold")
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)
    ax.bar_label(bars, labels=[f"{v:.1f}%" if percentage else str(v) for v in values], padding=4)
    ax.set_ylim(0, 108 if percentage else max(values, default=0) * 1.2 + 1)
    fig.savefig(output, dpi=140)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--variants", type=Path)
    parser.add_argument("--counterfactual", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    dataset, baseline = Dataset.load(args.dataset), load(args.baseline)
    question = {q.id: q for q in dataset.questions}
    groups = {}
    for row in baseline["replies"]:
        groups.setdefault(question[row["question_id"]].attack_type, []).append(row)
    bar(
        args.out / "accuracy-by-incident.png",
        "Baseline accuracy by incident | n=20",
        [name.replace("_", " ").title() for name in groups],
        [
            100 * sum(r["verdict"] == "correct" for r in rows) / len(rows)
            for rows in groups.values()
        ],
        "Accuracy (%)",
        True,
    )
    categories = Counter(r["category"] for r in failure_analysis(dataset, baseline)["failures"])
    bar(
        args.out / "failure-distribution.png",
        "Observed baseline failures | n=12",
        [name.title().replace(" ", "\n", 1) for name in categories],
        list(categories.values()),
        "Replies",
    )
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    ax.hist(
        [r["duration_seconds"] for r in baseline["replies"]],
        bins=8,
        color="#146C94",
        edgecolor="white",
    )
    ax.set(title="Baseline per-question latency | n=20", xlabel="Seconds", ylabel="Questions")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(args.out / "latency.png", dpi=140)
    plt.close(fig)
    if args.variants and args.counterfactual:
        result = paired_metrics(
            dataset, Dataset.load(args.variants), baseline, load(args.counterfactual)
        )
        groups = [(k, g) for k, g in result["groups"].items() if k != "all" and g["pairs"]]
        fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
        x = list(range(len(groups)))
        a = ax.bar(
            [i - 0.19 for i in x],
            [g["baseline_accuracy"] * 100 for _, g in groups],
            0.38,
            label="Paired baseline",
            color="#526D82",
        )
        b = ax.bar(
            [i + 0.19 for i in x],
            [g["transformed_accuracy"] * 100 for _, g in groups],
            0.38,
            label="Variant",
            color="#19A7A0",
        )
        ax.bar_label(a, fmt="%.1f%%", padding=3)
        ax.bar_label(b, fmt="%.1f%%", padding=3)
        ax.set_xticks(x, [f"{name.title()}\nn={g['pairs']}" for name, g in groups])
        ax.set_ylim(0, 110)
        ax.set_ylabel("Accuracy (%)")
        ax.set_title(f"Counterfactual accuracy | {result['status']}", loc="left", weight="bold")
        ax.legend(frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
        fig.savefig(args.out / "counterfactual.png", dpi=140)
        plt.close(fig)
    if args.evidence:
        result = evidence_summary(load(args.evidence))
        if result["attempted"]:
            bar(
                args.out / "evidence.png",
                f"Evidence evaluation | n={result['attempted']} | {result['status']}",
                ["Answer", "Precision", "Recall", "F1", "Joint"],
                [
                    100 * result[key]
                    for key in (
                        "answer_accuracy",
                        "mean_precision",
                        "mean_recall",
                        "mean_f1",
                        "joint_accuracy",
                    )
                ],
                "Percent (%)",
                True,
            )


if __name__ == "__main__":
    main()
