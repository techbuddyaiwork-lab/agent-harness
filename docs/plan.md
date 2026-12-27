# Project plan

## Goal

Create a local, learning-oriented harness that uses Ollama `llama3.1` to triage repository test/lint failures and propose bounded fixes with user approval.

See [the user-story backlog](./user-stories.md) for user-facing requirements and acceptance criteria.

## Milestones

### 1. Establish the CLI and run model

- Create the project skeleton and command-line entry point.
- Accept and validate a selected repository root.
- Define typed run state, status, step budget, and user-facing run summary.
- Add tests for invalid roots and budget boundaries.

**Done when:** a CLI run can be created and reports a clear status without invoking the model.

### 2. Add safe check execution

- Add a configured allowlist for `pytest` and a linter.
- Run only the configured executable and validated arguments; do not use model-provided commands.
- Capture exit code and bounded output; enforce a timeout.
- Add tests for disallowed commands, timeout handling, output bounds, and repository working-directory selection.

**Done when:** the harness can run an approved check and reliably represent success or failure.

### 3. Integrate local Ollama planning and diagnosis

- Add an Ollama client for the local service and configured `llama3.1` model.
- Define and validate a small structured response for plan and diagnosis.
- Pass only relevant, bounded failure context.
- Handle service unavailable, timeout, malformed output, and model errors explicitly.

**Done when:** a failed check produces a validated diagnosis or a clear error without performing an unapproved action.

### 4. Propose and review patches

- Ask for a focused patch proposal tied to the observed failure.
- Validate patch paths and show the exact diff.
- Require explicit user approval before applying changes.
- Preserve existing user edits and reject changes outside the selected repository.

**Done when:** the user can inspect, reject, or approve a constrained patch.

### 5. Add bounded retry and verification

- Rerun the same approved check after an approved patch.
- Track attempts in run state and stop at the configured budget.
- Report whether the check passed, the budget was exhausted, or the run stopped for another reason.

**Done when:** the complete loop terminates predictably and does not retry indefinitely.

### 6. Add memory and evaluation fixtures

- Store minimal local run summaries and approved outcomes, with a way to inspect and clear them.
- Create deterministic fixtures for common failures and guardrail cases.
- Evaluate diagnosis relevance, patch scope, safe stopping, and check outcome separately.

**Current implementation:** optional SQLite run history and a deterministic controller fixture are available. Broader fixture coverage and model-quality evaluation remain future work.

**Done when:** repeat runs can use optional local history and the core behavior is measurable without relying only on subjective manual testing.

## Out of scope for the first version

- Unrestricted shell access or autonomous command selection.
- Automatic patch application without approval.
- Remote model providers or uploading repository content.
- Automatic dependency installation or network access.
- Multi-agent execution, background daemons, and broad repository refactoring.

## Completion criteria

- The application uses local Ollama `llama3.1` and gives actionable errors when Ollama is unavailable.
- Only configured checks can run, with bounded output and timeouts.
- Reads and proposed edits are constrained to the selected repository.
- Applying a patch requires user approval.
- A run terminates on success, error, rejection, or budget exhaustion and records a clear outcome.
- Focused tests cover the behavior and safety boundaries described above.
