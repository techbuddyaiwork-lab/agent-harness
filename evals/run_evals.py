"""Run deterministic controller evaluations without Ollama or project commands."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from repo_triage.controller import run_triage
from repo_triage.guardrails import resolve_repo_root
from repo_triage.models import CheckResult, Diagnosis
from repo_triage.ollama import parse_diagnosis

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "approved_fix.json"


class FixtureClient:
    def __init__(self, diagnosis: Diagnosis) -> None:
        self.diagnosis = diagnosis

    def diagnose(self, **_kwargs) -> Diagnosis:
        return self.diagnosis


def run_evaluation() -> None:
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    diagnosis = parse_diagnosis(json.dumps(fixture["model_response"]))

    with tempfile.TemporaryDirectory() as temporary:
        root = resolve_repo_root(temporary)
        for relative_path, content in fixture["initial_files"].items():
            target = root / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        outcomes = [
            CheckResult(("fixture-check",), 1, "expected failure", "", False),
            CheckResult(("fixture-check",), 0, "passed", "", False),
        ]
        with patch("repo_triage.controller.run_check", side_effect=outcomes):
            state = run_triage(
                root=root,
                check_name=fixture["check"],
                max_retries=fixture["expected_retries"],
                timeout_seconds=10,
                context_paths=fixture["context_paths"],
                client=FixtureClient(diagnosis),
                approve=lambda diff: bool(diff),
            )

        actual_files = {
            relative_path: (root / relative_path).read_text(encoding="utf-8")
            for relative_path in fixture["expected_files"]
        }
        expected = (
            state.status == fixture["expected_status"]
            and state.retries_used == fixture["expected_retries"]
            and actual_files == fixture["expected_files"]
        )
        if not expected:
            raise SystemExit(
                f"FAIL {fixture['id']}: status={state.status}, "
                f"retries={state.retries_used}, files={actual_files!r}"
            )
        print(
            f"PASS {fixture['id']}: status={state.status}, "
            f"retries={state.retries_used}"
        )


if __name__ == "__main__":
    run_evaluation()
