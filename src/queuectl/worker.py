# src/queuectl/worker.py
import subprocess
from datetime import datetime, timedelta
from .storage import load_json_file, write_json_file, QUEUE_FILE

def run_worker():
    jobs = load_json_file(QUEUE_FILE)

    if not jobs:
        print("Queue empty, nothing to run")
        return

    for job in jobs:
        if job['state'] != 'pending':
            continue

        job['state'] = 'processing'
        job['attempts'] += 1
        print(f"--> executing {job['id']} : {job['command']}")

        try:
            subprocess.run(job['command'], shell=True, check=True)
            job['state'] = 'completed'
            print(f"[ OK ] {job['id']} completed")
        except subprocess.CalledProcessError:
            if job['attempts'] < job['max_retries']:
                job['state'] = 'failed'
                job['next_run_at'] = (datetime.utcnow() + timedelta(seconds=10)).isoformat() + "Z"
                print(f"[FAIL] {job['id']} failed (attempts={job['attempts']})")
            else:
                job['state'] = 'dead'
                print(f"[DEAD] {job['id']} permanently failed")

        job['updated_at'] = datetime.utcnow().isoformat() + "Z"

    write_json_file(QUEUE_FILE, jobs)
    print("worker finished processing pending jobs")
