import click
import json
from datetime import datetime
from rich.table import Table
from rich.console import Console
import os
import subprocess

from .storage import (
    persist_job,
    load_jobs,
    save_jobs_from_objects,
    load_json_file,
    write_json_file,
    QUEUE_FILE,
    load_dlq,
    add_to_dlq,
)
from .models import Job

console = Console()

# Config file
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "config.json")

def parse_iso_z(s: str):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", ""))
    except Exception:
        return None

# --------------------------
# CLI main group
# --------------------------
@click.group()
def cli():
    """queuectl - Background job queue CLI"""
    pass

# --------------------------
# Enqueue command
# --------------------------
@cli.command(name="enqueue")
@click.argument("json_file", type=click.Path(exists=True))
def enqueue(json_file):
    """Enqueue a job from a JSON file"""
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            job_dict = json.load(f)
    except Exception as e:
        console.print(f"[red]Failed to load {json_file}: {e}[/red]")
        return

    # Ensure defaults
    job_dict.setdefault("state", "pending")
    job_dict.setdefault("attempts", 0)
    job_dict.setdefault("max_retries", 3)
    job_dict.setdefault("next_run_at", None)

    try:
        job = Job(**job_dict)
    except Exception as e:
        console.print(f"[red]Invalid job payload: {e}[/red]")
        return

    persist_job(job)
    console.print(f"[green]Job '{job.id}' enqueued successfully[/green]")

# --------------------------
# List jobs command
# --------------------------
@cli.command(name="ls")
def list_jobs():
    """List queued jobs (table)"""
    jobs = load_jobs()
    table = Table(title="Queue")
    table.add_column("id", style="cyan", no_wrap=True)
    table.add_column("command", style="white")
    table.add_column("state", style="green")
    table.add_column("attempts", style="magenta")
    table.add_column("next_run_at", style="yellow")

    for j in jobs:
        nxt = j.next_run_at if (j.state == "failed" and j.next_run_at) else ""
        table.add_row(j.id, j.command, j.state, str(j.attempts), nxt)
    console.print(table)

# --------------------------
# Worker group
# --------------------------
@cli.group()
def worker():
    """Worker management commands"""
    pass

@worker.command(name="run")
def run_worker():
    """Run worker loop - executes available jobs"""
    jobs = load_jobs()
    if not jobs:
        console.print("[yellow]Queue empty, nothing to run[/yellow]")
        return

    now = datetime.utcnow()

    for job in jobs:
        eligible = False
        if job.state == "pending":
            eligible = True
        elif job.state == "failed" and job.next_run_at:
            nr = parse_iso_z(job.next_run_at)
            if nr and nr <= now:
                eligible = True

        if not eligible:
            continue

        console.print(f"[blue]--> executing {job.id} : {job.command}[/blue]")
        job.mark_state("processing")
        save_jobs_from_objects(jobs)

        try:
            result = subprocess.run(job.command, shell=True, capture_output=True, text=True)
            out = (result.stdout or result.stderr or "").strip()
            if out:
                console.print(out)

            if result.returncode == 0:
                job.mark_state("completed")
                job.clear_next_run()
                console.print(f"[green][ OK ] {job.id} completed[/green]")
            else:
                job.increment_attempts()
                if job.attempts >= job.max_retries:
                    job.mark_state("dead")
                    add_to_dlq(job, reason=f"exit_code={result.returncode}")
                    console.print(f"[red][DLQ] {job.id} moved to DLQ[/red]")
                else:
                    job.schedule_backoff(base=2)
                    job.mark_state("failed")
                    console.print(f"[red][FAIL] {job.id} failed (attempts={job.attempts}) next_run_at={job.next_run_at}[/red]")

        except Exception as e:
            job.increment_attempts()
            if job.attempts >= job.max_retries:
                job.mark_state("dead")
                add_to_dlq(job, reason=f"exec_error={e}")
                console.print(f"[red][DLQ] {job.id} moved to DLQ due to exception[/red]")
            else:
                job.schedule_backoff(base=2)
                job.mark_state("failed")
                console.print(f"[red][ERR] {job.id} failed to execute: {e}[/red]")

        save_jobs_from_objects(jobs)

    console.print("[blue]Worker finished processing available jobs[/blue]")

@worker.command(name="purge")
def worker_purge():
    """Purge completed jobs"""
    raw = load_json_file(QUEUE_FILE)
    items = raw if isinstance(raw, list) else (raw.get("jobs", []) if isinstance(raw, dict) else [])

    removed = [it for it in items if it.get("state") == "completed"]
    remaining = [it for it in items if it.get("state") != "completed"]

    if not removed:
        console.print("[yellow]No completed jobs to purge[/yellow]")
        return

    table = Table(title="Purged jobs")
    table.add_column("id", style="cyan")
    table.add_column("command", style="white")
    table.add_column("state", style="green")
    table.add_column("attempts", style="magenta")
    for it in removed:
        table.add_row(it.get("id", ""), it.get("command", ""), it.get("state", ""), str(it.get("attempts", "")))
    console.print(table)

    write_json_file(QUEUE_FILE, remaining)
    console.print(f"[green]Removed {len(removed)} completed job(s)[/green]")

@worker.command(name="list-dlq")
def dlq_list():
    """List DLQ entries"""
    dlq = load_dlq()
    if not dlq:
        console.print("[yellow]DLQ is empty[/yellow]")
        return

    table = Table(title="Dead Letter Queue")
    table.add_column("id", style="cyan")
    table.add_column("command", style="white")
    table.add_column("reason", style="red")
    table.add_column("moved_at", style="yellow")

    for job in dlq:
        table.add_row(
            job.id,
            job.command,
            getattr(job, "reason", ""),
            getattr(job, "moved_at", "")
        )

    console.print(table)

# --------------------------
# Status command
# --------------------------
@cli.command(name="status")
def status():
    """Show summary of all job states & active workers"""
    jobs = load_jobs()
    states = ["pending", "processing", "completed", "failed", "dead"]
    summary = {s: 0 for s in states}

    for job in jobs:
        if job.state in summary:
            summary[job.state] += 1
        else:
            summary[job.state] = 1

    table = Table(title="Queue Status Summary")
    table.add_column("State", style="cyan")
    table.add_column("Count", style="green")

    for s in states:
        table.add_row(s, str(summary[s]))

    console.print(table)
    console.print("[yellow]Active workers: 1 (local)[/yellow]")

# --------------------------
# Config group
# --------------------------
@click.group()
def config():
    """Manage configuration (retry, backoff, etc.)"""
    pass

def load_config():
    if not os.path.exists(CONFIG_FILE):
        return {"max_retries": 3, "backoff_base": 2}
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

@config.command(name="show")
def config_show():
    """Show current configuration"""
    cfg = load_config()
    for k, v in cfg.items():
        console.print(f"[cyan]{k}[/cyan] = {v}")

@config.command(name="set")
@click.argument("key")
@click.argument("value")
def config_set(key, value):
    """Set a configuration key"""
    cfg = load_config()
    if key not in ["max_retries", "backoff_base"]:
        console.print(f"[red]Unknown config key: {key}[/red]")
        return
    try:
        cfg[key] = int(value)
    except ValueError:
        console.print("[red]Value must be an integer[/red]")
        return
    save_config(cfg)
    console.print(f"[green]{key} set to {value}[/green]")

# Attach config group to CLI
cli.add_command(config)

# Entry point
main = cli
