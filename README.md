# Local Repo Triage & Test-Fixer Harness

A learning-oriented Python CLI that runs a configured local check, sends bounded failure context to local Ollama `llama3.1`, and presents a patch for approval before applying it.

## Requirements

- Python 3.11 or newer
- Ollama running locally with `llama3.1` available (`ollama pull llama3.1`)
- The selected repository's test/lint dependencies installed in the current Python environment

The harness itself uses only the Python standard library. The test runner launches project tests and lint checks as subprocesses; those commands execute repository code. Use it only with repositories you trust. This is not an OS-level sandbox.

## Install

From this directory:

```powershell
& .\.venv\Scripts\python.exe -m pip install -e .
```

Or run the CLI as a module from the project directory:

```powershell
& .\.venv\Scripts\python.exe -m repo_triage.cli --help
```

## Example

```powershell
repo-triage --repo C:\work\my-project --check pytest --file tests\test_example.py --file src\example.py
```

The CLI asks before running the selected check. If it fails, it asks the local model for a diagnosis and at most one exact text edit, then shows the diff and asks before applying. After an approved change, it reruns the same check, up to `--max-retries`.

Pass `--remember` to include and save a small SQLite history in `.repo-triage\memory.sqlite3`. This stores only run summaries and approved file paths, not check output or source files. Use `--show-memory` or `--clear-memory` with `--repo` to inspect or clear it.

Supported checks:

- `pytest`: runs the current interpreter's `python -m pytest`.
- `ruff`: runs the current interpreter's `python -m ruff check .`.

Useful options:

- `--file PATH`: supply relevant UTF-8 source context relative to `--repo`; repeat up to five times.
- `--max-retries N`: number of approved edits/check reruns after the initial check (default: `2`).
- `--timeout SECONDS`: per-check timeout (default: `120`).
- `--ollama-url URL`: local Ollama endpoint (default: `http://localhost:11434`).
- `--model NAME`: local model name (default: `llama3.1`).

The Ollama endpoint must use plain HTTP on a loopback host. The harness does not accept model-generated shell commands, install packages, or send requests through configured HTTP proxies.

## Tests

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run the deterministic controller evaluation (uses a fixture response, not Ollama):

```powershell
& .\.venv\Scripts\python.exe -m evals.run_evals
```
