"""Controlled counterfactuals of frozen short-context questions."""

import re
from dataclasses import replace
from datetime import datetime, timedelta
from random import Random

from .domain import Dataset, Question
from .verify import parse_line, public_query, recompute, relevant, verify

FAMILIES = ("noise", "relevant", "rename", "position")


def with_time(line: str, moment: datetime) -> str:
    if parse_line(line).format == "auth":
        return moment.isoformat(timespec="seconds") + line[line.index(" ") :]
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[moment.month - 1]
    stamp = f"{moment.day:02}/{month}/{moment.year}:{moment:%H:%M:%S %z}"
    return re.sub(r"\[[^\]]+\]", f"[{stamp}]", line, count=1)


def substitute(line: str, old: str, new: str) -> str:
    return re.sub(r"(?<![\w.])" + re.escape(old) + r"(?![\w.])", new, line)


def transform(
    question: Question, lines: list[str], family: str, rng: Random
) -> tuple[Question, list[str], int | str]:
    query = public_query(question.text)
    original, evidence = recompute(question, lines)
    records = [parse_line(line) for line in lines]
    modified = list(lines)
    expected = original
    text = question.text
    if family == "noise":
        benign = next(
            (
                line
                for line, record in zip(lines, records, strict=True)
                if not relevant(record, query) and record.action != "Failed"
            ),
            None,
        )
        if benign is None:
            raise ValueError("No unrelated benign record available for noise")
        record = parse_line(benign)
        noise = substitute(benign, record.ip, f"192.0.2.{rng.randint(10, 240)}")
        modified.append(with_time(noise, min(r.time for r in records) - timedelta(seconds=1)))
    elif family == "relevant":
        if query.operation in {"count", "first", "last"}:
            # Remove one counted event or the unique temporal extreme.
            index = evidence[0] - 1
            modified.pop(index)
            if query.operation == "count":
                expected = int(original) - 1
            else:
                remaining = [
                    r.time for i, r in enumerate(records) if i != index and relevant(r, query)
                ]
                expected = (
                    min(remaining) if query.operation == "first" else max(remaining)
                ).isoformat()
        else:
            replacement = {"ip": "192.0.2.250", "user": "casey", "method": "HEAD"}[query.operation]
            if replacement == original:
                raise ValueError("Replacement equals original")
            for number in evidence:
                old = str(original)
                if query.operation == "method":
                    modified[number - 1] = modified[number - 1].replace(
                        f'"{old} ', f'"{replacement} ', 1
                    )
                else:
                    modified[number - 1] = substitute(modified[number - 1], old, replacement)
            expected = replacement
    elif family == "rename":
        # All addresses and usernames are renamed consistently, including public question.
        addresses = sorted({r.ip for r in records})
        rng.shuffle(addresses)
        mapping = {ip: f"192.0.2.{i + 1}" for i, ip in enumerate(addresses)}
        users = sorted({r.user for r in records if r.user})
        mapping.update({user: f"analyst{i + 1}" for i, user in enumerate(users)})
        for old, new in mapping.items():
            modified = [substitute(line, old, new) for line in modified]
            text = substitute(text, old, new)
        if query.operation in {"ip", "user"}:
            expected = mapping[str(original)]
    elif family == "position":
        # Preserve every relevant timestamp. Relocate only unrelated background
        # events earlier/later, then chronologically sort the complete context.
        matched = set(evidence)
        if query.operation in {"first", "last"}:
            matched = {i for i, r in enumerate(records, 1) if relevant(r, query)}
        for i, line in enumerate(lines, 1):
            if i not in matched:
                boundary = (
                    max(r.time for r in records)
                    if rng.randrange(2)
                    else min(r.time for r in records)
                )
                offset = i if boundary == max(r.time for r in records) else -i
                modified[i - 1] = with_time(line, boundary + timedelta(seconds=offset))
    else:
        raise ValueError(f"Unknown family: {family}")
    modified.sort(key=lambda line: parse_line(line).time)
    if modified == lines and text == question.text:
        raise ValueError("Transformation did not change context")
    transformed = replace(question, text=text)
    actual, refs = recompute(transformed, modified)
    if actual != expected or (family == "relevant" and actual == original):
        raise ValueError("Transformation violates intended answer relationship")
    if family == "position" and refs == evidence:
        raise ValueError("Evidence positions did not change")
    return replace(transformed, expected=actual, evidence=refs), modified, expected


def build(parent: Dataset, seed: int = 2026) -> Dataset:
    verify(parent)
    logs: dict[str, list[str]] = {}
    questions: list[Question] = []
    variants: list[dict] = []
    for question in parent.questions:
        for index, family in enumerate(FAMILIES):
            variant_seed = seed * 10000 + len(variants) * 10 + index
            variant_id = f"{question.id}-{family}"
            try:
                variant, lines, expected = transform(
                    question, parent.logs[question.file], family, Random(variant_seed)
                )
            except ValueError as exc:
                variants.append(
                    {
                        "id": variant_id,
                        "parent_id": question.id,
                        "family": family,
                        "seed": variant_seed,
                        "status": "rejected",
                        "reason": str(exc),
                    }
                )
                continue
            file = f"{variant_id}.log"
            logs[file] = lines
            questions.append(replace(variant, id=variant_id, file=file, predicate={}))
            variants.append(
                {
                    "id": variant_id,
                    "parent_id": question.id,
                    "family": family,
                    "seed": variant_seed,
                    "status": "valid",
                    "original_expected": question.expected,
                    "transformed_expected": expected,
                    "answer_changed": expected != question.expected,
                    "original_evidence": question.evidence,
                    "evidence": variant.evidence,
                }
            )
    dataset = Dataset(
        seed, logs, [], questions, "counterfactual-1", {"parent_dataset_id": parent.id}, variants
    )
    verify(dataset)
    return dataset
