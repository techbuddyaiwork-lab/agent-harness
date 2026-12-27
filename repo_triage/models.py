"""Typed values shared by the triage workflow."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CheckResult:
    command: tuple[str, ...]
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def succeeded(self) -> bool:
        return not self.timed_out and self.returncode == 0


@dataclass(frozen=True)
class ProposedEdit:
    path: str
    old_text: str
    new_text: str


@dataclass(frozen=True)
class Diagnosis:
    plan: tuple[str, ...]
    diagnosis: str
    edits: tuple[ProposedEdit, ...]


@dataclass(frozen=True)
class PreparedEdit:
    path: str
    original: str
    updated: str
    diff: str


@dataclass
class RunState:
    max_retries: int
    retries_used: int = 0
    checks: list[CheckResult] = field(default_factory=list)
    status: str = "running"
    stop_reason: str = ""
    diagnosis: str = ""
    plan: tuple[str, ...] = ()
    changed_files: list[str] = field(default_factory=list)

    def finish(self, status: str, reason: str) -> None:
        self.status = status
        self.stop_reason = reason
