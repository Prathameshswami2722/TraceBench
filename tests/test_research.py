"""Offline checks of behavioral generation, verification and research workflows."""

import json
from dataclasses import replace
from unittest.mock import patch
from urllib.error import URLError

import pytest

from tracebench.analysis import evidence_summary, failure_analysis, grade_v2, paired_metrics
from tracebench.benchmark import prompt
from tracebench.counterfactual import build
from tracebench.domain import Dataset
from tracebench.evidence import evaluate, score_evidence
from tracebench.experiments import estimate, execute
from tracebench.generator import generate
from tracebench.mutations import mutation_report
from tracebench.profiles import PROFILES, generate_profile, profile
from tracebench.quality import report, require_valid
from tracebench.verify import parse_line, public_query, recompute


@pytest.fixture
def baseline():
    return generate(23)


@pytest.mark.parametrize("name", PROFILES)
def test_behavioral_profiles(name):
    settings = profile(name)
    for seed in (0, 23, 99):
        data = generate_profile(seed, settings)
        assert require_valid(data)["valid"]
        assert data.id == generate_profile(seed, settings).id
        assert data.id != generate_profile(seed + 1, settings).id
        assert sum(map(len, data.logs.values())) == 4 * (
            settings.background + settings.incident_events
        )
        assert any("+05:30" in line or "+0530" in line for line in data.logs["window-1.log"])
        assert any("-04:00" in line or "-0400" in line for line in data.logs["window-3.log"])


@pytest.mark.parametrize("kwargs", [{"background": 0}, {"incident_events": 3}, {"noise": 1.1}])
def test_invalid_profiles(kwargs):
    with pytest.raises(ValueError):
        profile("standard", **kwargs)


def test_public_question_is_source_of_truth(baseline):
    q = baseline.questions[0]
    changed = replace(q, predicate={"kind": "unrelated", "ip": "192.0.2.1"})
    assert recompute(changed, baseline.logs[q.file]) == (q.expected, q.evidence)
    with pytest.raises(ValueError, match="Unsupported public question"):
        recompute(replace(q, text="How many events?"), baseline.logs[q.file])
    with pytest.raises(ValueError, match="timezone"):
        parse_line(baseline.logs[q.file][0].replace("+00:00", ""))


def test_mutation_report(baseline):
    results = mutation_report(baseline)
    assert len(results) == 8
    assert all(row["passed"] for row in results)
    assert sum(row["detected"] for row in results) == 6


def test_counterfactual_quality_and_relationships(baseline, tmp_path):
    variants = build(baseline)
    assert 60 <= len(variants.questions) <= 80
    assert variants.id == build(baseline).id
    assert variants.id != build(baseline, seed=2).id
    assert require_valid(variants)["valid"]
    questions = {q.id: q for q in variants.questions}
    parent = {q.id: q for q in baseline.questions}
    for variant in variants.variants:
        if variant["status"] == "rejected":
            assert "reason" in variant
            continue
        q = questions[variant["id"]]
        old = parent[variant["parent_id"]]
        actual, refs = recompute(q, variants.logs[q.file])
        assert actual == variant["transformed_expected"] == q.expected
        assert refs == variant["evidence"]
        assert variant["original_expected"] == old.expected
        if variant["family"] in {"noise", "position"}:
            assert actual == old.expected
        if variant["family"] == "relevant":
            assert actual != old.expected
        if variant["family"] == "position":
            assert refs != old.evidence
        if variant["family"] == "rename" and public_query(q.text).operation in {"ip", "user"}:
            assert actual != old.expected
    variants.export(tmp_path / "variants")
    assert Dataset.load(tmp_path / "variants").id == variants.id


