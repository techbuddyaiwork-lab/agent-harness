import json
import unittest

from repo_triage.ollama import OllamaError, parse_diagnosis, validate_local_endpoint


class OllamaValidationTests(unittest.TestCase):
    def test_parses_valid_diagnosis(self) -> None:
        diagnosis = parse_diagnosis(
            json.dumps(
                {
                    "plan": ["Inspect the failing assertion"],
                    "diagnosis": "The expected value is stale.",
                    "edits": [],
                }
            )
        )
        self.assertEqual(diagnosis.diagnosis, "The expected value is stale.")
        self.assertEqual(diagnosis.edits, ())

    def test_rejects_non_local_endpoint(self) -> None:
        with self.assertRaises(OllamaError):
            validate_local_endpoint("https://example.com")

    def test_rejects_remote_or_path_based_loopback_endpoint(self) -> None:
        with self.assertRaises(OllamaError):
            validate_local_endpoint("http://localhost:11434/proxy")

    def test_rejects_multiple_edits(self) -> None:
        with self.assertRaises(OllamaError):
            parse_diagnosis(
                json.dumps(
                    {
                        "plan": ["Inspect"],
                        "diagnosis": "Failure",
                        "edits": [
                            {"path": "a.py", "old_text": "a", "new_text": "b"},
                            {"path": "b.py", "old_text": "a", "new_text": "b"},
                        ],
                    }
                )
            )


if __name__ == "__main__":
    unittest.main()
