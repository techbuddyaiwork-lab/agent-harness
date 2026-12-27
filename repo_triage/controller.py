"""Bounded orchestration loop for local repository triage."""

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from repo_triage.checks import run_check
from repo_triage.guardrails import (
    GuardrailError,
    apply_approved_edit,
    prepare_edit,
    read_context_files,
)
from repo_triage.memory import MemoryEntry
from repo_triage.models import Diagnosis, RunState
from repo_triage.ollama import OllamaError

MAX_RETRIES = 10


class DiagnosisClient(Protocol):
    def diagnose(
        self,
        check_name: str,
        failure_output: str,
        context_files: dict[str, str],
        memory: list[dict[str, object]] | None = None,
    ) -> Diagnosis: ...


def run_triage(
    root: Path,
    check_name: str,
    max_retries: int,
    timeout_seconds: int,
    context_paths: list[str],
    client: DiagnosisClient,
    approve: Callable[[str], bool],
    memory: list[MemoryEntry] | None = None,
) -> RunState:
    if not 0 <= max_retries <= MAX_RETRIES:
        raise ValueError(f"Maximum retries must be between 0 and {MAX_RETRIES}.")
    state = RunState(max_retries=max_retries)

    try:
        context_files = read_context_files(root, context_paths)
    except GuardrailError as exc:
        state.finish("blocked", str(exc))
        return state

    while True:
        result = run_check(root, check_name, timeout_seconds)
        state.checks.append(result)
        if result.succeeded:
            state.finish("passed", "The configured check passed.")
            return state

        if state.retries_used >= max_retries:
            state.finish("failed", "Retry budget exhausted before the check passed.")
            return state

        failure_output = (
            f"exit code: {result.returncode}\n"
            f"timed out: {result.timed_out}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )
        try:
            diagnosis: Diagnosis = client.diagnose(
                check_name=check_name,
                failure_output=failure_output,
                context_files=context_files,
                memory=[
                    entry.as_prompt_data()
                    for entry in (memory or [])
                ],
            )
        except OllamaError as exc:
            state.finish("error", str(exc))
            return state

        state.plan = diagnosis.plan
        state.diagnosis = diagnosis.diagnosis
        if not diagnosis.edits:
            state.finish("diagnosed", "No patch was proposed; review the diagnosis.")
            return state
        if not context_files:
            state.finish("blocked", "Patch application requires explicitly supplied context files.")
            return state
        if diagnosis.edits[0].path not in context_files:
            state.finish(
                "blocked",
                "The proposed edit targets a file that was not explicitly supplied as context.",
            )
            return state

        try:
            prepared = prepare_edit(root, diagnosis.edits[0])
        except GuardrailError as exc:
            state.finish("blocked", str(exc))
            return state

        if not approve(prepared.diff):
            state.finish("rejected", "The proposed patch was rejected by the user.")
            return state

        try:
            apply_approved_edit(root, prepared)
        except (GuardrailError, OSError) as exc:
            state.finish("error", f"Could not apply approved patch: {exc}")
            return state

        state.changed_files.append(prepared.path)
        state.retries_used += 1
        try:
            context_files = read_context_files(root, context_paths)
        except GuardrailError as exc:
            state.finish("blocked", str(exc))
            return state
