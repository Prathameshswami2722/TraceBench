"""Exercise public CLI paths without requiring a model."""

import json
import sys
from unittest.mock import patch

import pytest

from tracebench.__main__ import main


def invoke(*args):
    with patch.object(sys, "argv", ["tracebench", *map(str, args)]):
        return main()


def test_cli_generate_validate_mutate_and_variants(tmp_path):
    folder = tmp_path / "baseline"
    quality = tmp_path / "quality.json"
    mutations = tmp_path / "mutations.json"
    variants = tmp_path / "variants"
    assert invoke("generate", "--seed", 23, "--out", folder) == 0
    assert invoke("verify", folder) == 0
    assert invoke("validate", folder, "--out", quality) == 0
    assert json.loads(quality.read_text())["valid"]
    assert invoke("mutations", folder, "--out", mutations) == 0
    assert all(row["passed"] for row in json.loads(mutations.read_text()))
    assert invoke("counterfactual", folder, "--out", variants) == 0
    assert invoke("benchmark", variants, "--estimate") == 0


def test_cli_profile_and_errors(tmp_path):
    folder = tmp_path / "behavior"
    assert invoke("generate", "--seed", 7, "--profile", "minimal", "--out", folder) == 0
    with pytest.raises(SystemExit) as error:
        invoke("generate", "--seed", 2, "--background", 12, "--out", tmp_path / "invalid")
    assert error.value.code == 1
    with pytest.raises(SystemExit) as missing:
        invoke("verify", tmp_path / "missing")
    assert missing.value.code == 1


def test_doctor_offline(capsys):
    with patch("tracebench.__main__.request_json", side_effect=OSError("offline fixture")):
        assert invoke("doctor") == 1
    assert "offline fixture" in capsys.readouterr().out
