import tempfile
import unittest
from pathlib import Path

from repo_triage.memory import LocalMemory
from repo_triage.models import RunState


class LocalMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.memory = LocalMemory(Path(self.temporary.name))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_records_only_run_summary_and_can_clear_it(self) -> None:
        state = RunState(max_retries=2, retries_used=1, status="passed")
        state.diagnosis = "Updated the stale expected value."
        state.changed_files.append("tests/test_example.py")

        self.memory.record_run("pytest", state)
        entries = self.memory.recent()

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].check_name, "pytest")
        self.assertEqual(entries[0].diagnosis, state.diagnosis)
        self.assertTrue(entries[0].approved)
        self.assertEqual(self.memory.clear(), 1)
        self.assertEqual(self.memory.recent(), [])

    def test_returns_empty_history_without_creating_memory(self) -> None:
        self.assertEqual(self.memory.recent(), [])
        self.assertFalse(self.memory.database.exists())


if __name__ == "__main__":
    unittest.main()
