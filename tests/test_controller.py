import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repo_triage.controller import run_triage
from repo_triage.guardrails import resolve_repo_root
from repo_triage.models import CheckResult, Diagnosis, ProposedEdit


class FakeClient:
    def __init__(self, diagnosis: Diagnosis) -> None:
        self.diagnosis = diagnosis
        self.calls = 0

    def diagnose(self, **_kwargs) -> Diagnosis:
        self.calls += 1
        return self.diagnosis


class ControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = resolve_repo_root(self.temporary.name)
        (self.root / "sample.py").write_text("answer = 1\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    @patch("repo_triage.controller.run_check")
    def test_applies_approved_patch_and_stops_when_check_passes(self, mocked_check) -> None:
        mocked_check.side_effect = [
            CheckResult(("pytest",), 1, "failed", "", False),
            CheckResult(("pytest",), 0, "passed", "", False),
        ]
        client = FakeClient(
            Diagnosis(
                plan=("Inspect the failing value",),
                diagnosis="The value should be two.",
                edits=(ProposedEdit("sample.py", "answer = 1", "answer = 2"),),
            )
        )

        state = run_triage(
            self.root,
            "pytest",
            max_retries=1,
            timeout_seconds=10,
            context_paths=["sample.py"],
            client=client,
            approve=lambda _diff: True,
        )

        self.assertEqual(state.status, "passed")
        self.assertEqual(state.retries_used, 1)
        self.assertEqual((self.root / "sample.py").read_text(encoding="utf-8"), "answer = 2\n")

    @patch("repo_triage.controller.run_check")
    def test_does_not_apply_edit_to_unsupplied_file(self, mocked_check) -> None:
        mocked_check.return_value = CheckResult(("pytest",), 1, "failed", "", False)
        client = FakeClient(
            Diagnosis(
                plan=("Inspect the failure",),
                diagnosis="A change may help.",
                edits=(ProposedEdit("sample.py", "answer = 1", "answer = 2"),),
            )
        )

        state = run_triage(
            self.root,
            "pytest",
            max_retries=1,
            timeout_seconds=10,
            context_paths=[],
            client=client,
            approve=lambda _diff: self.fail("Approval must not be requested"),
        )

        self.assertEqual(state.status, "blocked")
        self.assertEqual((self.root / "sample.py").read_text(encoding="utf-8"), "answer = 1\n")

    @patch("repo_triage.controller.run_check")
    def test_stops_without_model_call_when_retry_budget_is_zero(self, mocked_check) -> None:
        mocked_check.return_value = CheckResult(("pytest",), 1, "failed", "", False)
        client = FakeClient(
            Diagnosis(plan=("Never called",), diagnosis="N/A", edits=())
        )

        state = run_triage(
            self.root,
            "pytest",
            max_retries=0,
            timeout_seconds=10,
            context_paths=[],
            client=client,
            approve=lambda _diff: False,
        )

        self.assertEqual(state.status, "failed")
        self.assertEqual(client.calls, 0)


if __name__ == "__main__":
    unittest.main()
