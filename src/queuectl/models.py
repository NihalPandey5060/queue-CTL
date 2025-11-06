from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

def now_utc_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

class Job(BaseModel):
    id: str
    command: str
    state: str = "pending"        # pending | processing | completed | failed | dead
    attempts: int = 0
    max_retries: int = 3
    created_at: str = Field(default_factory=now_utc_iso)
    updated_at: str = Field(default_factory=now_utc_iso)
    next_run_at: Optional[str] = None  # ISO UTC string or None

    def mark_state(self, new_state: str):
        self.state = new_state
        self.updated_at = now_utc_iso()

    def increment_attempts(self):
        self.attempts += 1
        self.updated_at = now_utc_iso()

    def schedule_backoff(self, base: int = 2):
        """Set next_run_at using exponential backoff: base ** attempts seconds"""
        delay = base ** max(1, self.attempts)  # at least base**1 after first failure
        next_time = datetime.utcnow() + timedelta(seconds=delay)
        self.next_run_at = next_time.replace(microsecond=0).isoformat() + "Z"
        self.updated_at = now_utc_iso()

    def clear_next_run(self):
        self.next_run_at = None
        self.updated_at = now_utc_iso()

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()
