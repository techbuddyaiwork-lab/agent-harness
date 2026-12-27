"""Command-line entry point."""

import argparse
import sqlite3
from pathlib import Path

from repo_triage.checks import ALLOWED_CHECKS
from repo_triage.controller import MAX_RETRIES, run_triage
from repo_triage.guardrails import GuardrailError, resolve_repo_root
from repo_triage.memory import LocalMemory
from repo_triage.ollama import OllamaClient, OllamaError


def _confirm_check(check_name: str, root: Path) -> bool:
    print(
        f"This will run {check_name!r} in {root}. Test and lint commands execute "
        "repository code; continue only for a repository you trust."
    )
    return input("Run the selected check? [y/N] ").strip().lower() == "y"


def _confirm_patch(diff: str) -> bool:
    print("\nProposed patch:\n")
    print(diff, end="" if diff.endswith("\n") else "\n")
    return input("\nApply this exact patch? [y/N] ").strip().lower() == "y"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-triage",
        description="Triage local test/lint failures with Ollama and review patch proposals.",
    )
    parser.add_argument("--repo", required=True, help="Local repository root.")
    parser.add_argument("--check", choices=ALLOWED_CHECKS)
    parser.add_argument("--file", action="append", default=[], help="Relative context file; repeatable.")
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=120, help="Check timeout in seconds.")
    parser.add_argument("--ollama-url", default="http://localhost:11434")
    parser.add_argument("--model", default="llama3.1")
    parser.add_argument("--ollama-timeout", type=int, default=90)
    memory_actions = parser.add_mutually_exclusive_group()
    memory_actions.add_argument("--show-memory", action="store_true")
    memory_actions.add_argument("--clear-memory", action="store_true")
    parser.add_argument(
        "--remember",
        action="store_true",
        help="Use and save minimal local run history for this repository.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not 0 <= args.max_retries <= MAX_RETRIES:
        parser.error(f"--max-retries must be between 0 and {MAX_RETRIES}.")
    if args.timeout < 1 or args.ollama_timeout < 1:
        parser.error("Timeout values must be at least one second.")

    try:
        root = resolve_repo_root(args.repo)
    except (OSError, GuardrailError, ValueError) as exc:
        print(f"Configuration error: {exc}")
        return 2

    memory_store = LocalMemory(root)
    try:
        if args.show_memory:
            entries = memory_store.recent(limit=10)
            if not entries:
                print("No saved run history.")
            for entry in entries:
                print(
                    f"{entry.created_at} | {entry.check_name} | {entry.status} | "
                    f"retries={entry.retries_used} | approved={entry.approved}"
                )
                if entry.diagnosis:
                    print(f"  {entry.diagnosis}")
            return 0
        if args.clear_memory:
            print(f"Cleared {memory_store.clear()} saved run(s).")
            return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"Memory error: {exc}")
        return 2

    if args.check is None:
        parser.error("--check is required unless --show-memory or --clear-memory is used.")
    try:
        client = OllamaClient(
            endpoint=args.ollama_url,
            model=args.model,
            timeout_seconds=args.ollama_timeout,
        )
        prior_memory = memory_store.recent() if args.remember else []
    except (OSError, OllamaError, sqlite3.Error, ValueError) as exc:
        print(f"Configuration error: {exc}")
        return 2

    if not _confirm_check(args.check, root):
        print("Run cancelled; no check was started.")
        return 1

    try:
        state = run_triage(
            root=root,
            check_name=args.check,
            max_retries=args.max_retries,
            timeout_seconds=args.timeout,
            context_paths=args.file,
            client=client,
            approve=_confirm_patch,
            memory=prior_memory,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Run error: {exc}")
        return 2

    if args.remember:
        try:
            memory_store.record_run(args.check, state)
        except (OSError, sqlite3.Error) as exc:
            print(f"Could not save local memory: {exc}")
            return 2

    print("\nRun summary")
    print(f"Status: {state.status}")
    print(f"Checks run: {len(state.checks)}")
    print(f"Retries used: {state.retries_used}/{state.max_retries}")
    if state.checks and not state.checks[-1].succeeded:
        latest = state.checks[-1]
        print(f"Latest check exit code: {latest.returncode}; timed out: {latest.timed_out}")
        if latest.stdout:
            print(f"stdout:\n{latest.stdout}")
        if latest.stderr:
            print(f"stderr:\n{latest.stderr}")
    if state.plan:
        print("Plan:")
        for step in state.plan:
            print(f"  - {step}")
    if state.diagnosis:
        print(f"Diagnosis: {state.diagnosis}")
    if state.changed_files:
        print(f"Changed files: {', '.join(state.changed_files)}")
    print(f"Result: {state.stop_reason}")
    return 0 if state.status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
