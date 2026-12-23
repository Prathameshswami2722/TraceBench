"""Measured Ollama evaluation with strict grading and durable checkpoints."""

import json
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from .domain import Dataset, Question

SYSTEM = "Answer the question using only the synthetic log records. Return exactly one JSON object with key answer and no other keys. Use a JSON integer for counts, a string for other answers. Do not include an explanation."
OPTIONS = {"temperature": 0, "seed": 23, "num_ctx": 4096, "num_predict": 100}


def prompt(question: Question, lines: list[str]) -> list[dict[str, str]]:
    numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(lines, 1))
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Question: {question.text}\n\nLog records:\n{numbered}"},
    ]


def parse_answer(raw: str, answer_type: str) -> int | str:
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"answer"}:
        raise ValueError("Expected one answer field")
    answer = obj["answer"]
    if answer_type == "count":
        if type(answer) is not int or answer < 0:
            raise ValueError("Expected a nonnegative integer")
        return answer
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Expected a nonempty string")
    answer = answer.strip()
    if answer_type == "ip":
        return str(ip_address(answer))
    if answer_type == "timestamp":
        value = datetime.fromisoformat(answer)
        if value.tzinfo is None:
            raise ValueError("Timestamp must include timezone")
        return value.astimezone(timezone.utc).isoformat()
    return answer


def grade(raw: str, question: Question) -> tuple[str, int | str | None]:
    try:
        normalized = parse_answer(raw, question.answer_type)
    except (ValueError, TypeError, OverflowError):
        return "unparseable", None
    return ("correct" if normalized == question.expected else "incorrect"), normalized


def request_json(url: str, payload: dict | None = None, timeout: int = 120) -> Any:
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def save(result: dict, path: Path) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def run(dataset: Dataset, model: str, endpoint: str, output: Path) -> dict:
    """Compatibility entry point for the quality-gated experiment runner."""
    from .experiments import execute

    return execute(dataset, model, endpoint, output)
