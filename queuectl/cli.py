"""Command-line interface for QueueCTL"""

import click
import json
import sys
from .job import Job
from .storage import Storage
from .worker import WorkerManager
from .config import Config
from .constants import JobState


@click.group()
def cli():
    """QueueCTL - Background Job Queue System

    A production-grade CLI-based job queue with worker processes,
    retry mechanisms, and Dead Letter Queue support.
    """
    pass


@cli.command()
@click.argument('job_data', required=False)
@click.option('--file', 'job_file', type=click.Path(exists=True), help='Path to a JSON file containing the job spec')
@click.option('--stdin', 'use_stdin', is_flag=True, help='Read JOB_SPEC JSON from stdin')
@click.option('--id', help='Job ID (auto-generated if not provided)')
@click.option('--cmd', '--command', 'command', help='Command to run')
@click.option('--retries', 'max_retries', type=int, help='Maximum number of retries (default: 3)')
def enqueue(job_data, job_file, use_stdin, id, command, max_retries):
    """Add a new job to the queue.

    There are two ways to add jobs:

    1. Simple command-line options:
        queuectl enqueue --cmd "echo Hello"
        queuectl enqueue --id job1 --cmd "python script.py" --retries 5

    2. JSON format (advanced):
        queuectl enqueue '{"id":"job1","command":"sleep 2"}'
    """
    try:
        # Load job JSON from file if provided, otherwise from the job_data argument
        # Check if using simple command-line options
        if command:
            data = {"command": command}
            if id:
                data["id"] = id
            if max_retries is not None:
                data["max_retries"] = max_retries
        else:
            
            if use_stdin:
                raw = sys.stdin.read()
                data = json.loads(raw)
            elif job_file:
                with open(job_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            else:
                if not job_data:
                    click.echo("✗ Error: Please provide either --cmd or a JSON job specification", err=True)
                    click.echo("\nSimple usage:", err=True)
                    click.echo("  queuectl enqueue --cmd \"echo Hello\"", err=True)
                    click.echo("  queuectl enqueue --id job1 --cmd \"python script.py\" --retries 5", err=True)
                    click.echo("\nAdvanced JSON usage:", err=True)
                    click.echo("  queuectl enqueue '{\"id\":\"job1\",\"command\":\"echo Hello\"}'", err=True)
                    sys.exit(1)
                try:
                    data = json.loads(job_data)
                except json.JSONDecodeError as e:
                    click.echo("✗ Error: Invalid JSON format. Try using the simpler --cmd option instead:", err=True)
                    click.echo("  queuectl enqueue --cmd \"echo Hello\"", err=True)
                    click.echo("  queuectl enqueue --id job1 --cmd \"python script.py\" --retries 5", err=True)
                    sys.exit(1)

        # Validate required fields
        if 'command' not in data:
            click.echo("✗ Error: 'command' field is required", err=True)
            sys.exit(1)

        config = Config()

        # Create job
        job = Job(
            job_id=data.get('id'),
            command=data.get('command'),
            max_retries=data.get('max_retries', config.get('max_retries', 3))
        )

        # Add to storage
        storage = Storage()
        storage.add_job(job)

        click.echo(f"✓ Job {job.id} enqueued successfully")
        click.echo(f"  Command: {job.command}")
        click.echo(f"  Max Retries: {job.max_retries}")

    except json.JSONDecodeError as e:
        click.echo(f"✗ Error: Invalid JSON format - {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.group()
def worker():
    """Manage worker processes.

    Workers are background processes that execute jobs from the queue.
    Multiple workers can run concurrently to process jobs in parallel.
    """
    pass


@worker.command('start')
@click.option('--count', default=1, type=int, help='Number of workers to start (default: 1)')
def worker_start(count):
    """Start worker processes.

    Examples:

        queuectl worker start

        queuectl worker start --count 3
    """
    if count < 1:
        click.echo("✗ Error: Worker count must be at least 1", err=True)
        sys.exit(1)

    if count > 10:
        click.echo("✗ Warning: Starting more than 10 workers may impact performance", err=True)

    try:
        # Check if workers are already running
        active = WorkerManager.get_active_workers()
        if active:
            click.echo(f"✗ Warning: {len(active)} worker(s) already running with PIDs: {active}", err=True)
            click.echo("  Stop existing workers first with: queuectl worker stop")
            sys.exit(1)

        WorkerManager.start_workers(count)
        click.echo("✓ Workers started successfully")
        click.echo("  Use 'queuectl worker stop' to stop them")

    except Exception as e:
        click.echo(f"✗ Error starting workers: {e}", err=True)
        sys.exit(1)


@worker.command('stop')
def worker_stop():
    """Stop all running workers.

    Workers will finish their current job before shutting down.

    Example:

        queuectl worker stop
    """
    try:
        WorkerManager.stop_workers()
    except Exception as e:
        click.echo(f"✗ Error stopping workers: {e}", err=True)
        sys.exit(1)


@worker.command('status')
def worker_status():
    """Show status of worker processes.

    Example:

        queuectl worker status
    """
    try:
        active_pids = WorkerManager.get_active_workers()

        if not active_pids:
            click.echo("No workers currently running")
        else:
            click.echo(f"\n{len(active_pids)} worker(s) running:")
            for pid in active_pids:
                click.echo(f"  • Worker PID: {pid}")
            click.echo()
    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.command()
def status():
    """Show summary of all job states and active workers.

    Example:

        queuectl status
    """
    try:
        storage = Storage()
        counts = storage.get_job_counts()
        active_pids = WorkerManager.get_active_workers()

        click.echo("\n" + "="*50)
        click.echo("  QueueCTL Status")
        click.echo("="*50)

        # Worker status
        click.echo(f"\nActive Workers: {len(active_pids)}")
        if active_pids:
            click.echo(f"  PIDs: {', '.join(map(str, active_pids))}")

        # Job counts
        click.echo("\nJob States:")
        total = 0
        for state in JobState:
            count = counts.get(state.value, 0)
            total += count
            icon = "●" if count > 0 else "○"
            click.echo(f"  {icon} {state.value.capitalize():<12} {count:>4}")

        click.echo(f"\n  Total Jobs: {total}")
        click.echo("="*50 + "\n")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.command('list')
@click.option('--state', type=click.Choice(['pending', 'processing', 'completed', 'failed', 'dead']), 
              help='Filter by job state')
@click.option('--limit', type=int, help='Limit number of results')
def list_jobs(state, limit):
    """List jobs, optionally filtered by state.

    Examples:

        queuectl list

        queuectl list --state pending

        queuectl list --state completed --limit 10
    """
    try:
        storage = Storage()

        if state:
            jobs = storage.get_jobs_by_state(state)
        else:
            jobs = storage.get_all_jobs()

        if limit:
            jobs = jobs[:limit]

        if not jobs:
            click.echo("No jobs found")
            return

        # Print header
        click.echo(f"\n{'ID':<38} {'Command':<35} {'State':<12} {'Attempts'}")
        click.echo("-" * 100)

        # Print jobs
        for job in jobs:
            command = job.command[:32] + "..." if len(job.command) > 35 else job.command
            attempts = f"{job.attempts}/{job.max_retries}"
            click.echo(f"{job.id:<38} {command:<35} {job.state:<12} {attempts}")

        click.echo(f"\nTotal: {len(jobs)} job(s)\n")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.command('show')
@click.argument('job_id')
def show_job(job_id):
    """Show detailed information about a specific job.

    Example:

        queuectl show job1
    """
    try:
        storage = Storage()
        job = storage.get_job(job_id)

        if not job:
            click.echo(f"✗ Job '{job_id}' not found", err=True)
            sys.exit(1)

        click.echo("\n" + "="*50)
        click.echo(f"  Job: {job.id}")
        click.echo("="*50)
        click.echo(f"\nCommand:      {job.command}")
        click.echo(f"State:        {job.state}")
        click.echo(f"Attempts:     {job.attempts}/{job.max_retries}")
        click.echo(f"Created:      {job.created_at}")
        click.echo(f"Updated:      {job.updated_at}")
        click.echo("="*50 + "\n")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.group()
def dlq():
    """Manage Dead Letter Queue.

    The DLQ contains jobs that have permanently failed after
    exhausting all retry attempts.
    """
    pass


@dlq.command('list')
def dlq_list():
    """List all jobs in Dead Letter Queue.

    Example:

        queuectl dlq list
    """
    try:
        storage = Storage()
        jobs = storage.get_jobs_by_state(JobState.DEAD.value)

        if not jobs:
            click.echo("✓ Dead Letter Queue is empty")
            return

        click.echo(f"\n{'ID':<38} {'Command':<35} {'Attempts'}")
        click.echo("-" * 88)

        for job in jobs:
            command = job.command[:32] + "..." if len(job.command) > 35 else job.command
            click.echo(f"{job.id:<38} {command:<35} {job.attempts}")

        click.echo(f"\nTotal: {len(jobs)} job(s) in DLQ\n")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@dlq.command('retry')
@click.argument('job_id')
def dlq_retry(job_id):
    """Retry a job from Dead Letter Queue.

    This resets the job's attempt counter and moves it back to pending state.

    Example:

        queuectl dlq retry job1
    """
    try:
        storage = Storage()
        job = storage.get_job(job_id)

        if not job:
            click.echo(f"✗ Job '{job_id}' not found", err=True)
            sys.exit(1)

        if job.state != JobState.DEAD.value:
            click.echo(f"✗ Job '{job_id}' is not in DLQ (current state: {job.state})", err=True)
            sys.exit(1)

        # Reset and move back to pending
        job.update_state(JobState.PENDING.value)
        job.attempts = 0
        storage.update_job(job)

        click.echo(f"✓ Job {job_id} moved back to queue")
        click.echo(f"  Attempts reset to 0")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@dlq.command('clear')
@click.confirmation_option(prompt='Are you sure you want to delete all DLQ jobs?')
def dlq_clear():
    """Delete all jobs from Dead Letter Queue.

    Example:

        queuectl dlq clear
    """
    try:
        storage = Storage()
        jobs = storage.get_jobs_by_state(JobState.DEAD.value)

        count = len(jobs)
        for job in jobs:
            storage.delete_job(job.id)

        click.echo(f"✓ Deleted {count} job(s) from DLQ")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@cli.group()
def config():
    """Manage configuration settings.

    Configuration is persisted across restarts.
    """
    pass


@config.command('set')
@click.argument('key')
@click.argument('value')
def config_set(key, value):
    """Set a configuration value.

    Examples:

        queuectl config set max-retries 5

        queuectl config set backoff-base 3
    """
    try:
        cfg = Config()

        # Convert value to appropriate type
        if value.isdigit():
            value = int(value)
        elif value.replace('.', '', 1).isdigit():
            value = float(value)
        elif value.lower() in ('true', 'false'):
            value = value.lower() == 'true'

        # Normalize key (replace hyphens with underscores)
        key = key.replace('-', '_')

        cfg.set(key, value)
        click.echo(f"✓ Configuration updated: {key} = {value}")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@config.command('get')
@click.argument('key', required=False)
def config_get(key):
    """Get configuration value(s).

    Examples:

        queuectl config get

        queuectl config get max-retries
    """
    try:
        cfg = Config()

        if key:
            key = key.replace('-', '_')
            value = cfg.get(key)
            if value is None:
                click.echo(f"✗ Configuration key '{key}' not found", err=True)
                sys.exit(1)
            click.echo(f"{key}: {value}")
        else:
            click.echo("\nCurrent Configuration:")
            click.echo("-" * 40)
            for k, v in cfg.config.items():
                click.echo(f"  {k:<20} {v}")
            click.echo()

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


@config.command('reset')
@click.confirmation_option(prompt='Are you sure you want to reset configuration to defaults?')
def config_reset():
    """Reset configuration to default values.

    Example:

        queuectl config reset
    """
    try:
        cfg = Config()
        cfg.reset()
        click.echo("✓ Configuration reset to defaults")

    except Exception as e:
        click.echo(f"✗ Error: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    cli()
