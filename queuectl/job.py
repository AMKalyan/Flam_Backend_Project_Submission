"""Job model and related utilities"""

import uuid
from datetime import datetime, UTC
from .constants import JobState


class Job:
    """Represents a background job in the queue"""

    def __init__(self, job_id=None, command="", state=JobState.PENDING.value, 
                 attempts=0, max_retries=3, created_at=None, updated_at=None):
        self.id = job_id or str(uuid.uuid4())
        self.command = command
        self.state = state
        self.output = None
        self.last_return_code = None
        self.attempts = attempts
        self.max_retries = max_retries
        self.created_at = created_at or self._get_current_timestamp()
        self.updated_at = updated_at or self._get_current_timestamp()

    @staticmethod
    def _get_current_timestamp():
        """Get current timestamp in ISO format"""
        return datetime.now(UTC).isoformat() + 'Z'

    def to_dict(self):
        """Convert job to dictionary"""
        return {
            'id': self.id,
            'command': self.command,
            'state': self.state,
            'attempts': self.attempts,
            'max_retries': self.max_retries,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'output': self.output,
            'last_return_code': self.last_return_code
        }

    @classmethod
    def from_dict(cls, data):
        """Create job from dictionary"""
        return cls(
            job_id=data.get('id'),
            command=data.get('command'),
            state=data.get('state'),
            attempts=data.get('attempts', 0),
            max_retries=data.get('max_retries', 3),
            created_at=data.get('created_at'),
            updated_at=data.get('updated_at')
        )

    def update_state(self, new_state):
        """Update job state and timestamp"""
        self.state = new_state
        self.updated_at = self._get_current_timestamp()

    def increment_attempts(self):
        """Increment attempt counter and update timestamp"""
        self.attempts += 1
        self.updated_at = self._get_current_timestamp()

    def __repr__(self):
        return f"Job(id={self.id}, command={self.command[:20]}..., state={self.state}, attempts={self.attempts})"
