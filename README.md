# QueueCTL

A small, Windows-friendly Python CLI for managing background job queues using JSON-backed storage.

Features include persistent job storage, retry with exponential backoff, a Dead Letter Queue (DLQ), and a compact tabular CLI powered by Rich.

---

## Key features

- Enqueue jobs using a JSON document or JSON file.
- Persistent job storage in `queue.json` with a separate `dlq.json` for permanently failed jobs.
- Retry mechanism with exponential backoff and configurable `max_retries` and `backoff` policy.
- Dead Letter Queue (DLQ) for jobs that exhaust their retries.
- Configuration management (`config show` / `config set`) for global settings.
- Clean, tabular CLI output using Rich.
- Single-worker or multi-worker simulation (state is persisted in JSON files).

## Quick links

- CLI entry point: `queuectl` (installed via `pip install -e .`)
- Package: `queuectl` (see `src/queuectl`)

## Installation

These instructions assume Windows PowerShell (the default in this workspace). The project requires Python 3.10 or newer (see `pyproject.toml`).

1. Create and activate a virtual environment:

```powershell
python -m venv .venv
# PowerShell activation
.\.venv\Scripts\Activate.ps1
```

2. Install the package in editable mode (this installs dependencies declared in `pyproject.toml`):

```powershell
pip install --upgrade pip
pip install -e .
```

You should now have a `queuectl` console command available in the virtual environment.

## Usage

This README shows the common CLI commands and JSON examples. Replace `queuectl` with `python -m queuectl.cli` if you prefer not to install the package.

### 1) Enqueue a job (from JSON)

You can enqueue a job by passing a JSON string or a path to a JSON file. Example JSON payload:

```json
{
  "id": "job-1",
  "task": "send_email",
  "payload": {
    "to": "user@example.com",
    "subject": "Welcome",
    "body": "Hello from queuectl"
  },
  "meta": {
    "created_by": "cli"
  }
}
```

To enqueue from a file:

```powershell
queuectl enqueue --file myjob.json
```

Or pass JSON directly (PowerShell):

```powershell
queuectl enqueue --json '{"id":"job-1","task":"send_email","payload":{"to":"user@example.com"}}'
```

### 2) List jobs (`ls`)

Show queued, running, and completed jobs in a tabular view:

```powershell
queuectl ls
```

Options may include filters (e.g., `--status queued`) depending on the CLI version.

### 3) Run a worker

Run a single worker that pulls jobs from `queue.json`, executes them (simulated/implemented by your worker), and applies retry/backoff rules:

```powershell
queuectl worker run
```

You can increase concurrency or run multiple processes to simulate multiple workers.

### 4) Purge completed jobs

Remove completed jobs from persistent storage to reclaim space:

```powershell
queuectl purge --status completed
```

Or purge all completed jobs:

```powershell
queuectl purge --all-completed
```

### 5) View Dead Letter Queue (DLQ)

List jobs that failed permanently and were moved to `dlq.json`:

```powershell
queuectl dlq ls
```

To requeue a DLQ job (if supported):

```powershell
queuectl dlq requeue --id job-123
```

### 6) Status summary

Show a concise status summary of the queue and DLQ:

```powershell
queuectl status
```

This typically includes counts: queued, running, completed, failed (DLQ).

### 7) Config show / set

Show configuration values:

```powershell
queuectl config show
```

Set a configuration value (example: change max retries):

```powershell
queuectl config set max_retries 5
queuectl config set backoff 2.0
```

These values control retry behavior (see notes below).

## File structure

Top-level project layout (important files/directories):

```
queuectl/
  pyproject.toml        # project config (requires-python: >=3.10)
  README.md             # (this file)
  queue.json            # persistent queue storage (created at runtime)
  dlq.json              # dead letter queue storage (created at runtime)
  src/
    queuectl/
      __init__.py
      cli.py             # CLI entry point and command definitions
      config.py          # configuration handling (max_retries, backoff)
      models.py          # job models / validation
      storage.py         # JSON-backed persistence for queue & DLQ
      worker.py          # worker loop & retry/backoff logic
      <other files>
  examples/
    job.json             # example job payloads (optional)

```

Note: The precise layout in your workspace may differ slightly (look under `src/queuectl`).

## Example workflow (enqueue → run → list → DLQ → purge → config)

1. Enqueue a job from JSON file:

```powershell
queuectl enqueue --file examples/job.json
```

2. Run a worker that will process jobs and apply retries on failure:

```powershell
queuectl worker run
```

3. List jobs to see statuses:

```powershell
queuectl ls
```

4. If a job fails repeatedly it will be moved to the DLQ; list DLQ:

```powershell
queuectl dlq ls
```

5. Purge completed jobs to clean `queue.json`:

```powershell
queuectl purge --status completed
```

6. Tune retry behavior (change max retries and backoff):

```powershell
queuectl config set max_retries 5
queuectl config set backoff 2.0
queuectl config show
```

## Notes on job behavior, retries and DLQ

- Each job has a limited number of retries (controlled by `max_retries`).
- When a job fails, the worker will schedule a retry using exponential backoff. For example, with `backoff=2.0` and initial delay 1s, retries happen after 1s, 2s, 4s, 8s ... (implementation-specific).
- A job that reaches `max_retries` without success is moved to the Dead Letter Queue (`dlq.json`).
- DLQ items are preserved for inspection, manual requeueing, or analysis.
- Configuration values (`max_retries`, `backoff`) are global defaults. Individual jobs may override retry parameters if supported by the worker implementation.

Edge cases and notes:

- If `queue.json` or `dlq.json` is corrupted, restore from backup or remove to start fresh (data is JSON files on disk).
- Concurrent workers should be coordinated carefully—this project simulates concurrency with file-based state and may not be safe for high concurrency without external locking.

## Requirements

- Python: >= 3.10 (see `pyproject.toml`)
- Dependencies (installed automatically by `pip install -e .`):
  - click
  - rich
  - python-dateutil
  - pydantic

If you prefer to inspect or install them manually:

```powershell
pip install click rich python-dateutil pydantic
```

## Minimal testing

There are two quick ways to validate the basic functionality after installing the package:

1. Smoke-test CLI commands:

```powershell
queuectl config show
queuectl ls
queuectl enqueue --json '{"id":"smoke-1","task":"noop","payload":{}}'
queuectl ls
queuectl worker run
```

2. If the project has a test suite (not included by default), run the tests with `pytest`:

```powershell
pip install -e .[dev]  # if dev extras are provided
pytest -q
```

If you don't have `pytest` configured, the smoke-test (step 1) is sufficient to confirm basic CLI wiring and persistence.

## Troubleshooting

- No `queuectl` command after install: ensure your virtualenv is activated. You can run the module directly:

```powershell
python -m queuectl.cli config show
```

- `queue.json`/`dlq.json` not present: they are created on-demand when the CLI first needs them.

## Contribution and development notes

- The package entry point is `queuectl = "queuectl.cli:main"` as defined in `pyproject.toml`.
- Implementations often keep processing logic in `worker.py` and persistence in `storage.py` for easy extension.

## Completion summary

This README documents installation, usage, example workflows, file layout, behavior notes, and minimal testing for `queuectl`. If you'd like, I can also:

- Add an `examples/` folder with sample job JSON files.
- Add a small `tests/` directory with smoke tests using `pytest`.

---

If you want the README adjusted to include screenshots of CLI output or a short tutorial video link, tell me what you prefer and I will update it.
