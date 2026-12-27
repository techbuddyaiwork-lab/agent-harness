"""Allowlisted local test and lint execution."""

import subprocess
import sys
from threading import Thread
from pathlib import Path

from repo_triage.models import CheckResult

OUTPUT_LIMIT = 20_000
ALLOWED_CHECKS = ("pytest", "ruff")


def command_for(check: str) -> tuple[str, ...]:
    if check == "pytest":
        return (sys.executable, "-m", "pytest")
    if check == "ruff":
        return (sys.executable, "-m", "ruff", "check", ".")
    raise ValueError(f"Unsupported check {check!r}; choose from: {', '.join(ALLOWED_CHECKS)}")


def _drain_output(stream, storage: bytearray, overflow: list[bool]) -> None:
    while True:
        chunk = stream.read(4096)
        if not chunk:
            return
        if len(storage) + len(chunk) > OUTPUT_LIMIT:
            overflow[0] = True
        storage.extend(chunk)
        if len(storage) > OUTPUT_LIMIT:
            del storage[:-OUTPUT_LIMIT]


def _format_output(storage: bytearray, overflow: bool) -> str:
    value = bytes(storage).decode("utf-8", errors="replace")
    if overflow:
        return f"[... output truncated; showing final {OUTPUT_LIMIT} bytes ...]\n{value}"
    return value


def run_check(root: Path, check: str, timeout_seconds: int) -> CheckResult:
    if timeout_seconds < 1:
        raise ValueError("Check timeout must be at least one second.")
    command = command_for(check)
    try:
        process = subprocess.Popen(
            command,
            cwd=root,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not start check {check!r}: {exc}") from exc

    stdout_storage = bytearray()
    stderr_storage = bytearray()
    stdout_overflow = [False]
    stderr_overflow = [False]
    reader_errors: list[OSError] = []

    def drain(stream, storage: bytearray, overflow: list[bool]) -> None:
        try:
            _drain_output(stream, storage, overflow)
        except OSError as exc:
            reader_errors.append(exc)

    if process.stdout is None or process.stderr is None:
        process.kill()
        process.wait()
        raise RuntimeError("Could not capture check output.")

    stdout_reader = Thread(
        target=drain,
        args=(process.stdout, stdout_storage, stdout_overflow),
        daemon=True,
    )
    stderr_reader = Thread(
        target=drain,
        args=(process.stderr, stderr_storage, stderr_overflow),
        daemon=True,
    )
    stdout_reader.start()
    stderr_reader.start()
    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        process.wait()
    finally:
        stdout_reader.join()
        stderr_reader.join()

    if reader_errors:
        raise RuntimeError(f"Could not capture check output: {reader_errors[0]}")

    return CheckResult(
        command=command,
        returncode=None if timed_out else process.returncode,
        stdout=_format_output(stdout_storage, stdout_overflow[0]),
        stderr=_format_output(stderr_storage, stderr_overflow[0]),
        timed_out=timed_out,
    )
