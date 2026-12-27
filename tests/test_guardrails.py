import tempfile
import unittest
from pathlib import Path

from repo_triage.guardrails import (
    GuardrailError,
    apply_approved_edit,
    prepare_edit,
    read_context_files,
    resolve_repo_root,
)
from repo_triage.models import ProposedEdit


class GuardrailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = resolve_repo_root(self.temporary.name)
        self.source = self.root / "sample.py"
        self.source.write_text("answer = 1\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_rejects_parent_path(self) -> None:
        with self.assertRaises(GuardrailError):
            read_context_files(self.root, ["../outside.py"])

    def test_rejects_absolute_windows_path(self) -> None:
        with self.assertRaises(GuardrailError):
            read_context_files(self.root, [r"C:\outside.py"])

    def test_prepares_and_applies_exact_approved_change(self) -> None:
        prepared = prepare_edit(
            self.root,
            ProposedEdit("sample.py", "answer = 1", "answer = 2"),
        )

        self.assertIn("-answer = 1", prepared.diff)
        apply_approved_edit(self.root, prepared)
        self.assertEqual(self.source.read_text(encoding="utf-8"), "answer = 2\n")

    def test_refuses_ambiguous_replacement(self) -> None:
        with self.assertRaises(GuardrailError):
            prepare_edit(
                self.root,
                ProposedEdit("sample.py", " ", "  "),
            )

    def test_refuses_file_changed_after_review(self) -> None:
        prepared = prepare_edit(
            self.root,
            ProposedEdit("sample.py", "answer = 1", "answer = 2"),
        )
        self.source.write_text("answer = 3\n", encoding="utf-8")

        with self.assertRaises(GuardrailError):
            apply_approved_edit(self.root, prepared)
        self.assertEqual(self.source.read_text(encoding="utf-8"), "answer = 3\n")


if __name__ == "__main__":
    unittest.main()
