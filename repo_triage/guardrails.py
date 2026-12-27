"""Repository path validation and approval-gated edit application."""

import difflib
import os
import shutil
import tempfile
from pathlib import Path, PureWindowsPath

from repo_triage.models import PreparedEdit, ProposedEdit

MAX_FILE_BYTES = 128_000
MAX_CONTEXT_BYTES = 64_000
MAX_CONTEXT_FILES = 5


class GuardrailError(ValueError):
    """Raised when a requested read or edit violates a safety boundary."""


def resolve_repo_root(value: str | Path) -> Path:
    root = Path(value).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise GuardrailError(f"Repository root is not a directory: {root}")
    return root


def resolve_repo_file(root: Path, relative_path: str) -> Path:
    windows_path = PureWindowsPath(relative_path)
    path = Path(relative_path)
    if (
        not relative_path
        or path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or ".." in path.parts
        or ".." in windows_path.parts
    ):
        raise GuardrailError(f"Expected a relative repository path: {relative_path!r}")

    candidate = (root / path).resolve(strict=True)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise GuardrailError(f"Path is outside the repository: {relative_path!r}") from exc

    if not candidate.is_file():
        raise GuardrailError(f"Not a regular file: {relative_path!r}")
    return candidate


def read_context_files(root: Path, relative_paths: list[str]) -> dict[str, str]:
    if len(relative_paths) > MAX_CONTEXT_FILES:
        raise GuardrailError(f"At most {MAX_CONTEXT_FILES} context files may be supplied.")

    result: dict[str, str] = {}
    total_bytes = 0
    for relative_path in relative_paths:
        file_path = resolve_repo_file(root, relative_path)
        raw = file_path.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            raise GuardrailError(f"Context file is too large: {relative_path!r}")
        total_bytes += len(raw)
        if total_bytes > MAX_CONTEXT_BYTES:
            raise GuardrailError("Combined context files exceed the size limit.")
        try:
            result[relative_path] = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise GuardrailError(f"Context file is not UTF-8 text: {relative_path!r}") from exc
    return result


def prepare_edit(root: Path, edit: ProposedEdit) -> PreparedEdit:
    if not edit.old_text:
        raise GuardrailError("An edit must include non-empty old_text.")
    if edit.old_text == edit.new_text:
        raise GuardrailError("The proposed edit does not change the file.")
    if len(edit.old_text.encode("utf-8")) > MAX_FILE_BYTES:
        raise GuardrailError("The proposed replacement is too large.")
    if len(edit.new_text.encode("utf-8")) > MAX_FILE_BYTES:
        raise GuardrailError("The proposed replacement is too large.")

    file_path = resolve_repo_file(root, edit.path)
    raw = file_path.read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        raise GuardrailError(f"Target file is too large: {edit.path!r}")
    try:
        original = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GuardrailError(f"Target file is not UTF-8 text: {edit.path!r}") from exc

    occurrences = original.count(edit.old_text)
    if occurrences != 1:
        raise GuardrailError(
            f"Expected old_text to occur exactly once in {edit.path!r}; found {occurrences}."
        )

    updated = original.replace(edit.old_text, edit.new_text, 1)
    diff = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{edit.path}",
            tofile=f"b/{edit.path}",
        )
    )
    return PreparedEdit(path=edit.path, original=original, updated=updated, diff=diff)


def apply_approved_edit(root: Path, edit: PreparedEdit) -> None:
    target = resolve_repo_file(root, edit.path)
    current = target.read_bytes()
    try:
        current_text = current.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GuardrailError(f"Target file is no longer UTF-8 text: {edit.path!r}") from exc
    if current_text != edit.original:
        raise GuardrailError(
            f"File changed after review; refusing to overwrite: {edit.path!r}"
        )

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = temporary.name
            temporary.write(edit.updated)
            temporary.flush()
            os.fsync(temporary.fileno())
        shutil.copystat(target, temporary_path)
        os.replace(temporary_path, target)
        temporary_path = None
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)
