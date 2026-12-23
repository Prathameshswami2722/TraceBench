"""Transparent regrading, observed failure classification, and paired metrics."""

import json
import re
from collections import Counter
from typing import Any

from .benchmark import grade
from .domain import Dataset, Question, unique_object
from .verify import parse_line, public_query


def grade_v2(raw: str, question: Question) -> tuple[str, int | str | None]:
    """Accept canonical decimal strings for counts; reject duplicate keys."""
    try:
        obj = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(obj, dict) or set(obj) != {"answer"}:
            raise ValueError("Invalid answer object")
        value = obj["answer"]
        if question.answer_type == "count" and isinstance(value, str):
            if re.fullmatch(r"0|[1-9][0-9]*", value):
                obj["answer"] = int(value)
        return grade(json.dumps(obj), question)
    except (ValueError, TypeError):
        return "unparseable", None


def failure_analysis(dataset: Dataset, run: dict) -> dict:
    if run.get("mode", "exact") != "exact" or run.get("prompt_version", 1) != 1:
        raise ValueError("Failure analysis requires an exact-answer v1 run")
    if run["dataset_id"] != dataset.id:
        raise ValueError("Run refers to another dataset")
    questions = {q.id: q for q in dataset.questions}
    failures = []
    upgraded: Counter[str] = Counter()
    for row in run["replies"]:
        q = questions[row["question_id"]]
        verdict, parsed = (
            grade_v2(row["raw"], q) if row["raw"] is not None else ("endpoint_failure", None)
        )
        upgraded[verdict] += 1
        if row["verdict"] == "correct":
            continue
        if row["verdict"] == "unparseable":
            category = "output formatting failure"
            explanation = (
                "Canonical numeric string can be recovered with parser v2; value is scored independently."
                if verdict != "unparseable"
                else "Reply does not contain a valid typed answer."
            )
        elif row["verdict"] == "endpoint_failure":
            category, explanation = "endpoint failure", "No usable endpoint response."
        elif q.answer_type == "count":
            category, explanation = (
                "counting error",
                "Returned count differs from recomputed number of matching records.",
            )
        elif q.answer_type == "timestamp":
            category, explanation = (
                "temporal reasoning error",
                "Returned timestamp differs from the required extreme.",
            )
        elif q.answer_type == "ip":
            category = "incorrect source attribution"
            records = [parse_line(line) for line in dataset.logs[q.file]]
            explanation = (
                "Returned IP appears in unrelated background records."
                if any(r.ip == row["normalized"] for r in records)
                else "Returned IP is unsupported by the supplied records."
            )
        else:
            category, explanation = (
                "entity confusion",
                "Returned entity differs from the unique supported value.",
            )
        failures.append(
            {
                "question_id": q.id,
                "incident": q.attack_type,
                "question_type": public_query(q.text).operation,
                "raw_response": row["raw"],
                "expected": q.expected,
                "parsed": row["normalized"],
                "original_verdict": row["verdict"],
                "v2_verdict": verdict,
                "v2_parsed": parsed,
                "category": category,
                "explanation": explanation,
                "confidence": "high for observable mismatch; internal cause unknown",
                "evidence": [
                    {"line": i, "record": dataset.logs[q.file][i - 1]} for i in q.evidence
                ],
            }
        )
    return {
        "run_id": run["run_id"],
        "original_counts": run.get("counts"),
        "original_accuracy": run.get("accuracy"),
        "parser_v2_counts": dict(upgraded),
        "parser_v2_accuracy": upgraded["correct"] / len(run["replies"]) if run["replies"] else None,
        "failures": failures,
    }


def ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def paired_metrics(parent: Dataset, variants: Dataset, baseline: dict, transformed: dict) -> dict:
    if any(run.get("mode", "exact") != "exact" for run in (baseline, transformed)):
        raise ValueError("Paired comparison requires exact-answer runs")
    if baseline["dataset_id"] != parent.id or transformed["dataset_id"] != variants.id:
        raise ValueError("Experiment dataset mismatch")
    if variants.config["parent_dataset_id"] != parent.id:
        raise ValueError("Counterfactual parent mismatch")
    for key in ("model", "model_digest", "options", "prompt_version"):
        if baseline.get(key) != transformed.get(key):
            raise ValueError(f"Incomparable experiments: {key}")
    base = {row["question_id"]: row for row in baseline["replies"]}
    results = {row["question_id"]: row for row in transformed["replies"]}
    if len(base) != len(baseline["replies"]) or len(results) != len(transformed["replies"]):
        raise ValueError("Duplicate scored question IDs")
    if not set(base) <= {q.id for q in parent.questions} or not set(results) <= {
        q.id for q in variants.questions
    }:
        raise ValueError("Unknown scored question ID")
    cases = [v for v in variants.variants if v["status"] == "valid"]
    groups = {}
    for family in ("all", "noise", "relevant", "rename", "position"):
        planned = [v for v in cases if family == "all" or v["family"] == family]
        pairs = [
            (
                v,
                base[v["parent_id"]]["verdict"] == "correct",
                results[v["id"]]["verdict"] == "correct",
            )
            for v in planned
            if v["id"] in results and v["parent_id"] in base
        ]
        n = len(pairs)
        bc = sum(b for _, b, _ in pairs)
        tc = sum(t for _, _, t in pairs)
        both = sum(b and t for _, b, t in pairs)
        changed = [(b, t) for v, b, t in pairs if v["answer_changed"]]
        same = [(b, t) for v, b, t in pairs if not v["answer_changed"]]
        groups[family] = {
            "planned": len(planned),
            "pairs": n,
            "baseline_correct": bc,
            "transformed_correct": tc,
            "baseline_accuracy": ratio(bc, n),
            "transformed_accuracy": ratio(tc, n),
            "paired_correctness": ratio(both, n),
            "correct_invariance": ratio(sum(b and t for b, t in same), sum(b for b, _ in same)),
            "invariance_eligible": sum(b for b, _ in same),
            "sensitivity_to_relevant_changes": ratio(
                sum(b and t for b, t in changed), sum(b for b, _ in changed)
            ),
            "sensitivity_eligible": sum(b for b, _ in changed),
            "accuracy_degradation": (bc - tc) / n if n else None,
            "correct_to_incorrect": ratio(sum(b and not t for _, b, t in pairs), bc),
            "incorrect_to_correct": ratio(sum(not b and t for _, b, t in pairs), n - bc),
            "both_correct": both,
        }
    parent_pairs: dict[str, list[tuple[bool, bool]]] = {}
    window_pairs: dict[str, list[tuple[bool, bool]]] = {}
    parent_files = {q.id: q.file for q in parent.questions}
    for case in cases:
        if case["id"] in results and case["parent_id"] in base:
            key = case["parent_id"]
            pair = (base[key]["verdict"] == "correct", results[case["id"]]["verdict"] == "correct")
            parent_pairs.setdefault(key, []).append(pair)
            window_pairs.setdefault(parent_files[key], []).append(pair)
    parent_macro = {
        "parents": len(parent_pairs),
        "baseline_accuracy": sum(pairs[0][0] for pairs in parent_pairs.values()) / len(parent_pairs)
        if parent_pairs
        else None,
        "transformed_accuracy": sum(
            sum(t for _, t in pairs) / len(pairs) for pairs in parent_pairs.values()
        )
        / len(parent_pairs)
        if parent_pairs
        else None,
    }
    windows = {
        file: {
            "pairs": len(pairs),
            "baseline_correct": sum(b for b, _ in pairs),
            "transformed_correct": sum(t for _, t in pairs),
        }
        for file, pairs in window_pairs.items()
    }
    return {
        "baseline_run": baseline["run_id"],
        "transformed_run": transformed["run_id"],
        "baseline_unique_accuracy": baseline.get("accuracy"),
        "groups": groups,
        "parent_macro": parent_macro,
        "windows": windows,
        "status": transformed["status"],
        "related_observations": "Repeated parents and four log windows; descriptive paired rates only.",
    }


def evidence_summary(run: dict) -> dict[str, Any]:
    if run.get("mode") != "evidence":
        raise ValueError("Evidence summary requires an evidence-mode run")
    rows = run["replies"]
    n = len(rows)
    return {
        "attempted": n,
        "planned": run["planned"],
        "status": run["status"],
        "answer_accuracy": ratio(sum(r["verdict"] == "correct" for r in rows), n),
        "joint_accuracy": ratio(sum(r.get("joint_correct", False) for r in rows), n),
        "mean_precision": sum(r.get("evidence_precision", 0) for r in rows) / n if n else None,
        "mean_recall": sum(r.get("evidence_recall", 0) for r in rows) / n if n else None,
        "mean_f1": sum(r.get("evidence_f1", 0) for r in rows) / n if n else None,
        "correct_with_insufficient_evidence": sum(
            r.get("insufficient_evidence", False) for r in rows
        ),
        "invalid_references": sum(r.get("invalid_evidence_references", 0) for r in rows),
        "malformed_evidence_cases": sum(not r.get("evidence_format_valid", False) for r in rows),
        "duplicate_references": sum(r.get("duplicate_evidence_references", 0) for r in rows),
        "correct_with_nonexact_evidence": sum(
            r["verdict"] == "correct" and not r.get("evidence_exact", False) for r in rows
        ),
    }
