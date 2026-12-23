"""Evidence scoring independent of exact-answer scoring."""

import json

from .benchmark import grade
from .domain import Question, unique_object


def score_evidence(predicted: list[int], expected: list[int], line_count: int) -> dict:
    valid = {n for n in predicted if 1 <= n <= line_count}
    gold = set(expected)
    invalid = sum(n < 1 or n > line_count for n in predicted)
    duplicates = len(predicted) - len(set(predicted))
    overlap = len(valid & gold)
    precision = overlap / len(predicted) if predicted else float(not gold)
    recall = overlap / len(gold) if gold else float(not predicted)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "evidence_precision": precision,
        "evidence_recall": recall,
        "evidence_f1": f1,
        "invalid_evidence_references": invalid,
        "duplicate_evidence_references": duplicates,
        "evidence_exact": valid == gold and not invalid and not duplicates,
    }


def evaluate(raw: str, question: Question, line_count: int) -> dict:
    empty = {
        "evidence_lines": None,
        "evidence_precision": 0.0,
        "evidence_recall": 0.0,
        "evidence_f1": 0.0,
        "invalid_evidence_references": 0,
        "duplicate_evidence_references": 0,
        "evidence_exact": False,
        "joint_correct": False,
        "insufficient_evidence": False,
        "evidence_format_valid": False,
    }
    try:
        obj = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(obj, dict) or set(obj) != {"answer", "evidence_lines"}:
            raise ValueError("Expected answer and evidence_lines")
        verdict, normalized = grade(json.dumps({"answer": obj["answer"]}), question)
    except (ValueError, TypeError):
        return empty | {"verdict": "unparseable", "normalized": None}
    references = obj["evidence_lines"]
    if not isinstance(references, list) or any(type(n) is not int for n in references):
        return empty | {
            "verdict": verdict,
            "normalized": normalized,
            "insufficient_evidence": verdict == "correct",
        }
    metrics = score_evidence(references, question.evidence, line_count)
    return metrics | {
        "verdict": verdict,
        "normalized": normalized,
        "evidence_lines": references,
        "evidence_format_valid": True,
        "joint_correct": verdict == "correct" and metrics["evidence_exact"],
        "insufficient_evidence": verdict == "correct" and metrics["evidence_recall"] < 1,
    }
