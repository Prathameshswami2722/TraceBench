"""Versioned, resumable measured runs using the frozen exact-answer prompt."""

import fcntl
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from .benchmark import OPTIONS, grade, prompt, request_json, save
from .domain import Dataset, Question
from .evidence import evaluate
from .quality import require_valid

SOFTWARE_VERSION = "0.2.0"
VERDICTS = ("correct", "incorrect", "unparseable", "endpoint_failure")
EVIDENCE_SYSTEM = (
    "Answer using only the synthetic log records. Return exactly a JSON object "
    "with answer and evidence_lines. Use a JSON integer for counts and a string "
    "otherwise. evidence_lines must be an array of unique original line numbers "
    "supporting the answer. Do not include an explanation."
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def messages_for(dataset: Dataset, question: Question, mode: str) -> list[dict[str, str]]:
    messages = prompt(question, dataset.logs[question.file])
    if mode == "evidence":
        messages[0]["content"] = EVIDENCE_SYSTEM
    return messages


def estimate(dataset: Dataset, mode: str = "exact") -> dict[str, int]:
    sizes = [
        sum(len(m["content"].encode()) for m in messages_for(dataset, q, mode))
        for q in dataset.questions
    ]
    return {
        "requests": len(sizes),
        "input_bytes": sum(sizes),
        "max_input_bytes": max(sizes, default=0),
        "conservative_context_bound": max(sizes, default=0) + 256 + OPTIONS["num_predict"],
    }


def summarize(result: dict) -> None:
    rows = result["replies"]
    result["counts"] = {v: sum(row["verdict"] == v for row in rows) for v in VERDICTS}
    result["accuracy"] = result["counts"]["correct"] / len(rows) if rows else None
    result["attempted"] = len(rows)
    result["duration_seconds"] = round(sum(row["duration_seconds"] for row in rows), 3)
    history = result.get("retry_history", [])
    result["total_attempt_seconds"] = round(
        result["duration_seconds"] + sum(row["duration_seconds"] for row in history), 3
    )
    for key in ("prompt_tokens", "completion_tokens"):
        known = [row[key] for row in rows if row[key] is not None]
        result[key] = sum(known) if known else None
        result[key + "_reported"] = len(known)


def execute(
    dataset: Dataset,
    model: str,
    endpoint: str,
    output: Path,
    mode: str = "exact",
    resume: Path | None = None,
) -> dict:
    require_valid(dataset)
    if mode not in {"exact", "evidence"}:
        raise ValueError("Unsupported evaluation mode")
    budget = estimate(dataset, mode)
    if budget["conservative_context_bound"] > OPTIONS["num_ctx"]:
        raise ValueError(f"Context budget exceeded: {budget}; use a short dataset")
    endpoint = endpoint.rstrip("/")
    output.mkdir(parents=True, exist_ok=True)
    path = resume or output / f"{uuid4()}.json"
    identity = {
        "dataset_id": dataset.id,
        "dataset_seed": dataset.seed,
        "generator_version": dataset.version,
        "model": model,
        "endpoint": endpoint,
        "options": OPTIONS,
        "mode": mode,
        "prompt_version": 1 if mode == "exact" else "evidence-1",
        "grader_version": 1,
        "software_version": SOFTWARE_VERSION,
    }
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Experiment is already running") from exc
        if resume:
            result = json.loads(path.read_text())
            if any(result.get(k) != v for k, v in identity.items()):
                raise ValueError("Resume metadata differs from saved experiment")
            if result["status"] == "complete":
                raise ValueError("Completed experiments are immutable")
        else:
            if path.exists():
                raise ValueError("Run already exists")
            result = identity | {
                "run_id": path.stem,
                "started_at": now(),
                "planned": len(dataset.questions),
                "status": "running",
                "environment": {
                    "python": platform.python_version(),
                    "os": platform.system(),
                    "architecture": platform.machine(),
                },
                "budget": budget,
                "replies": [],
            }
            save(result, path)
        try:
            models = request_json(endpoint + "/api/tags", timeout=10)["models"]
            installed = next((m for m in models if m["name"] == model), None)
            if installed is None:
                raise ValueError(f"Model {model} is not installed")
            digest = installed["digest"]
            if result.get("model_digest", digest) != digest:
                raise ValueError("Model digest changed; start a new experiment")
            result["model_digest"] = digest
            try:
                result["ollama_version"] = request_json(endpoint + "/api/version", timeout=10)[
                    "version"
                ]
            except (OSError, ValueError, KeyError):
                result["ollama_version"] = None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result.update(status="blocked", error=str(exc))
            save(result, path)
            print(f"Blocked: {exc}. Checkpoint: {path}", flush=True)
            return result
        ids = [row["question_id"] for row in result["replies"]]
        planned_ids = [q.id for q in dataset.questions]
        if len(set(ids)) != len(ids) or not set(ids) <= set(planned_ids):
            raise ValueError("Invalid saved question IDs")
        # Preserve previous endpoint failures while retrying their cases.
        result.setdefault("retry_history", []).extend(
            row for row in result["replies"] if row["verdict"] == "endpoint_failure"
        )
        # Only endpoint failures may be retried during explicit resume.
        result["replies"] = [
            row for row in result["replies"] if row["verdict"] != "endpoint_failure"
        ]
        completed = {row["question_id"] for row in result["replies"]}
        result["status"] = "running"
        result.pop("error", None)
        summarize(result)
        save(result, path)
        print(f"Run {path}: {len(completed)}/{len(planned_ids)} saved, budget {budget}", flush=True)
        for q in dataset.questions:
            if q.id in completed:
                continue
            messages = messages_for(dataset, q, mode)
            row: dict[str, Any] = {
                "question_id": q.id,
                "messages": messages,
                "raw": None,
                "normalized": None,
                "prompt_tokens": None,
                "completion_tokens": None,
            }
            started = perf_counter()
            try:
                response = request_json(
                    endpoint + "/api/chat",
                    {
                        "model": model,
                        "messages": messages,
                        "stream": False,
                        "format": "json",
                        "options": OPTIONS,
                    },
                )
                row.update(
                    raw=response["message"]["content"],
                    prompt_tokens=response.get("prompt_eval_count"),
                    completion_tokens=response.get("eval_count"),
                    done_reason=response.get("done_reason"),
                )
                if mode == "evidence":
                    row.update(evaluate(row["raw"], q, len(dataset.logs[q.file])))
                else:
                    row["verdict"], row["normalized"] = grade(row["raw"], q)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                row.update(verdict="endpoint_failure", error=str(exc))
            row["duration_seconds"] = round(perf_counter() - started, 3)
            result["replies"].append(row)
            summarize(result)
            save(result, path)
            print(
                f"{len(result['replies'])}/{len(planned_ids)} {q.id}: {row['verdict']}", flush=True
            )
        result["status"] = "incomplete" if result["counts"]["endpoint_failure"] else "complete"
        result["finished_at"] = now()
        save(result, path)
        print(f"Saved {path}: {result['counts']}, accuracy={result['accuracy']}", flush=True)
        return result
