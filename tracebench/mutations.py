"""Controlled verifier mutation checks with irrelevant-event negative controls."""

from dataclasses import replace
from datetime import timedelta

from .counterfactual import with_time
from .domain import Dataset, Question
from .verify import parse_line, recompute


def mutation_report(dataset: Dataset) -> list[dict]:
    count = next(
        q for q in dataset.questions if q.attack_type == "brute_force" and q.answer_type == "count"
    )
    ip = next(q for q in dataset.questions if q.file == count.file and q.answer_type == "ip")
    first = next(
        q
        for q in dataset.questions
        if q.file == count.file and q.text.startswith("What is the first")
    )
    user = next(q for q in dataset.questions if q.file == count.file and q.answer_type == "text")
    lines = dataset.logs[count.file]
    checks: list[tuple[str, Question, list[str], bool]] = []
    checks.append(
        ("expected answer changed", replace(count, expected=int(count.expected) + 1), lines, True)
    )
    checks.append(
        ("evidence reference replaced", replace(count, evidence=[len(lines) + 1]), lines, True)
    )
    removed = list(lines)
    removed.pop(count.evidence[0] - 1)
    checks.append(("supporting record removed", count, removed, True))
    changed_timestamp = list(lines)
    index = first.evidence[0] - 1
    changed_timestamp[index] = with_time(
        lines[index], parse_line(lines[index]).time - timedelta(seconds=1)
    )
    checks.append(("supporting timestamp changed", first, changed_timestamp, True))
    duplicate_entity = list(lines) + [
        lines[i - 1].replace(str(ip.expected), "192.0.2.249") for i in ip.evidence
    ]
    checks.append(("second qualifying source introduced", ip, duplicate_entity, True))
    changed_user = list(lines)
    index = user.evidence[0] - 1
    changed_user[index] = changed_user[index].replace(
        f"for {user.expected} from", "for changed_user from"
    )
    checks.append(("relevant username changed", user, changed_user, True))
    benign = next(line for line in lines if parse_line(line).action == "Accepted")
    new_line = with_time(
        benign, max(parse_line(line).time for line in lines) + timedelta(seconds=1)
    )
    checks.append(("irrelevant event appended", count, lines + [new_line], False))
    checks.append(
        ("private predicate replaced", replace(count, predicate={"kind": "invalid"}), lines, False)
    )
    rows = []
    for name, question, records, should_detect in checks:
        try:
            actual, evidence = recompute(question, records)
            detected = actual != question.expected or evidence != question.evidence
            detail = f"Recomputed answer={actual}, evidence={evidence}"
        except ValueError as exc:
            detected, detail = True, str(exc)
        rows.append(
            {
                "mutation": name,
                "question_id": question.id,
                "expected_detection": should_detect,
                "detected": detected,
                "passed": detected == should_detect,
                "detail": detail,
            }
        )
    return rows