def test_quality_fails_duplicate_and_missing(baseline):
    q = baseline.questions[0]
    assert not report(replace(baseline, questions=baseline.questions + [q]))["valid"]
    corrupt_logs = dict(baseline.logs)
    corrupt_logs[q.file] += [corrupt_logs[q.file][-1]]
    assert not report(replace(baseline, logs=corrupt_logs))["valid"]
    missing = dict(baseline.logs)
    del missing[q.file]
    assert not report(replace(baseline, logs=missing))["valid"]


def test_missing_export_file(baseline, tmp_path):
    folder = tmp_path / "set"
    baseline.export(folder)
    (folder / "window-1.log").unlink()
    with pytest.raises(FileNotFoundError):
        Dataset.load(folder)


def test_parser_v2_strict_recovery(baseline):
    q = baseline.questions[0]
    assert grade_v2(json.dumps({"answer": str(q.expected)}), q) == ("correct", q.expected)
    for raw in (
        '{"answer":"07"}',
        '{"answer":"7.0"}',
        '{"answer":"seven"}',
        '{"answer":7,"answer":0}',
        '{"answer":true}',
        '{"answer":"7 extra"}',
    ):
        assert grade_v2(raw, q)[0] == "unparseable"


def test_evidence_scoring(baseline):
    q = baseline.questions[0]
    gold = q.evidence
    result = evaluate(json.dumps({"answer": q.expected, "evidence_lines": gold}), q, 30)
    assert result["joint_correct"] and result["evidence_f1"] == 1
    partial = score_evidence([gold[0], 999], gold, 30)
    assert partial["evidence_precision"] == 0.5
    assert partial["evidence_recall"] == 1 / len(gold)
    assert partial["invalid_evidence_references"] == 1
    assert not score_evidence(gold + [gold[0]], gold, 30)["evidence_exact"]
    assert score_evidence([], [], 30)["evidence_f1"] == 1
    assert score_evidence([], gold, 30)["evidence_f1"] == 0
    invalid = evaluate('{"answer":7,"evidence_lines":[true]}', q, 30)
    assert invalid["verdict"] == "correct" and not invalid["evidence_format_valid"]


def fake_endpoint(dataset, failed_id=None):
    questions = {prompt(q, dataset.logs[q.file])[1]["content"]: q for q in dataset.questions}

    def request(url, payload=None, timeout=120):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "test", "digest": "fixture"}]}
        if url.endswith("/api/version"):
            return {"version": "fixture"}
        text = payload["messages"][1]["content"]
        q = questions[text]
        if q.id == failed_id:
            raise URLError("fixture interrupted")
        return {
            "message": {"content": json.dumps({"answer": q.expected})},
            "prompt_eval_count": 100,
            "eval_count": 5,
            "done_reason": "stop",
        }

    return request


def test_experiment_resume_and_immutable(baseline, tmp_path):
    with patch("tracebench.experiments.request_json", side_effect=fake_endpoint(baseline, "Q01")):
        result = execute(baseline, "test", "http://localhost", tmp_path)
    assert result["status"] == "incomplete"
    assert result["counts"]["endpoint_failure"] == 1
    path = tmp_path / f"{result['run_id']}.json"
    with patch(
        "tracebench.experiments.request_json", side_effect=fake_endpoint(baseline)
    ) as request:
        completed = execute(baseline, "test", "http://localhost", tmp_path, resume=path)
    assert completed["status"] == "complete"
    assert completed["counts"]["correct"] == 20
    assert request.call_count == 3
    assert len({r["question_id"] for r in completed["replies"]}) == 20
    with pytest.raises(ValueError, match="immutable"):
        execute(baseline, "test", "http://localhost", tmp_path, resume=path)


def test_context_guard(tmp_path):
    large = generate_profile(23, profile("stress-test"))
    assert estimate(large)["conservative_context_bound"] > 4096
    with pytest.raises(ValueError, match="Context budget"):
        execute(large, "test", "http://localhost", tmp_path)


