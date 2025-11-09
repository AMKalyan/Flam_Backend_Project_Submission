"""Simple smoke test for QueueCTL (not a pytest test).

This script:
- cleans up DB/pid/config
- enqueues a job via the Python API
- starts a worker in a child process (uses queuectl.worker.start_worker)
- waits a few seconds, stops the worker, and prints completed jobs

Run:
    python tests/run_smoke.py

"""
import os
import time
import multiprocessing

from queuectl.job import Job
from queuectl.storage import Storage
from queuectl.worker import start_worker

FILES = ["queuectl.db", "workers.pid", "queuectl_config.json"]

time.sleep(5)
def main():
    for pth in FILES:
        try:
            if os.path.exists(pth):
                os.remove(pth)
        except Exception:
            pass

    storage = Storage()

    # Enqueue a quick job
    job = Job(job_id="smoke_test_job", command="echo smoke-test", max_retries=2)
    storage.add_job(job)
    print("Enqueued job:", job.id)

    # Start worker in new process
    p = multiprocessing.Process(target=start_worker, args=(1,))
    p.start()
    print("Started worker process, PID:", p.pid)

    # Wait for the worker to pick up and process the job
    time.sleep(8)

    # Terminate the worker process
    if p.is_alive():
        p.terminate()
        p.join(timeout=3)

    completed = storage.get_jobs_by_state('completed')
    print('Completed jobs:', [j.to_dict() for j in completed])

    failed = storage.get_jobs_by_state('dead')
    print('Dead jobs:', [j.to_dict() for j in failed])


if __name__ == '__main__':
    main()
