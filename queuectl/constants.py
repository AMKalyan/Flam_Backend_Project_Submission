"""Constants and enums for QueueCTL"""

from enum import Enum

class JobState(Enum):
    """Enum for job states"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD = "dead"

# Default configuration values
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_BASE = 2
DEFAULT_WORKER_COUNT = 1

# File paths
STORAGE_DB_PATH = "queuectl.db"
CONFIG_FILE = "queuectl_config.json"
WORKER_PID_FILE = "workers.pid"

# Worker settings
WORKER_POLL_INTERVAL = 1  # seconds
JOB_TIMEOUT = 300  # 5 minutes
