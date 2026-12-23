import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import URLError

from tracebench.benchmark import grade, prompt, run
from tracebench.domain import Dataset
from tracebench.generator import generate
from tracebench.verify import recompute, verify


class GeneratorTests(unittest.TestCase):
    def test_many_seeds(self):
        for seed in range(100):
            with self.subTest(seed=seed):
                dataset = generate(seed)
                self.assertEqual(verify(dataset), 20)
                self.assertEqual(dataset.id, generate(seed).id)
                self.assertNotEqual(dataset.id, generate(seed + 1).id)
                self.assertEqual(
                    {q.attack_type for q in dataset.questions}, {"brute_force", "path_traversal"}
                )

    def test_byte_identical_exports(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("a", "b"):
                generate(23).export(root / name)
            self.assertEqual(Dataset.load(root / "a").id, Dataset.load(root / "b").id)
            for file in (root / "a").iterdir():
                self.assertEqual(file.read_bytes(), (root / "b" / file.name).read_bytes())
            log = root / "a" / "window-1.log"
            log.write_text(log.read_text() + "changed\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                Dataset.load(root / "a")

    def test_independent_verifier_detects_wrong_key_and_evidence(self):
        dataset = generate(23)
        q = dataset.questions[0]
        for mutation in (replace(q, expected=q.expected + 1), replace(q, evidence=[])):
            invalid = replace(dataset, questions=[mutation])
            with self.assertRaisesRegex(ValueError, q.id):
                verify(invalid)

    def test_raw_line_mutation_changes_count(self):
        dataset = generate(23)
        q = dataset.questions[0]
        lines = dataset.logs[q.file].copy()
        lines[q.evidence[0] - 1] = lines[q.evidence[0] - 1].replace("Failed", "Accepted")
        self.assertEqual(recompute(q, lines)[0], q.expected - 1)

    def test_ambiguity_detected(self):
        dataset = generate(23)
        q = dataset.questions[1]
        lines = dataset.logs[q.file].copy()
        source = q.expected
        lines.extend(lines[i - 1].replace(source, "192.0.2.1") for i in q.evidence)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            recompute(q, lines)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.dataset = generate(23)
        self.q = self.dataset.questions[0]

    def test_strict_grading(self):
        self.assertEqual(grade(f'{{"answer": {self.q.expected}}}', self.q)[0], "correct")
        self.assertEqual(grade('{"answer": 0}', self.q)[0], "incorrect")
        for raw in (
            "true",
            '{"answer": true}',
            '{"answer": "5"}',
            '{"answer": -1}',
            '{"answer": 1, "extra": 2}',
            "not json",
            '{"answer": 1.0}',
        ):
            with self.subTest(raw=raw):
                self.assertEqual(grade(raw, self.q)[0], "unparseable")

    def test_timezone_normalization(self):
        q = self.dataset.questions[2]
        from datetime import datetime, timedelta, timezone

        value = datetime.fromisoformat(q.expected).astimezone(
            timezone(timedelta(hours=5, minutes=30))
        )
        self.assertEqual(grade('{"answer": "' + value.isoformat() + '"}', q)[0], "correct")
        self.assertEqual(grade('{"answer": "2026-01-01T08:00:00"}', q)[0], "unparseable")

    def test_prompt_is_exact_public_projection(self):
        q = self.q
        lines = self.dataset.logs[q.file]
        original = prompt(q, lines)
        modified = replace(
            q,
            expected=999999,
            evidence=[],
            predicate={"private": True},
            attack_type="private",
            difficulty="private",
        )
        self.assertEqual(original, prompt(modified, lines))
        self.assertEqual(
            original[1]["content"],
            f"Question: {q.text}\n\nLog records:\n"
            + "\n".join(f"{i}: {line}" for i, line in enumerate(lines, 1)),
        )

    def test_endpoint_failure_preserved(self):
        with (
            TemporaryDirectory() as directory,
            patch("tracebench.experiments.request_json", side_effect=URLError("offline")),
        ):
            result = run(self.dataset, "test", "http://localhost", Path(directory))
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(len(result["replies"]), 0)
            self.assertEqual(len(list(Path(directory).glob("*.json"))), 1)

    def test_all_verdicts_counted(self):
        dataset = replace(
            self.dataset,
            questions=self.dataset.questions[:4],
            logs={"window-1.log": self.dataset.logs["window-1.log"]},
            attacks=[],
        )
        responses = [
            {"models": [{"name": "test", "digest": "fixture"}]},
            {"version": "fixture"},
            {"message": {"content": f'{{"answer": {self.q.expected}}}'}, "eval_count": 5},
            {"message": {"content": '{"answer":"192.0.2.42"}'}},
            {"message": {"content": "invalid"}},
            URLError("timeout"),
        ]
        with (
            TemporaryDirectory() as directory,
            patch("tracebench.experiments.request_json", side_effect=responses),
        ):
            result = run(dataset, "test", "http://localhost", Path(directory))
            self.assertEqual(
                result["counts"],
                {"correct": 1, "incorrect": 1, "unparseable": 1, "endpoint_failure": 1},
            )
            self.assertEqual(result["accuracy"], 0.25)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["replies"][0]["completion_tokens"], 5)
            self.assertIsNone(result["replies"][1]["completion_tokens"])


if __name__ == "__main__":
    unittest.main()
