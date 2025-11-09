import os
import time
import multiprocessing
from queuectl.job import Job
from queuectl.storage import Storage
from queuectl.worker import start_worker


def test_failed_job_moves_to_dlq():
    # cleanup
    for f in ["queuectl.db", "workers.pid", "queuectl_config.json"]:
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception:
            pass

    storage = Storage()
    # A command that returns non-zero. 'exit 1' works in shell (cmd/powershell should return code 1)
    job = Job(job_id="dlq_test_job", command="exit 1", max_retries=1)
    storage.add_job(job)

    p = multiprocessing.Process(target=start_worker, args=(1,))
    p.start()
    time.sleep(6)
    if p.is_alive():
        p.terminate()
        p.join(timeout=3)

    dead = storage.get_jobs_by_state('dead')
    assert any(j.id == 'dlq_test_job' for j in dead)

    # Also verify attempt history recorded
    attempts = storage.get_attempts('dlq_test_job')
    assert len(attempts) >= 1
