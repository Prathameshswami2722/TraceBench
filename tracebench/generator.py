"""Generate semantic events, then render logs and derive questions."""

from datetime import datetime, timedelta, timezone
from random import Random
from typing import TypedDict
from urllib.parse import quote

from .domain import Dataset, Question

ANCHOR = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class LegacyEvent(TypedDict):
    time: datetime
    ip: str
    user: str
    action: str
    path: str
    status: int
    planted: bool


def stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def generate(seed: int) -> Dataset:
    rng = Random(seed)
    logs: dict[str, list[str]] = {}
    attacks: list[dict] = []
    questions: list[Question] = []
    for window in range(4):
        auth = window % 2 == 0
        kind = "brute_force" if auth else "path_traversal"
        filename = f"window-{window + 1}.log"
        start = ANCHOR + timedelta(hours=window)
        target = rng.choice(["li", "maya", "ravi", "sam"])
        source = f"203.0.113.{rng.randint(10, 240)}"
        host = f"edge-{window + 1}"
        events: list[LegacyEvent] = []
        for i, background_ip in enumerate(rng.sample(range(1, 255), 18)):
            events.append(
                {
                    "time": start + timedelta(seconds=rng.randrange(300)),
                    "ip": f"198.51.100.{background_ip}",
                    "user": rng.choice(["li", "maya", "ravi", "sam"]),
                    "action": rng.choice(["Accepted", "Failed"]) if auth else "GET",
                    "path": rng.choice(["/", "/index.html", "/assets/logo.png", "/docs"]),
                    "status": rng.choice([200, 200, 304, 404]),
                    "planted": False,
                }
            )
        for i in range(rng.randint(4, 7)):
            events.append(
                {
                    "time": start + timedelta(seconds=30 + i * 19),
                    "ip": source,
                    "user": target,
                    "action": "Failed" if auth else "GET",
                    "path": rng.choice(
                        [
                            "/files/../../etc/passwd",
                            "/files/" + quote("../", safe="") * 2 + "etc/passwd",
                        ]
                    ),
                    "status": rng.choice([403, 404]),
                    "planted": True,
                }
            )
        events.sort(key=lambda event: event["time"])
        rendered = []
        for i, event in enumerate(events, 1):
            t = event["time"]
            if auth:
                line = f"{stamp(t)} {host} sshd[{2100 + i}]: {event['action']} password for {event['user']} from {event['ip']} port {41000 + i} ssh2"
            else:
                time_text = f"{t.day:02}/{MONTHS[t.month - 1]}/{t.year}:{t:%H:%M:%S %z}"
                line = f'{event["ip"]} - - [{time_text}] "{event["action"]} {event["path"]} HTTP/1.1" {event["status"]} {rng.randint(100, 1800)} "-" "Mozilla/5.0"'
            rendered.append(line)
        logs[filename] = rendered
        planted = [(i, e) for i, e in enumerate(events, 1) if e["planted"]]
        lines = [i for i, _ in planted]
        attacks.append(
            {
                "kind": kind,
                "file": filename,
                "source": source,
                "target": target if auth else "/etc/passwd",
                "evidence": lines,
            }
        )
        description = (
            f"failed SSH password entries from {source}"
            if auth
            else f"requests from {source} containing directory traversal (literal or URL-encoded ../)"
        )
        base = {"kind": kind, "ip": source}
        incident = (
            "at least four failed SSH password attempts"
            if auth
            else "the directory traversal requests (literal or URL-encoded ../)"
        )
        subject = f"the {description}"
        templates: list[tuple[str, str, int | str, list[int], dict]] = [
            (f"How many {description} appear?", "count", len(planted), lines, base),
            (f"Which source IP generated {incident}?", "ip", source, lines, {"kind": kind}),
            (
                f"What is the first timestamp of {subject}? Use ISO 8601 UTC with +00:00.",
                "timestamp",
                stamp(planted[0][1]["time"]),
                [lines[0]],
                base,
            ),
            (
                f"What is the last timestamp of {subject}? Use ISO 8601 UTC with +00:00.",
                "timestamp",
                stamp(planted[-1][1]["time"]),
                [lines[-1]],
                base,
            ),
            (
                f"Which username was targeted by {subject}?"
                if auth
                else f"Which HTTP method was used by {subject}?",
                "text",
                target if auth else "GET",
                lines,
                base | {"field": "user" if auth else "method"},
            ),
        ]
        for text, answer_type, answer, evidence, predicate in templates:
            questions.append(
                Question(
                    f"Q{len(questions) + 1:02}",
                    text,
                    filename,
                    answer_type,
                    kind,
                    "easy",
                    predicate,
                    answer,
                    evidence,
                )
            )
    return Dataset(seed, logs, attacks, questions)
