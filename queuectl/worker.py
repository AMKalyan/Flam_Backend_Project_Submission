"""Worker processes for job execution"""

import subprocess
import time
import signal
from datetime import datetime, UTC
import sys
import os
from multiprocessing import Process
from datetime import datetime
from .storage import Storage
from .constants import JobState, WORKER_PID_FILE, WORKER_POLL_INTERVAL, JOB_TIMEOUT, DEFAULT_MAX_RETRIES
from .config import Config


class Worker:
    """Worker process that executes jobs from the queue"""

    def __init__(self, worker_id):
        self.worker_id = worker_id
        self.storage = Storage()
        self.config = Config()
        self.running = True

        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGTERM, self.handle_shutdown)
        signal.signal(signal.SIGINT, self.handle_shutdown)

    def handle_shutdown(self, signum, frame):
        """Handle shutdown signals gracefully"""
        print(f"Worker {self.worker_id}: Received shutdown signal, finishing current job...")
        self.running = False

    def calculate_backoff(self, attempts):
        """Calculate exponential backoff delay"""
        backoff_base = self.config.get('backoff_base', 2)
        return backoff_base ** attempts

    def execute_command(self, command):
        """Execute shell command and return success status"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=JOB_TIMEOUT
            )
            # Attach output (stdout+stderr) to last executed result
            output = "".join([result.stdout or "", result.stderr or ""]) if hasattr(result, 'stdout') else None
            self._last_cmd_output = output
            self._last_cmd_returncode = result.returncode
            return result.returncode == 0
        except subprocess.TimeoutExpired:
            print(f"Worker {self.worker_id}: Command timed out after {JOB_TIMEOUT}s")
            self._last_cmd_output = None
            self._last_cmd_returncode = 1
            return False
        except Exception as e:
            print(f"Worker {self.worker_id}: Error executing command: {e}")
            self._last_cmd_output = None
            self._last_cmd_returncode = 1
            return False

    def process_job(self, job):
        """Process a single job"""
        print(f"Worker {self.worker_id}: Processing job {job.id} - '{job.command}'")

        # Update to processing state
        job.update_state(JobState.PROCESSING.value)
        self.storage.update_job(job)

        # Execute the command
        # Execute and handle result inside try/finally to ensure lock release
        try:
            success = self.execute_command(job.command)

            if success:
                # Job completed successfully
                job.update_state(JobState.COMPLETED.value)
                # Save output
                try:
                    job.output = getattr(self, '_last_cmd_output', None)
                except Exception:
                    job.output = None
                self.storage.update_job(job)
                print(f"Worker {self.worker_id}: Job {job.id} completed successfully")
                return

            # Job failed - increment attempts and decide next step
            job.increment_attempts()
            # Prefer per-job max_retries; fall back to global config
            max_retries = job.max_retries or self.config.get('max_retries', DEFAULT_MAX_RETRIES)

            # Record this attempt (store return code and output)
            try:
                self.storage.record_attempt(
                    job.id,
                    job.attempts,
                    getattr(self, '_last_cmd_returncode', None),
                    getattr(self, '_last_cmd_output', None),
                    datetime.now(UTC).isoformat() + 'Z'
                )
            except Exception:
                pass

            if job.attempts >= max_retries:
                # Move to DLQ - exhausted all retries
                job.update_state(JobState.DEAD.value)
                try:
                    job.output = getattr(self, '_last_cmd_output', None)
                except Exception:
                    job.output = None
                try:
                    job.last_return_code = getattr(self, '_last_cmd_returncode', None)
                except Exception:
                    job.last_return_code = None
                self.storage.update_job(job)
                print(f"Worker {self.worker_id}: Job {job.id} moved to DLQ after {job.attempts} attempts")
            else:
                # Schedule for retry with backoff
                job.update_state(JobState.FAILED.value)
                try:
                    job.output = getattr(self, '_last_cmd_output', None)
                except Exception:
                    job.output = None
                try:
                    job.last_return_code = getattr(self, '_last_cmd_returncode', None)
                except Exception:
                    job.last_return_code = None
                self.storage.update_job(job)
                backoff_delay = self.calculate_backoff(job.attempts)
                print(f"Worker {self.worker_id}: Job {job.id} failed (attempt {job.attempts}/{max_retries}), will retry after {backoff_delay}s")

        finally:
            # Always release lock on job (no-op if not locked)
            try:
                self.storage.release_lock(job.id)
            except Exception:
                pass

    def check_failed_jobs_for_retry(self):
        """Check failed jobs and mark them as pending if backoff period elapsed"""
        failed_jobs = self.storage.get_jobs_by_state(JobState.FAILED.value)

        for job in failed_jobs:
            backoff_delay = self.calculate_backoff(job.attempts)
            updated_time = datetime.fromisoformat(job.updated_at.replace('Z', ''))
            elapsed = (datetime.now(UTC) - updated_time).total_seconds()

            if elapsed >= backoff_delay:
                # Backoff period has elapsed, move back to pending
                job.update_state(JobState.PENDING.value)
                self.storage.update_job(job)
                print(f"Worker {self.worker_id}: Job {job.id} ready for retry")

    def run(self):
        """Main worker loop"""
        print(f"Worker {self.worker_id}: Started (PID: {os.getpid()})")

        while self.running:
            try:
                # Check for failed jobs that need retry
                self.check_failed_jobs_for_retry()

                # Get pending jobs
                pending_jobs = self.storage.get_jobs_by_state(JobState.PENDING.value)

                # Process available jobs
                job_processed = False
                for job in pending_jobs:
                    if not self.running:
                        break

                    # Try to acquire lock on job
                    if self.storage.acquire_lock(job.id):
                        # Refresh job data after acquiring lock
                        job = self.storage.get_job(job.id)
                        if job and job.state == JobState.PENDING.value:
                            self.process_job(job)
                            job_processed = True
                            break  # Process one job at a time

                # Sleep before next iteration (shorter if job was processed)
                time.sleep(0.5 if job_processed else WORKER_POLL_INTERVAL)

            except Exception as e:
                print(f"Worker {self.worker_id}: Error in main loop: {e}")
                time.sleep(WORKER_POLL_INTERVAL)

        print(f"Worker {self.worker_id}: Shut down gracefully")


def start_worker(worker_id):
    """Start a single worker process (target function for multiprocessing)"""
    worker = Worker(worker_id)
    worker.run()


class WorkerManager:
    """Manages multiple worker processes"""

    @staticmethod
    def start_workers(count):
        """Start multiple worker processes"""
        processes = []
        for i in range(count):
            # Use the canonical start_worker function which creates a Worker and runs it.
            p = Process(target=start_worker, args=(i+1,))
            p.start()
            processes.append(p)

        # Save PIDs to file
        pids = [p.pid for p in processes]
        with open(WORKER_PID_FILE, 'w') as f:
            f.write(','.join(map(str, pids)))

        print(f"Started {count} worker(s) with PIDs: {pids}")
        return processes

    @staticmethod
    def stop_workers():
        """Stop all running workers"""
        if not os.path.exists(WORKER_PID_FILE):
            print("No workers running (PID file not found)")
            return

        with open(WORKER_PID_FILE, 'r') as f:
            pids_str = f.read().strip()
            if not pids_str:
                print("No workers running (PID file empty)")
                os.remove(WORKER_PID_FILE)
                return
            pids = pids_str.split(',')

        stopped_count = 0
        for pid_str in pids:
            try:
                pid = int(pid_str)
                os.kill(pid, signal.SIGTERM)
                print(f"Sent shutdown signal to worker (PID: {pid})")
                stopped_count += 1
            except ProcessLookupError:
                print(f"Worker (PID: {pid}) not found (already stopped)")
            except Exception as e:
                print(f"Error stopping worker (PID: {pid}): {e}")

        # Remove PID file
        try:
            os.remove(WORKER_PID_FILE)
            print(f"Stopped {stopped_count} worker(s)")
        except OSError:
            pass

    @staticmethod
    def get_active_workers():
        """Get list of active worker PIDs"""
        if not os.path.exists(WORKER_PID_FILE):
            return []

        with open(WORKER_PID_FILE, 'r') as f:
            pids_str = f.read().strip()
            if not pids_str:
                return []
            pids = pids_str.split(',')

        active_pids = []
        for pid_str in pids:
            try:
                pid = int(pid_str)
                # On Unix, os.kill(pid, 0) checks existence. Wrap broadly for cross-platform.
                try:
                    os.kill(pid, 0)
                    active_pids.append(pid)
                except Exception:
                    # Process does not exist or cannot be signalled — ignore
                    pass
            except ValueError:
                pass

        return active_pids
