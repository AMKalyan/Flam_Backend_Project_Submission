import os
import time
import multiprocessing
from queuectl.job import Job
from queuectl.storage import Storage
from queuectl.worker import start_worker


def test_job_execution_roundtrip():
    # cleanup
    for f in ["queuectl.db", "workers.pid", "queuectl_config.json"]:
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception:
            pass

    storage = Storage()
    job = Job(job_id="it_test_job", command="echo it-test", max_retries=1)
    storage.add_job(job)

    p = multiprocessing.Process(target=start_worker, args=(1,))
    p.start()
    time.sleep(6)
    if p.is_alive():
        p.terminate()
        p.join(timeout=3)

    completed = storage.get_jobs_by_state('completed')
    dead = storage.get_jobs_by_state('dead')

    assert any(j.id == 'it_test_job' for j in completed)
    assert not any(j.id == 'it_test_job' for j in dead)
