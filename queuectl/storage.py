"""Storage layer using SQLite for persistent job storage"""

import sqlite3
import threading
import os
from .constants import STORAGE_DB_PATH, JobState
from .job import Job


class Storage:
    """Singleton storage manager using SQLite"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        # Always ensure DB schema exists. If the DB file was removed between runs, recreate schema.
        self.db_path = STORAGE_DB_PATH
        need_init = not os.path.exists(self.db_path)
        if not hasattr(self, 'initialized') or need_init:
            self.init_db()
            self.initialized = True

    def get_connection(self):
        """Get a new database connection"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Initialize database schema"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                command TEXT NOT NULL,
                state TEXT NOT NULL,
                attempts INTEGER DEFAULT 0,
                max_retries INTEGER DEFAULT 3,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                locked INTEGER DEFAULT 0
            )
        ''')
        conn.commit()
        # Ensure 'output' and 'last_return_code' columns exist
        cursor.execute("PRAGMA table_info(jobs)")
        cols = [r['name'] for r in cursor.fetchall()]
        if 'output' not in cols:
            try:
                cursor.execute('ALTER TABLE jobs ADD COLUMN output TEXT')
                conn.commit()
            except Exception:
                pass
        if 'last_return_code' not in cols:
            try:
                cursor.execute('ALTER TABLE jobs ADD COLUMN last_return_code INTEGER')
                conn.commit()
            except Exception:
                pass
        # Create attempts history table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS job_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                return_code INTEGER,
                output TEXT,
                created_at TEXT NOT NULL
            )
        ''')
        conn.commit()
        conn.close()

    def add_job(self, job):
        """Add a new job to storage"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                                INSERT INTO jobs (id, command, state, attempts, max_retries, created_at, updated_at, locked, output, last_return_code)
                                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            ''', (job.id, job.command, job.state, job.attempts, job.max_retries, 
                                    job.created_at, job.updated_at, job.output, job.last_return_code))
            conn.commit()
        except sqlite3.IntegrityError:
            raise ValueError(f"Job with id {job.id} already exists")
        finally:
            conn.close()

    def get_job(self, job_id):
        """Get a job by ID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM jobs WHERE id = ?', (job_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return Job.from_dict(dict(row))
        return None

    def update_job(self, job):
        """Update an existing job"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE jobs 
            SET command=?, state=?, attempts=?, max_retries=?, updated_at=?, output=?, last_return_code=?
            WHERE id=?
        ''', (job.command, job.state, job.attempts, job.max_retries, 
              job.updated_at, job.output, job.last_return_code, job.id))
        conn.commit()
        conn.close()

    def record_attempt(self, job_id, attempt_no, return_code, output, timestamp):
        """Record an attempt for a job"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO job_attempts (job_id, attempt, return_code, output, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (job_id, attempt_no, return_code, output, timestamp))
        conn.commit()
        conn.close()

    def get_attempts(self, job_id):
        """Return list of attempt records for a job"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT attempt, return_code, output, created_at FROM job_attempts WHERE job_id = ? ORDER BY id', (job_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def delete_job(self, job_id):
        """Delete a job from storage"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM jobs WHERE id = ?', (job_id,))
        conn.commit()
        conn.close()

    def get_jobs_by_state(self, state):
        """Get all jobs with a specific state"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM jobs WHERE state = ? ORDER BY created_at', (state,))
        rows = cursor.fetchall()
        conn.close()
        return [Job.from_dict(dict(row)) for row in rows]

    def get_all_jobs(self):
        """Get all jobs"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM jobs ORDER BY created_at DESC')
        rows = cursor.fetchall()
        conn.close()
        return [Job.from_dict(dict(row)) for row in rows]

    def acquire_lock(self, job_id):
        """Try to acquire lock on a job. Returns True if successful."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE jobs SET locked = 1 
            WHERE id = ? AND locked = 0
        ''', (job_id,))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    def release_lock(self, job_id):
        """Release lock on a job"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE jobs SET locked = 0 WHERE id = ?', (job_id,))
        conn.commit()
        conn.close()

    def get_job_counts(self):
        """Get count of jobs by state"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT state, COUNT(*) as count 
            FROM jobs 
            GROUP BY state
        ''')
        rows = cursor.fetchall()
        conn.close()
        return {row['state']: row['count'] for row in rows}

    def clear_all_locks(self):
        """Clear all job locks (useful for recovery)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE jobs SET locked = 0')
        conn.commit()
        conn.close()
