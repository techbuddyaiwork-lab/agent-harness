# Architecture

## Purpose

The Local Repo Triage & Test-Fixer Harness is a learning project for building a bounded agent loop around a local model. Given a selected repository and an approved check, it gathers failures, asks Ollama `llama3.1` for a diagnosis and a proposed patch, then helps the user verify the result.

The first version is a local CLI. It does not aim to be a general-purpose autonomous coding agent.

## High-level flow

```text
User
  -> CLI / Run controller
  -> Planner
  -> State store
  -> Allowlisted check tool (pytest or configured linter)
  -> Failure summary
  -> Ollama client (llama3.1)
  -> Validated diagnosis and patch proposal
  -> User reviews diff and approves or rejects
  -> Optional rerun of the same approved check
  -> Evaluation result and run summary
```

The controller owns the workflow. The model may suggest a plan and patch, but it does not choose or execute arbitrary tools.

See [the flow diagram](./flow.md) for the approval-based run sequence and its stop/error paths.

## Components

### CLI and run controller

- Accept a repository root and a configured check to run.
- Create a run with a maximum step/retry budget and explicit status.
- Coordinate planning, tool calls, model requests, user approval, and verification.
- Stop cleanly on success, user rejection, tool/model error, or exhausted budget.

### Planner

- Convert the user's triage request and observed failure into a short, structured plan.
- Keep each step limited to inspection, an approved check, diagnosis, patch proposal, or verification.
- Validate the model's structured response before the controller uses it.
- Do not accept model-provided shell commands or unrestricted tool names.

### State

Track the current run locally:

- Run identifier, repository root, selected check, and current phase.
- Step count, retry count, and budget.
- Check exit code and bounded stdout/stderr.
- Files read or proposed for modification, user approval, and final outcome.

State is operational run data, not a second source of truth for repository files.

### Memory

Start with minimal, local, inspectable memory: run summaries and user-approved outcomes for the selected repository. Memory may inform future diagnosis, but must never override current repository evidence or guardrails. Avoid storing secrets, full environment variables, or unnecessary source and command output. Memory should be optional and clearable.

### Tools

The initial tool set should be deliberately small:

- Read a file under the selected repository root.
- Run a configured check such as `pytest` or a configured linter.
- Show a proposed diff.
- Apply an approved patch.

Run checks as subprocesses with a fixed executable, validated arguments, a working directory under the selected root, bounded output, and a timeout. The model cannot provide an arbitrary executable or shell command.

### Ollama client

- Connect only to the local Ollama service by default (`http://localhost:11434`).
- Use the configured model name `llama3.1`.
- Send only the relevant, bounded context needed for the current diagnosis.
- Handle unavailable service, timeouts, malformed responses, and model errors explicitly.
- Keep provider-specific communication behind a small client boundary.

### Guardrails

- Canonicalize paths and reject reads or writes outside the chosen repository.
- Do not follow a proposed patch to files outside the repository.
- Require approval before applying edits; display the exact diff first.
- Allow only configured checks. No arbitrary shell, network, package installation, or destructive commands.
- Enforce step/retry budgets, per-command timeout, and output/context limits.
- Treat files, check output, and model responses as untrusted data.
- Preserve pre-existing working-tree changes and never silently overwrite them.

### Evaluations

Use deterministic local fixtures and known outcomes to assess:

- Whether the failure is summarized accurately.
- Whether a proposed change is relevant and stays within the repository.
- Whether invalid model output and unsafe tool requests are rejected.
- Whether the harness stops at the configured budget and reports why.
- Whether the approved fix passes the selected check.

Separate harness correctness (for example, allowlist and budget enforcement) from model quality (for example, diagnosis relevance). Do not require a model-generated patch to pass as the only test of a safety control.

## Data flow and trust boundaries

Repository content and subprocess output are untrusted input to the model. Model output is also untrusted input to the controller. Only the controller and validated tool layer may initiate actions. A proposed patch remains inert until the user approves it.

Keep run state, memory, and configuration local. Do not transmit them to remote services.

## Initial implementation choices

- Interface: local command-line application.
- Implementation language: Python 3.11 or newer.
- Model runtime: Ollama with `llama3.1`.
- Workflow: diagnose and propose a patch first; approval is required to apply it.
- Checks: a small explicit allowlist, starting with `pytest` and a configured linter.
- Persistence: run state stays in memory; optional run summaries use a local SQLite database under `.repo-triage/`.
- Evaluation: deterministic controller fixtures complement unit tests; model-quality evaluation remains separate.

These are learning-project defaults. Keep them easy to change through explicit configuration rather than implicit model decisions.
