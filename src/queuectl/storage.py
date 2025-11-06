import json
from datetime import datetime
from pathlib import Path
from .models import Job

# File paths
BASE_DIR = Path(__file__).parent
QUEUE_FILE = BASE_DIR / "queue.json"
DLQ_FILE = BASE_DIR / "dlq.json"

# Helper for datetime serialization
def default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Job):
        return obj.__dict__
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")

# JSON read/write
def load_json_file(file_path):
    if not file_path.exists() or file_path.stat().st_size == 0:
        return []
    with file_path.open("r", encoding="utf-8") as f:
        return json.load(f)

def write_json_file(file_path, data):
    with file_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=default)

# Queue operations
def load_jobs():
    job_dicts = load_json_file(QUEUE_FILE)
    return [Job(**j) for j in job_dicts]

def persist_job(job: Job):
    jobs = load_jobs()
    # replace if same id exists
    jobs = [j for j in jobs if j.id != job.id] + [job]
    write_json_file(QUEUE_FILE, jobs)

def save_jobs_from_objects(jobs):
    """Serialize list of Job objects to QUEUE_FILE"""
    job_dicts = [j.__dict__ if isinstance(j, Job) else j for j in jobs]
    write_json_file(QUEUE_FILE, job_dicts)

# Dead Letter Queue (DLQ)
def load_dlq():
    dlq_dicts = load_json_file(DLQ_FILE)
    return [Job(**j) for j in dlq_dicts]

def add_to_dlq(job: Job, reason=""):
    # attach reason and timestamp
    job_copy = Job(**job.__dict__)
    job_copy.reason = reason
    job_copy.moved_at = datetime.utcnow().isoformat()
    dlq = load_dlq()
    dlq.append(job_copy)
    write_json_file(DLQ_FILE, dlq)

def persist_to_dlq(job: Job):
    """Alternative DLQ persistence without reason"""
    dlq = load_dlq()
    dlq.append(job)
    write_json_file(DLQ_FILE, dlq)
