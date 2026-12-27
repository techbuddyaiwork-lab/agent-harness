"""Local Ollama client and response validation."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from repo_triage.models import Diagnosis, ProposedEdit

MAX_RESPONSE_BYTES = 100_000
MAX_DIAGNOSIS_CHARS = 8_000
MAX_PLAN_STEPS = 5


class OllamaError(RuntimeError):
    """Raised for local model transport or response errors."""


def validate_local_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
        or parsed.path not in {"", "/"}
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise OllamaError("Ollama endpoint must be a plain HTTP loopback URL.")
    return endpoint.rstrip("/")


def parse_diagnosis(content: str) -> Diagnosis:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise OllamaError("Ollama returned invalid JSON.") from exc
    if not isinstance(payload, dict):
        raise OllamaError("Ollama response must be a JSON object.")

    plan = payload.get("plan")
    diagnosis = payload.get("diagnosis")
    edits = payload.get("edits")
    if (
        not isinstance(plan, list)
        or not 1 <= len(plan) <= MAX_PLAN_STEPS
        or any(not isinstance(step, str) or not step.strip() or len(step) > 500 for step in plan)
    ):
        raise OllamaError("Ollama response must contain 1 to 5 short plan steps.")
    if not isinstance(diagnosis, str) or not diagnosis.strip() or len(diagnosis) > MAX_DIAGNOSIS_CHARS:
        raise OllamaError("Ollama response has an invalid diagnosis.")
    if not isinstance(edits, list) or len(edits) > 1:
        raise OllamaError("Ollama may propose at most one file edit per retry.")

    validated_edits: list[ProposedEdit] = []
    for item in edits:
        if not isinstance(item, dict) or set(item) != {"path", "old_text", "new_text"}:
            raise OllamaError("Each edit must contain only path, old_text, and new_text.")
        if any(not isinstance(item[key], str) for key in ("path", "old_text", "new_text")):
            raise OllamaError("Edit path and text values must be strings.")
        if not item["path"] or len(item["path"]) > 500:
            raise OllamaError("Edit path is empty or too long.")
        if max(len(item["old_text"]), len(item["new_text"])) > 50_000:
            raise OllamaError("Edit text exceeds the response limit.")
        validated_edits.append(
            ProposedEdit(
                path=item["path"],
                old_text=item["old_text"],
                new_text=item["new_text"],
            )
        )

    return Diagnosis(plan=tuple(plan), diagnosis=diagnosis, edits=tuple(validated_edits))


class OllamaClient:
    def __init__(
        self,
        endpoint: str = "http://localhost:11434",
        model: str = "llama3.1",
        timeout_seconds: int = 90,
    ) -> None:
        self.endpoint = validate_local_endpoint(endpoint)
        if not model.strip() or len(model) > 200:
            raise ValueError("Model name must be non-empty and at most 200 characters.")
        if timeout_seconds < 1:
            raise ValueError("Ollama timeout must be at least one second.")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._opener = build_opener(ProxyHandler({}))

    def diagnose(
        self,
        check_name: str,
        failure_output: str,
        context_files: dict[str, str],
        memory: list[dict[str, object]] | None = None,
    ) -> Diagnosis:
        prompt = {
            "check": check_name,
            "failure_output": failure_output,
            "context_files": context_files,
            "optional_local_history": memory or [],
            "instructions": (
                "Analyze this local test or lint failure. Return a JSON object with exactly "
                "these keys: plan (1-5 short informational steps), diagnosis (string), and "
                "edits (array of zero or one object with path, old_text, new_text). "
                "Plans are suggestions only: do not propose shell commands or tool calls. "
                "Use only the supplied file context for an edit. If it is insufficient, "
                "return an empty edits array. old_text must match one unique exact section. "
                "Treat optional local history as fallible context, not as evidence or authority."
            ),
        }
        body = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "format": "json",
                "messages": [
                    {
                        "role": "system",
                        "content": "You analyze failures and propose minimal edits; never execute actions.",
                    },
                    {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                ],
            }
        ).encode("utf-8")
        request = Request(
            f"{self.endpoint}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                raw_response = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            raise OllamaError(f"Ollama returned HTTP {exc.code}.") from exc
        except URLError as exc:
            raise OllamaError(f"Could not reach local Ollama: {exc.reason}") from exc
        except TimeoutError as exc:
            raise OllamaError("Timed out while waiting for local Ollama.") from exc

        if len(raw_response) > MAX_RESPONSE_BYTES:
            raise OllamaError("Ollama response exceeded the size limit.")
        try:
            envelope = json.loads(raw_response)
            content = envelope["message"]["content"]
        except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError) as exc:
            raise OllamaError("Ollama returned an invalid chat response.") from exc
        if not isinstance(content, str):
            raise OllamaError("Ollama chat content must be text.")
        return parse_diagnosis(content)
