"""Version 2 behavioral synthetic generator; legacy version remains reproducible."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from random import Random

from .domain import Dataset, Question
from .generator import MONTHS


@dataclass(frozen=True)
class Profile:
    name: str
    background: int
    incident_events: int
    noise: float
    difficulty: str

    def __post_init__(self) -> None:
        if self.name not in PROFILES:
            raise ValueError("Unknown profile")
        if type(self.background) is not int or not 4 <= self.background <= 1000:
            raise ValueError("Background must be an integer from 4 to 1000")
        if type(self.incident_events) is not int or not 4 <= self.incident_events <= 50:
            raise ValueError("Incident events must be an integer from 4 to 50")
        if not 0 <= self.noise <= 1:
            raise ValueError("Noise must be between zero and one")
        if self.difficulty not in {"easy", "medium", "hard"}:
            raise ValueError("Invalid difficulty")


PROFILES = {
    "minimal": (12, 4, 0.15, "easy"),
    "standard": (36, 6, 0.25, "medium"),
    "noisy": (100, 7, 0.7, "hard"),
    "stress-test": (500, 12, 0.8, "hard"),
}


@dataclass(frozen=True)
class Identity:
    username: str
    address: str


@dataclass(frozen=True)
class Event:
    time: datetime
    address: str
    user: str
    action: str
    path: str
    status: int
    size: int
    planted: bool = False


def profile(
    name: str,
    background: int | None = None,
    incident_events: int | None = None,
    noise: float | None = None,
) -> Profile:
    if name not in PROFILES:
        raise ValueError(f"Unknown profile {name}")
    volume, density, rate, difficulty = PROFILES[name]
    return Profile(
        name,
        volume if background is None else background,
        density if incident_events is None else incident_events,
        rate if noise is None else noise,
        difficulty,
    )


def utc_stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def render(event: Event, auth: bool, host: str, line: int) -> str:
    if auth:
        return (
            f"{event.time.isoformat(timespec='seconds')} {host} sshd[{2100 + line}]: "
            f"{event.action} password for {event.user} from {event.address} port {41000 + line} ssh2"
        )
    t = event.time
    date = f"{t.day:02}/{MONTHS[t.month - 1]}/{t.year}:{t:%H:%M:%S %z}"
    return (
        f'{event.address} - - [{date}] "{event.action} {event.path} HTTP/1.1" '
        f'{event.status} {event.size} "-" "Mozilla/5.0"'
    )


def questions_for(
    file: str,
    events: list[Event],
    auth: bool,
    difficulty: str,
    source: str,
    target: str,
    offset: int,
) -> list[Question]:
    planted = [(i, e) for i, e in enumerate(events, 1) if e.planted]
    evidence = [i for i, _ in planted]
    kind = "brute_force" if auth else "path_traversal"
    description = (
        f"failed SSH password entries from {source}"
        if auth
        else f"requests from {source} containing directory traversal (literal or URL-encoded ../)"
    )
    incident = (
        "at least four failed SSH password attempts"
        if auth
        else "the directory traversal requests (literal or URL-encoded ../)"
    )
    values: list[tuple[str, str, int | str, list[int]]] = [
        (f"How many {description} appear?", "count", len(planted), evidence),
        (f"Which source IP generated {incident}?", "ip", source, evidence),
        (
            f"What is the first timestamp of the {description}? Use ISO 8601 UTC with +00:00.",
            "timestamp",
            utc_stamp(planted[0][1].time),
            [evidence[0]],
        ),
        (
            f"What is the last timestamp of the {description}? Use ISO 8601 UTC with +00:00.",
            "timestamp",
            utc_stamp(planted[-1][1].time),
            [evidence[-1]],
        ),
        (
            f"Which username was targeted by the {description}?"
            if auth
            else f"Which HTTP method was used by the {description}?",
            "text",
            target if auth else "GET",
            evidence,
        ),
    ]
    return [
        Question(f"Q{offset + i:02}", text, file, answer_type, kind, difficulty, {}, expected, refs)
        for i, (text, answer_type, expected, refs) in enumerate(values, 1)
    ]


def generate_profile(seed: int, settings: Profile) -> Dataset:
    rng = Random(seed)
    inventory = [
        Identity(user, f"198.51.100.{ip}")
        for user, ip in zip(
            ("li", "maya", "ravi", "sam", "casey", "noor", "alex", "devon"),
            rng.sample(range(10, 240), 8),
            strict=True,
        )
    ]
    service = Identity("svc_monitor", "192.0.2.10")
    logs: dict[str, list[str]] = {}
    attacks: list[dict] = []
    questions: list[Question] = []
    incident_addresses = rng.sample(range(10, 240), 4)
    for window in range(4):
        auth = window % 2 == 0
        file = f"window-{window + 1}.log"
        host = f"{'auth' if auth else 'web'}-{'asia' if window < 2 else 'america'}"
        zone = (
            timezone(timedelta(hours=5, minutes=30))
            if window < 2
            else timezone(timedelta(hours=-4))
        )
        hour = (9, 10, 15, 20)[window]
        base = datetime(2026, 1, 5, hour, tzinfo=zone)
        source = f"203.0.113.{incident_addresses[window]}"
        target = rng.choice(inventory).username
        events: list[Event] = []
        failures: dict[str, int] = {}
        # Group events into sessions; business-hour windows have denser arrivals.
        spacing = 15 if hour < 18 else 45
        for i in range(settings.background):
            if i % 4 == 0:
                identity = service if i % 16 == 0 else rng.choice(inventory)
                session_start = i * spacing
            moment = base + timedelta(seconds=session_start + (i % 4) * 3)
            if auth:
                failed = (
                    identity != service
                    and rng.random() < settings.noise / 2
                    and failures.get(identity.address, 0) < 3
                )
                if failed:
                    failures[identity.address] = failures.get(identity.address, 0) + 1
                action, path = ("Failed" if failed else "Accepted"), ""
                status, size = 0, 0
            else:
                action = "GET"
                path = (
                    "/health"
                    if identity == service
                    else rng.choice(["/", "/docs", "/assets/logo.png", "/api/status"])
                )
                if rng.random() < settings.noise:
                    path = rng.choice(
                        ["/docs/..hidden", "/files/%2e", "/missing", "/assets/logo.png"]
                    )
                status = rng.choices([200, 304, 404, 403, 500], [75, 16, 6, 2, 1])[0]
                size = rng.randint(100, 2600)
            events.append(
                Event(moment, identity.address, identity.username, action, path, status, size)
            )
        # Unique incident timestamps interleaved within the traffic window.
        for index in range(settings.incident_events):
            moment = base + timedelta(seconds=1 + index * (7 if hour < 18 else 17))
            path = rng.choice(["/files/../../etc/passwd", "/files/..%2F..%2Fetc/passwd"])
            events.append(
                Event(
                    moment,
                    source,
                    target,
                    "Failed" if auth else "GET",
                    path,
                    rng.choice([403, 404]),
                    rng.randint(100, 500),
                    True,
                )
            )
        events.sort(key=lambda event: event.time)
        logs[file] = [render(event, auth, host, i) for i, event in enumerate(events, 1)]
        lines = [i for i, event in enumerate(events, 1) if event.planted]
        attacks.append(
            {
                "kind": "brute_force" if auth else "path_traversal",
                "file": file,
                "source": source,
                "target": target if auth else "/etc/passwd",
                "evidence": lines,
            }
        )
        questions.extend(
            questions_for(file, events, auth, settings.difficulty, source, target, len(questions))
        )
    return Dataset(seed, logs, attacks, questions, "2.0.0", asdict(settings))
