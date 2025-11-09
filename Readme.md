# QueueCTL - Background Job Queue System


A CLI-based background job queue system with worker processes, exponential backoff retry mechanisms, and Dead Letter Queue support.

## Table of Contents

- [Features](#-features)
- [Architecture](#-architecture)
- [Installation](#-installation)
- [Quick Start](#-quick-start)
- [Usage Guide](#-usage-guide)
- [Configuration](#-configuration)
- [Testing](#-testing)
- [Project Structure](#-project-structure)
- [Design Decisions](#-design-decisions)
- [Demo Video](#-demo-video)

## Features

- **CLI-based Interface** - Complete command-line control for all operations
- **Multiple Workers** - Support for concurrent worker processes with job locking
- **Exponential Backoff** - Automatic retry with configurable exponential backoff (delay = base^attempts)
- **Dead Letter Queue (DLQ)** - Failed jobs are moved to DLQ after exhausting retries
- **Persistent Storage** - SQLite-based storage ensures jobs survive restarts
- **Job Locking** - Prevents duplicate processing across multiple workers
- **Graceful Shutdown** - Workers complete current jobs before terminating
- **Configurable** - Persistent configuration for retries and backoff settings
- **State Management** - Complete job lifecycle tracking (pending → processing → completed/failed/dead)

## Architecture

### Job Lifecycle

```
┌─────────┐
│ PENDING │ ◄──┐
└────┬────┘    │
     │         │ (retry after backoff)
     ▼         │
┌────────────┐ │
│ PROCESSING │ │
└─────┬──────┘ │
      │        │
      ├────────┼─────► COMPLETED ✓
      │        │
      └────────┼─────► FAILED (attempts < max_retries)
               │
               └─────► DEAD (moved to DLQ) ✗
```

### Components

1. **Storage Layer** (`storage.py`)
   - SQLite database for persistent job storage
   - Job locking mechanism to prevent duplicate processing
   - ACID transactions for data integrity

2. **Worker Manager** (`worker.py`)
   - Multi-process worker architecture
   - Graceful shutdown with signal handling
   - Exponential backoff retry logic
   - Job execution with timeout protection

3. **Job Model** (`job.py`)
   - Job specification with required fields
   - State transitions and attempt tracking
   - Timestamp management

4. **CLI Interface** (`cli.py`)
   - Complete command-line interface using Click
   - Job management commands
   - Worker control commands
   - Configuration management

5. **Configuration** (`config.py`)
   - Persistent JSON-based configuration
   - Runtime configurable retry and backoff settings

## Installation

### Prerequisites

- Python 3.7 or higher
- pip (Python package manager)

### Steps

1. **Clone the repository:**

```bash
git clone https://github.com/yourusername/queuectl.git
cd queuectl
```

2. **Create a virtual environment (recommended):**

```bash
python -m venv venv
source venv\Scripts\activate  # On MacOS and Linux: venv/bin/activate
```

3. **Install the package:**

```bash
pip install -e .
```

This installs `queuectl` in development mode, making the CLI command available system-wide.

4. **Verify installation:**

```bash
queuectl --help
```

## Quick Start

### 1. Enqueue a Job

There are two ways to add jobs to the queue:

#### Method 1: Simple Command-Line Options (Recommended)
```powershell
# Basic usage (ID will be auto-generated)
queuectl enqueue --cmd "echo Hello World"

# With custom job ID and retries
queuectl enqueue --id job1 --cmd "touch AMK.txt" --retries 5  #Creates a text file.
```

#### Method 2: JSON Format (Advanced)
For PowerShell:
```powershell
# Basic JSON format (wrap in single quotes)
queuectl enqueue '{"id":"job1","command":"echo Hello World"}'

# Complex command with arguments
queuectl enqueue '{"id":"job2","command":"python script.py --arg \"some value\"","max_retries":5}'
```

For Bash/Unix shells:
```bash
queuectl enqueue '{"id":"job1","command":"echo Hello World"}'
```

Important Tips:
- Method 1 (--cmd) is simpler and less error-prone
- For JSON format, always use single quotes (') to wrap the entire JSON string
- The --id parameter is optional; a unique ID will be generated if not provided
- Use --retries or max_retries to override the default retry count (default: 3)

### 2. Start Workers

```bash
queuectl worker start --count 2
```

### 3. Check Status

```bash
queuectl status
```

### 4. View Jobs

```bash
queuectl list
queuectl list --state completed
```

### 5. Stop Workers

```bash
queuectl worker stop
```

## Usage Guide

### Job Management

#### Enqueue a Job

There are two methods to add jobs to the queue:

##### Method 1: Simple Command-Line Options
```powershell
# Basic job with auto-generated ID
queuectl enqueue --cmd "echo Hello World"

# Specify custom job ID
queuectl enqueue --id job1 --cmd "python script.py"

# With custom retry count
queuectl enqueue --id job2 --cmd "run_task.sh" --retries 5
```

##### Method 2: JSON Format
```powershell
# Basic job
queuectl enqueue '{"id":"job1","command":"sleep 2"}'

# Job with custom max retries
queuectl enqueue '{"id":"job2","command":"python script.py","max_retries":5}'

# Auto-generated ID (if not provided)
queuectl enqueue '{"command":"ls -la"}'
```

**Job Specification Fields:**
- `id` (optional): Unique identifier (auto-generated if not provided)
- `command` (required): Shell command to execute
- `max_retries` (optional): Maximum retry attempts (default: 3)

#### List Jobs

```bash
# List all jobs
queuectl list

# Filter by state
queuectl list --state pending
queuectl list --state completed
queuectl list --state failed
queuectl list --state dead

# Limit results
queuectl list --limit 10
```

#### Show Job Details

```bash
queuectl show job1
```

Output includes:
- Job ID and command
- Current state
- Attempt count
- Creation and update timestamps

### Worker Management

#### Start Workers

```bash
# Start one worker
queuectl worker start

# Start multiple workers
queuectl worker start --count 5
```

Workers run as separate processes and poll the queue for pending jobs.

#### Stop Workers

```bash
queuectl worker stop
```

Workers receive SIGTERM and complete their current job before shutting down gracefully.

#### Check Worker Status

```bash
queuectl worker status
```

Shows active worker PIDs.

### System Status

View overall system status including job counts and active workers:

```bash
queuectl status
```

Example output:
```
==================================================
  QueueCTL Status
==================================================

Active Workers: 2
  PIDs: 12345, 12346

Job States:
  ● Pending         5
  ● Processing      2
  ● Completed      45
  ○ Failed          0
  ● Dead            3

  Total Jobs: 55
==================================================
```

### Dead Letter Queue (DLQ)

Jobs that fail after exhausting all retry attempts are moved to the DLQ.

#### List DLQ Jobs

```bash
queuectl dlq list
```

#### Retry a DLQ Job

Reset attempts and move job back to pending:

```bash
queuectl dlq retry job1
```

#### Clear DLQ

Delete all jobs from DLQ:

```bash
queuectl dlq clear
```

### Configuration

Configuration is stored in `queuectl_config.json` and persists across restarts.

#### View Configuration

```bash
# View all settings
queuectl config get

# View specific setting
queuectl config get max-retries
```

#### Set Configuration

```bash
# Set max retries (applies to new jobs)
queuectl config set max-retries 5

# Set backoff base for exponential backoff
queuectl config set backoff-base 3
```

**Backoff Formula:** `delay = backoff_base ^ attempts`

Examples:
- Base=2: 1s, 2s, 4s, 8s, 16s...
- Base=3: 1s, 3s, 9s, 27s, 81s...

#### Reset Configuration

```bash
queuectl config reset
```

## Configuration

### Default Settings

| Setting | Default | Description |
|---------|---------|-------------|
| `max_retries` | 3 | Maximum retry attempts before moving to DLQ |
| `backoff_base` | 2 | Base for exponential backoff calculation |


## Testing

### Manual Testing

Run through all features:

```bash
# Clean slate
rm -f queuectl.db workers.pid queuectl_config.json

# Test 1: Basic job completion
queuectl enqueue '{"id":"test1","command":"echo Test 1"}'
queuectl worker start
sleep 3
queuectl list --state completed
queuectl worker stop

# Test 2: Failed job with retry and DLQ
queuectl config set max-retries 2
queuectl enqueue '{"id":"test2","command":"exit 1"}'
queuectl worker start
sleep 10  # Wait for retries (2^0 + 2^1 + 2^2 = 7s + processing)
queuectl dlq list
queuectl worker stop

# Test 3: Multiple workers
for i in {1..5}; do
  queuectl enqueue "{\"id\":\"job$i\",\"command\":\"sleep 1\"}"
done
queuectl worker start --count 3
queuectl status
sleep 5
queuectl worker stop

# Test 4: Job locking (no duplicate processing)
queuectl enqueue '{"id":"test4","command":"sleep 5"}'
queuectl worker start --count 3
# All 3 workers should recognize the job is locked
sleep 7
queuectl worker stop

# Test 5: Persistence after restart
queuectl enqueue '{"id":"test5","command":"echo Persistent"}'
queuectl list --state pending
# Restart (simulate by just querying again)
queuectl list --state pending  # Job should still be there
```

### Automated Test Script

Create `tests/test_queuectl.sh`:

```bash
#!/bin/bash

echo "=== QueueCTL Test Suite ==="

# Clean up
rm -f queuectl.db workers.pid queuectl_config.json

# Test 1: Enqueue and complete
echo "Test 1: Basic job..."
queuectl enqueue '{"id":"t1","command":"echo test"}'
queuectl worker start
sleep 2
queuectl worker stop
COUNT=$(queuectl list --state completed | grep -c "t1")
if [ $COUNT -eq 1 ]; then echo "✓ Test 1 passed"; else echo "✗ Test 1 failed"; fi

# Test 2: DLQ
echo "Test 2: DLQ..."
queuectl config set max-retries 1
queuectl enqueue '{"id":"t2","command":"exit 1"}'
queuectl worker start
sleep 5
queuectl worker stop
COUNT=$(queuectl dlq list | grep -c "t2")
if [ $COUNT -eq 1 ]; then echo "✓ Test 2 passed"; else echo "✗ Test 2 failed"; fi

echo "=== Tests Complete ==="
```

### Expected Test Results

All 5 test scenarios from the project requirements should pass:

1. **Basic job completes successfully**
2. **Failed job retries with backoff and moves to DLQ**
3. **Multiple workers process jobs without overlap** (via locking)
4. **Workers shut down gracefully on SIGTERM**
5. **Job data survives restart** (SQLite persistence)

## Project Structure

```
queuectl/
├── queuectl/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── constants.py
│   ├── job.py
│   ├── storage.py
│   └── worker.py
├── tests/
│   └── test_queuectl.sh
├── .gitignore
├── README.md
├── requirements.txt
└── setup.py
```

## Assumptions & Trade-offs

### 1. SQLite for Storage
**Why:** Built-in, no external dependencies, ACID compliance, perfect for moderate workloads.
**Trade-off:** Not suitable for distributed systems (single-file limitation).

### 2. Multiprocessing over Threading
**Why:** True parallelism, isolated memory spaces, better for CPU-bound tasks.
**Trade-off:** Higher memory overhead compared to threads.

### 3. Polling Mechanism
**Why:** Simple implementation, no complex event system needed.
**Trade-off:** 1-second delay between job pickup (configurable in code).

### 4. File-based PID Management
**Why:** Simple worker tracking, standard Unix approach.
**Trade-off:** Manual cleanup needed if process crashes unexpectedly.

### 5. Exponential Backoff
**Why:** Reduces load on failing systems, industry-standard retry pattern.
**Configuration:** Tunable base (default=2) allows customization.

### 6. Job Locking
**Why:** Prevents race conditions with multiple workers.
**Implementation:** Database-level UPDATE with WHERE locked=0 ensures atomicity.

### 7. Graceful Shutdown
**Why:** Prevents job interruption and data loss.
**Implementation:** Signal handlers (SIGTERM/SIGINT) set running flag to False.

## Pictures and Demo Video

![alt text](image.png)
![alt text](image-1.png)
![alt text](image-2.png)
![alt text](image-3.png)

Video Link:

(https://drive.google.com/file/d/1N3JFhEBjcmlmNZB8X6CSknLg3QOtV3ex/view?usp=sharing)

The demo video demonstrates:
- Job enqueuing and worker startup
- Multiple workers processing jobs in parallel
- Failed job retry with visible backoff delays
- DLQ operations (list, retry, clear)
- Graceful worker shutdown
- Persistence across restarts
- Configuration management


## License

This project is licensed under the MIT License.

## Author

Abburu Mokshyagna Kalyan - mokshkalyan@gmail.com

## Acknowledgments
- Inspired by production job queue systems like Celery, RQ, and BullMQ

---