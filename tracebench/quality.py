"""Dataset checks and descriptive quality diagnostics."""

from collections import Counter
from hashlib import sha256
from ipaddress import ip_address, ip_network
from posixpath import normpath
from typing import Any
from urllib.parse import unquote

from .domain import Dataset
from .profiles import Profile
from .verify import parse_line, public_query, recompute

RESERVED = tuple(ip_network(net) for net in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"))
ANSWER_TYPES = {
    "count": "count",
    "ip": "ip",
    "first": "timestamp",
    "last": "timestamp",
    "user": "text",
    "method": "text",
}


def report(dataset: Dataset) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = []
    checks: dict[str, bool] = {}
    if dataset.version == "2.0.0":
        try:
            settings = Profile(**dataset.config)
            if any(q.difficulty != settings.difficulty for q in dataset.questions):
                failures.append("Question difficulty differs from profile")
            if any(
                len(lines) != settings.background + settings.incident_events
                for lines in dataset.logs.values()
            ):
                failures.append("Log volume differs from profile")
        except (ValueError, TypeError) as exc:
            failures.append(f"Invalid profile: {exc}")
    checks["integer_seed"] = type(dataset.seed) is int
    checks["nonempty"] = bool(dataset.questions and dataset.logs)
    checks["unique_ids"] = len({q.id for q in dataset.questions}) == len(dataset.questions)
    checks["unique_scoped_questions"] = len({(q.file, q.text) for q in dataset.questions}) == len(
        dataset.questions
    )
    checks["valid_difficulty"] = all(
        q.difficulty in {"easy", "medium", "hard"} for q in dataset.questions
    )
    checks["complete_scopes"] = set(dataset.logs) == {q.file for q in dataset.questions}
    for check, passed in checks.items():
        if not passed:
            failures.append(check)
    for name, lines in dataset.logs.items():
        try:
            records = [parse_line(line) for line in lines]
            if not records or len({r.format for r in records}) != 1:
                failures.append(f"{name}: empty or mixed log format")
            if any(a.time > b.time for a, b in zip(records, records[1:])):
                failures.append(f"{name}: nonchronological timestamps")
            if any(not any(ip_address(r.ip) in net for net in RESERVED) for r in records):
                failures.append(f"{name}: address outside documentation ranges")
            if len(set(lines)) != len(lines):
                failures.append(f"{name}: duplicate records")
            if records and len({r.ip for r in records}) == len(records):
                warnings.append(f"{name}: no recurring source addresses")
        except (ValueError, KeyError) as exc:
            failures.append(f"{name}: {exc}")
    evidence_total = 0
    for q in dataset.questions:
        try:
            query = public_query(q.text)
            if query.kind != q.attack_type or ANSWER_TYPES[query.operation] != q.answer_type:
                failures.append(f"{q.id}: public question and metadata disagree")
            if q.answer_type == "ip" and str(q.expected) in q.text:
                failures.append(f"{q.id}: expected source appears in question")
            expected_format = "auth" if query.kind == "brute_force" else "access"
            if (
                dataset.logs[q.file]
                and parse_line(dataset.logs[q.file][0]).format != expected_format
            ):
                failures.append(f"{q.id}: scope format disagrees with public question")
            actual, evidence = recompute(q, dataset.logs[q.file])
            if (
                type(actual) is not type(q.expected)
                or actual != q.expected
                or evidence != q.evidence
            ):
                failures.append(f"{q.id}: incorrect answer or evidence")
            evidence_total += len(evidence)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f"{q.id}: {exc}")
    types = Counter(q.answer_type for q in dataset.questions)
    incidents = Counter(q.attack_type for q in dataset.questions)
    if len(types) < 4:
        warnings.append("Limited answer-type diversity")
    if types and max(types.values()) > len(dataset.questions) / 2:
        warnings.append("One answer type exceeds half of questions")
    if (
        dataset.questions
        and len({(q.answer_type, str(q.expected)) for q in dataset.questions})
        < len(dataset.questions) / 2
    ):
        warnings.append("Repeated expected-answer distribution")
    if dataset.version == "counterfactual-1":
        valid = [v for v in dataset.variants if v.get("status") == "valid"]
        if len(valid) != len(dataset.questions) or {v["id"] for v in valid} != {
            q.id for q in dataset.questions
        }:
            failures.append("Variant records do not match questions")
    for attack in dataset.attacks:
        try:
            source_questions = [
                q
                for q in dataset.questions
                if q.file == attack["file"]
                and q.answer_type == "ip"
                and q.attack_type == attack["kind"]
            ]
            if len(source_questions) != 1:
                failures.append(f"{attack['file']}: missing unique planted source question")
                continue
            actual, refs = recompute(source_questions[0], dataset.logs[attack["file"]])
            if actual != attack["source"] or refs != attack["evidence"]:
                failures.append(f"{attack['file']}: planted metadata differs from raw evidence")
            matched = [parse_line(dataset.logs[attack["file"]][i - 1]) for i in refs]
            targets = {
                record.user if attack["kind"] == "brute_force" else normpath(unquote(record.path))
                for record in matched
            }
            if targets != {attack["target"]}:
                failures.append(f"{attack['file']}: planted target differs from raw evidence")
        except (KeyError, ValueError, TypeError) as exc:
            failures.append(f"Invalid planted incident: {exc}")
    scoped_lines = sum(len(dataset.logs.get(q.file, [])) for q in dataset.questions)
    return {
        "dataset_id": dataset.id,
        "generator_version": dataset.version,
        "seed": dataset.seed,
        "configuration": dataset.config,
        "log_volume": sum(map(len, dataset.logs.values())),
        "questions": len(dataset.questions),
        "incident_distribution": dict(incidents),
        "planted_incidents": dict(Counter(a["kind"] for a in dataset.attacks)),
        "question_types": dict(types),
        "evidence_density": evidence_total / scoped_lines if scoped_lines else 0,
        "checks": checks,
        "failures": failures,
        "warnings": warnings,
        "valid": not failures,
        "file_sha256": {
            n: sha256(("\n".join(lines) + "\n").encode()).hexdigest()
            for n, lines in dataset.logs.items()
        },
    }


def require_valid(dataset: Dataset) -> dict[str, Any]:
    result = report(dataset)
    if result["failures"]:
        raise ValueError("Dataset quality failure: " + "; ".join(result["failures"]))
    return result
