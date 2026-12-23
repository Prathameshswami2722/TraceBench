"""Resolve supported public questions from raw log records."""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from ipaddress import ip_address
from urllib.parse import unquote

from .domain import Dataset, Question

AUTH = re.compile(
    r"(?P<time>\S+) (?P<host>\S+) sshd\[\d+\]: (?P<action>Accepted|Failed) "
    r"password for (?P<user>\S+) from (?P<ip>\S+) port \d+ ssh2"
)
ACCESS = re.compile(
    r'(?P<ip>\S+) - - \[(?P<time>[^\]]+)\] "(?P<method>\S+) '
    r'(?P<path>\S+) HTTP/1\.1" \d+ \d+ "[^"]*" "[^"]*"'
)
MONTHS = {
    month: i for i, month in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)
}


@dataclass(frozen=True)
class Record:
    time: datetime
    ip: str
    format: str
    action: str = ""
    user: str = ""
    method: str = ""
    path: str = ""


def parse_line(line: str) -> Record:
    match = AUTH.fullmatch(line)
    if match:
        record = match.groupdict()
        moment = datetime.fromisoformat(record["time"])
        if moment.tzinfo is None:
            raise ValueError("Auth timestamp must include timezone")
        return Record(
            moment.astimezone(timezone.utc),
            str(ip_address(record["ip"])),
            "auth",
            record["action"],
            record["user"],
        )
    match = ACCESS.fullmatch(line)
    if match:
        record = match.groupdict()
        day, month, tail = record["time"].split("/", 2)
        if month not in MONTHS:
            raise ValueError("Invalid access timestamp month")
        numeric = f"{day}/{MONTHS[month]:02}/{tail}"
        moment = datetime.strptime(numeric, "%d/%m/%Y:%H:%M:%S %z")
        return Record(
            moment.astimezone(timezone.utc),
            str(ip_address(record["ip"])),
            "access",
            method=record["method"],
            path=record["path"],
        )
    raise ValueError(f"Invalid synthetic log record: {line}")


@dataclass(frozen=True)
class Query:
    kind: str
    operation: str
    ip: str | None = None


AUTH_SUBJECT = r"failed SSH password entries from (?P<ip>\S+)"
WEB_SUBJECT = (
    r"requests from (?P<ip>\S+) containing directory traversal \(literal or URL-encoded \.\./\)"
)


def public_query(text: str) -> Query:
    """Only public wording determines the independently observable query."""
    if text == "Which source IP generated at least four failed SSH password attempts?":
        return Query("brute_force", "ip")
    if (
        text
        == "Which source IP generated the directory traversal requests (literal or URL-encoded ../)?"
    ):
        return Query("path_traversal", "ip")
    for kind, subject in (("brute_force", AUTH_SUBJECT), ("path_traversal", WEB_SUBJECT)):
        templates = [
            ("count", f"How many {subject} appear\\?"),
            (
                "first",
                f"What is the first timestamp of the {subject}\\? Use ISO 8601 UTC with \\+00:00\\.",
            ),
            (
                "last",
                f"What is the last timestamp of the {subject}\\? Use ISO 8601 UTC with \\+00:00\\.",
            ),
            (
                "user" if kind == "brute_force" else "method",
                f"Which {'username was targeted' if kind == 'brute_force' else 'HTTP method was used'} by the {subject}\\?",
            ),
        ]
        for op, pattern in templates:
            match = re.fullmatch(pattern, text)
            if match:
                return Query(kind, op, str(ip_address(match["ip"])))
    raise ValueError(f"Unsupported public question: {text}")


def relevant(record: Record, query: Query) -> bool:
    category_match = (
        record.action == "Failed" if query.kind == "brute_force" else "../" in unquote(record.path)
    )
    return category_match and (query.ip is None or record.ip == query.ip)


def recompute(question: Question, lines: list[str]) -> tuple[int | str, list[int]]:
    query = public_query(question.text)
    matched = [
        (number, event)
        for number, line in enumerate(lines, 1)
        if relevant(event := parse_line(line), query)
    ]
    if query.operation == "ip" and query.kind == "brute_force":
        counts = Counter(event.ip for _, event in matched)
        matched = [(n, e) for n, e in matched if counts[e.ip] >= 4]
    evidence = [number for number, _ in matched]
    if query.operation == "count":
        return len(matched), evidence
    if not matched:
        raise ValueError(f"No evidence for {question.id}")
    if query.operation in {"first", "last"}:
        extreme = min if query.operation == "first" else max
        value = extreme(event.time for _, event in matched)
        return value.isoformat(timespec="seconds"), [
            number for number, event in matched if event.time == value
        ]
    values = {getattr(event, query.operation) for _, event in matched}
    if len(values) != 1:
        raise ValueError(f"Ambiguous answer for {question.id}: {sorted(values)}")
    return values.pop(), evidence


def verify(dataset: Dataset) -> int:
    for question in dataset.questions:
        actual, evidence = recompute(question, dataset.logs[question.file])
        if (actual, evidence) != (question.expected, question.evidence):
            raise ValueError(f"{question.id}: stored answer or evidence differs from raw logs")
    return len(dataset.questions)
