import io
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path

from repo_triage.checks import command_for, run_check


class CheckRunnerTests(unittest.TestCase):
    def test_only_allowlisted_checks_have_commands(self) -> None:
        self.assertIn("-m", command_for("pytest"))
        with self.assertRaises(ValueError):
            command_for("python -c 'print(1)'")

    def test_timeout_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            run_check(Path.cwd(), "pytest", 0)

    @patch("repo_triage.checks.subprocess.Popen")
    def test_runs_without_a_shell(self, mocked_run) -> None:
        process = mocked_run.return_value
        process.stdout = io.BytesIO(b"passed")
        process.stderr = io.BytesIO(b"")
        process.returncode = 0

        result = run_check(Path.cwd(), "pytest", 10)

        self.assertTrue(result.succeeded)
        self.assertFalse(mocked_run.call_args.kwargs["shell"])

    @patch("repo_triage.checks.subprocess.Popen")
    def test_converts_timeout_to_check_result(self, mocked_run) -> None:
        process = mocked_run.return_value
        process.stdout = io.BytesIO(b"partial")
        process.stderr = io.BytesIO(b"")
        process.wait.side_effect = [
            subprocess.TimeoutExpired(cmd=["pytest"], timeout=1),
            None,
        ]

        result = run_check(Path.cwd(), "pytest", 1)

        self.assertTrue(result.timed_out)
        self.assertEqual(result.stdout, "partial")

    @patch("repo_triage.checks.subprocess.Popen")
    def test_keeps_only_bounded_tail_of_output(self, mocked_run) -> None:
        process = mocked_run.return_value
        process.stdout = io.BytesIO(b"x" * 50_000)
        process.stderr = io.BytesIO(b"")
        process.returncode = 1

        result = run_check(Path.cwd(), "pytest", 10)

        self.assertLessEqual(len(result.stdout.encode("utf-8")), 20_100)
        self.assertIn("output truncated", result.stdout)


if __name__ == "__main__":
    unittest.main()
