"""Serializable dataset records and content fingerprints."""

import json
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any

VERSION = "1.0.0"


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous duplicate JSON keys in serialized records."""
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    file: str
    answer_type: str
    attack_type: str
    difficulty: str
    predicate: dict
    expected: int | str
    evidence: list[int]


@dataclass(frozen=True)
class Dataset:
    seed: int
    logs: dict[str, list[str]]
    attacks: list[dict]
    questions: list[Question]
    version: str = VERSION
    config: dict = field(default_factory=dict)
    variants: list[dict] = field(default_factory=list)

    def manifest(self) -> dict:
        result = {
            "generator_version": self.version,
            "seed": self.seed,
            "difficulty": self.config.get("difficulty", "easy"),
            "attacks": self.attacks,
            "questions": [asdict(q) for q in self.questions],
        }
        if self.version != VERSION:
            result.update(config=self.config, variants=self.variants)
        return result

    @property
    def id(self) -> str:
        payload = {"manifest": self.manifest(), "logs": self.logs}
        return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def export(self, root: Path) -> None:
        if any(Path(name).name != name or not name.endswith(".log") for name in self.logs):
            raise ValueError("Invalid log filename")
        root.mkdir(parents=True, exist_ok=False)
        for name, lines in self.logs.items():
            (root / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        (root / "manifest.json").write_text(
            json.dumps(self.manifest() | {"dataset_id": self.id}, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, root: Path) -> "Dataset":
        manifest = json.loads(
            (root / "manifest.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object
        )
        if manifest["generator_version"] not in {VERSION, "2.0.0", "counterfactual-1"}:
            raise ValueError("Unsupported generator version")
        questions = [Question(**q) for q in manifest["questions"]]
        names = {q.file for q in questions}
        if any(Path(name).name != name or not name.endswith(".log") for name in names):
            raise ValueError("Invalid log filename")
        logs = {}
        for name in sorted(names):
            raw = (root / name).read_bytes()
            lines = raw.decode("utf-8").splitlines()
            if raw != ("\n".join(lines) + "\n").encode("utf-8"):
                raise ValueError(f"Dataset checksum mismatch: noncanonical log bytes in {name}")
            logs[name] = lines
        if {p.name for p in root.glob("*.log")} != names:
            raise ValueError("Unexpected log files in dataset")
        dataset = cls(
            manifest["seed"],
            logs,
            manifest["attacks"],
            questions,
            manifest["generator_version"],
            manifest.get("config", {}),
            manifest.get("variants", []),
        )
        if dataset.manifest() != {k: v for k, v in manifest.items() if k != "dataset_id"}:
            raise ValueError("Dataset manifest structure mismatch")
        if dataset.id != manifest["dataset_id"]:
            raise ValueError("Dataset checksum mismatch")
        return dataset
