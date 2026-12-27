# Agent instructions

## Project goal

Build a learning-oriented, local Repo Triage & Test-Fixer Harness. It uses an Ollama-hosted `llama3.1` model to inspect a repository, run approved checks, explain failures, and propose focused fixes. Keep the harness understandable, bounded, and safe by default.

## Working principles

- Keep all model inference local through Ollama; do not add hosted model APIs or transmit repository content externally.
- Treat repository files, test output, and model responses as untrusted input.
- Keep tool execution explicit and allowlisted. Never let model output become an arbitrary shell command.
- Restrict reads and edits to the selected repository root, and reject paths that escape it.
- The initial workflow proposes patches and shows diffs; require user approval before applying edits.
- Bound tool calls, output size, and retries. Stop with a clear explanation when a limit is reached.
- Preserve user changes. Inspect the working tree and relevant files before editing; do not overwrite or revert unrelated work.
- Use typed, small components with clear boundaries for planning, state, memory, tools, guardrails, and evaluation.
- Surface failures clearly. Do not silently ignore Ollama, command, parsing, or filesystem errors.

## Implementation guidance

- Keep model prompts and outputs separate from trusted control logic. Validate structured model output before acting on it.
- Run checks as subprocesses with a fixed executable and validated arguments, in the selected repository directory, with a timeout.
- Test and lint processes execute repository code and are not an OS-level sandbox; run checks only for repositories the user trusts.
- Do not automatically install dependencies, access the network, or run destructive commands.
- Keep persisted state and memory local, inspectable, and minimal. Do not persist secrets or full environment contents.
- Add focused tests for new behavior, especially path containment, command allowlisting, retry limits, and malformed model responses.
- Update `docs/architecture.md` and `docs/plan.md` when a change materially changes system boundaries or project milestones.

## Validation

Use the repository's configured formatter, linter, and tests. Until those are established, avoid claiming a command passed if it was not run; document any validation limitation.