def test_paired_metrics_denominators(baseline):
    variants = build(baseline)
    common = {"model": "test", "model_digest": "test", "options": {}, "prompt_version": 1}
    base = common | {
        "dataset_id": baseline.id,
        "run_id": "a",
        "accuracy": 0.5,
        "replies": [
            {"question_id": q.id, "verdict": "correct" if i % 2 else "incorrect"}
            for i, q in enumerate(baseline.questions)
        ],
    }
    transformed = common | {
        "dataset_id": variants.id,
        "run_id": "b",
        "status": "complete",
        "replies": [{"question_id": q.id, "verdict": "correct"} for q in variants.questions],
    }
    metric = paired_metrics(baseline, variants, base, transformed)["groups"]["noise"]
    assert metric["pairs"] == 20
    assert metric["paired_correctness"] == 0.5
    assert metric["correct_to_incorrect"] == 0
    assert metric["incorrect_to_correct"] == 1
    assert metric["correct_invariance"] == 1
    assert metric["accuracy_degradation"] == -0.5


def test_analysis_and_evidence_summary(baseline):
    q = baseline.questions[0]
    source = {
        "dataset_id": baseline.id,
        "run_id": "test",
        "replies": [
            {
                "question_id": q.id,
                "raw": '{"answer":"8"}',
                "verdict": "unparseable",
                "normalized": None,
            }
        ],
    }
    result = failure_analysis(baseline, source)
    assert result["parser_v2_counts"] == {"incorrect": 1}
    assert len(result["failures"][0]["evidence"]) == len(q.evidence)
    stats = evidence_summary(
        {
            "planned": 1,
            "status": "complete",
            "mode": "evidence",
            "replies": [
                evaluate(json.dumps({"answer": q.expected, "evidence_lines": q.evidence}), q, 30)
            ],
        }
    )
    assert stats["joint_accuracy"] == 1


def test_profile_sources_vary_by_seed_and_hosts_match_zone():
    one = generate_profile(23, profile("minimal"))
    two = generate_profile(24, profile("minimal"))
    assert [a["source"] for a in one.attacks] != [a["source"] for a in two.attacks]
    assert all("auth-asia" in line for line in one.logs["window-1.log"])
    assert all("auth-america" in line for line in one.logs["window-3.log"])


def test_manifest_duplicate_keys_fail(baseline, tmp_path):
    folder = tmp_path / "set"
    baseline.export(folder)
    manifest = folder / "manifest.json"
    original = manifest.read_text()
    manifest.write_text(original.replace('"seed": 23,', '"seed": 23, "seed": 23,', 1))
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        Dataset.load(folder)


def test_evidence_runner_metadata_and_scoring(baseline, tmp_path):
    from tracebench.experiments import messages_for

    public = {messages_for(baseline, q, "evidence")[1]["content"]: q for q in baseline.questions}

    def transport(url, payload=None, timeout=120):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "test", "digest": "fixture"}]}
        if url.endswith("/api/version"):
            return {"version": "fixture"}
        q = public[payload["messages"][1]["content"]]
        return {
            "message": {"content": json.dumps({"answer": q.expected, "evidence_lines": q.evidence})}
        }

    with patch("tracebench.experiments.request_json", side_effect=transport):
        result = execute(baseline, "test", "http://localhost", tmp_path, mode="evidence")
    assert result["mode"] == "evidence"
    assert result["prompt_version"] == "evidence-1"
    assert result["counts"]["correct"] == 20
    assert evidence_summary(result)["joint_accuracy"] == 1.0


def test_report_commands_reject_wrong_run_modes(baseline):
    with pytest.raises(ValueError, match="evidence-mode"):
        evidence_summary({"mode": "exact", "replies": []})
    with pytest.raises(ValueError, match="exact-answer"):
        failure_analysis(baseline, {"mode": "evidence"})
    with pytest.raises(ValueError, match="exact-answer"):
        paired_metrics(baseline, build(baseline), {"mode": "evidence"}, {"mode": "exact"})
