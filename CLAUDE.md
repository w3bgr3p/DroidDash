# DroidDash Project Specification

## Project Overview

**DroidDash** - Web-based dashboard for managing Android devices via ADB. Allows running Python scripts on multiple devices, scheduling automated tasks, and monitoring execution in real-time.

**Tech Stack**: Python 3.11+, FastAPI, APScheduler, vanilla JavaScript frontend

---

## Project Structure

```
DroidDash/
├── main.py                    # FastAPI entry point, all HTTP endpoints
├── run.py                     # Convenience launcher (auto port selection, browser open)
├── backend/                   # Business logic modules
│   ├── config.py              # Load scripts from .env (SCRIPT_* variables)
│   ├── devices.py             # ADB device info (battery, IP, model, etc)
│   ├── jobs.py                # Async subprocess execution, job management
│   ├── scheduler.py           # APScheduler integration, cron-like task execution
│   └── logger.py              # Centralized logging (console + logs/app.log)
├── wwwroot/                   # Frontend (vanilla JS, no build step)
│   ├── index.html             # Main dashboard UI
│   ├── gdash.js               # All frontend logic
│   └── colors_and_type.css    # Styles
├── .env                       # Config: SCRIPT_name=path/to/script.py
├── schedules.json             # Persistent schedules (created by scheduler)
└── logs/app.log               # Application logs
```

---

## How It Works

### 1. Backend Architecture

**Entry Point (`main.py`)**:
- FastAPI application with lifespan management
- Starts scheduler on startup
- Serves static files from `wwwroot/`
- All endpoints defined here

**Config (`backend/config.py`)**:
- Loads `.env` file
- Extracts `SCRIPT_*` variables → dict of available scripts
- Manages `schedules.json` persistence

**Devices (`backend/devices.py`)**:
- Executes `adb devices -l` to list connected devices
- Fetches detailed info: battery, temperature, IP, Android version, model
- Used by scheduler to find free devices

**Jobs (`backend/jobs.py`)**:
- `Job` class: manages subprocess execution
- Runs scripts via `asyncio.create_subprocess_exec` with:
  - `python -u script.py <device_serial> ...`
  - `PYTHONUNBUFFERED=1` env var
  - `bufsize=0` for unbuffered output
- Uses `readline()` for line-by-line streaming (not `async for`)
- Subscribers pattern: multiple clients can stream same job output
- `busy_devices()`: tracks which devices are currently running jobs
- Global `jobs` dict stores all job instances (running + completed)
- **Each device gets a separate job** - parallel execution, not sequential

**Scheduler (`backend/scheduler.py`)**:
- APScheduler with AsyncIOScheduler
- `_fire()`: executed when schedule triggers
  - Checks for free devices (connected - busy)
  - Creates **separate job for each free device** (parallel execution)
  - Schedules next run with random delay
- Schedules persisted to `schedules.json`
- Restored on startup

**Logger (`backend/logger.py`)**:
- Separate loggers: `DroidDash`, `Scheduler`, `Jobs`, `Devices`, `Config`
- Dual output: console (stdout) + file (`logs/app.log`)
- Format: `YYYY-MM-DD HH:MM:SS | LEVEL | Logger | Message`

---

### 2. Frontend Architecture

**Single Page App (`wwwroot/index.html` + `gdash.js`)**:
- Pure vanilla JS, no frameworks
- 4 views: Devices, Jobs, Schedules, Settings
- Client-side routing via hash (`#devices`, `#jobs`, etc)

**State Management**:
```javascript
state = {
  base: 'http://localhost:8000',  // API base URL
  route: 'devices',                // Current view
  scripts: [],                     // Available scripts from /scripts
  devices: [],                     // ADB devices from /devices
  schedules: [],                   // Schedules from /schedules
  selected: Set(),                 // Selected device serials
  jobs: [],                        // Jobs (localStorage + server sync)
  conn: 'idle'                     // Connection status
}
```

**Key Features**:

1. **Jobs View**:
   - Syncs with server every 5 seconds via `syncJobsFromServer()` (if auto-refresh enabled)
   - Opens EventSource streams for running jobs
   - Server-Sent Events (SSE) for real-time log streaming
   - Jobs stored in localStorage + synced with `GET /jobs`
   - **Auto-refresh toggle** - can be disabled to read logs without interruption

2. **Scheduler View**:
   - Create schedules with min/max interval (seconds)
   - Scheduler runs tasks on free devices only
   - Persisted to `schedules.json` on backend

3. **Device Selection**:
   - Click devices to select
   - Launch scripts on selected devices
   - Shows battery, IP, Android version

---

## API Endpoints

### Devices
- `GET /devices` → List ADB devices with full info

### Scripts
- `GET /scripts` → List available script names

### Jobs
- `POST /jobs` → Create job: `{script, devices: [serial, ...]}`
  - **Frontend creates separate job for each device** (parallel execution)
- `GET /jobs` → List all jobs (running + completed)
- `GET /jobs/{job_id}/stream` → SSE stream of job output
  - Events: `data: <line>`, `event: exit\ndata: <code>`
- `POST /jobs/{job_id}/kill` → Terminate job
- `DELETE /jobs/{job_id}` → Delete specific job from memory
- `DELETE /jobs/completed` → Clear all completed jobs from memory

### Schedules
- `GET /schedules` → List all schedules
- `POST /schedules` → Create: `{script, interval_min, interval_max}`
- `DELETE /schedules/{id}` → Remove schedule

---

## Important Implementation Details

### 1. Real-time Streaming (CRITICAL)

**Problem**: Python buffers stdout by default → logs don't stream in real-time.

**Solution** (in `backend/jobs.py`):
```python
# 1. Pass -u flag
sys.executable, "-u", path, *devices

# 2. Set env var
env={"PYTHONUNBUFFERED": "1"}

# 3. Unbuffered at OS level
bufsize=0

# 4. Use readline() not async for
while True:
    line_bytes = await self.process.stdout.readline()
    # ...
```

**Scripts should use**:
- `print(..., flush=True)` for guaranteed immediate output
- Or rely on `-u` flag (works for most cases)

### 2. Frontend Scroll Issue (SOLVED)

**Problem**: `.scroll` container didn't activate overflow.

**Solution**: Add `min-height: 0` to BOTH:
- `.main { min-height: 0; }` 
- `.scroll { min-height: 0; height: 0; }`

This fixes flex-shrink behavior in nested flex containers.

### 3. Scheduler Execution Flow

```
1. Scheduler fires at scheduled time
2. Check connected devices (adb devices)
3. Calculate free devices (connected - busy)
4. If free devices exist:
   - Create job with script + devices
   - Start asyncio task
5. Schedule next run (random delay between min/max)
```

### 4. Job Lifecycle

```
Created → Running → Exited
   ↓         ↓         ↓
 jobs dict  streams   logs
            (SSE)   (in memory)
```

Jobs stored in `jobs: dict[str, Job]` until manually cleared.

---

## Configuration

**`.env` format**:
```env
SCRIPT_test=W:\path\to\test.py
SCRIPT_device_info=W:\path\to\device_info.py
SCRIPT_2fa=W:\path\to\2fa_script.py
```

Scripts receive device serials as command line args:
```bash
python script.py serial1 serial2 ...
```

---

## Common Issues & Solutions

### Issue: Logs don't stream in real-time
- **Cause**: Python output buffering
- **Fix**: Already handled in `jobs.py` with `-u`, `PYTHONUNBUFFERED`, `bufsize=0`
- **Script side**: Use `print(..., flush=True)` if still issues

### Issue: Scheduler tasks not visible in UI
- **Cause**: Frontend doesn't sync with server
- **Fix**: `syncJobsFromServer()` runs every 5 seconds on Jobs view
- **Manual**: Click "Очистить завершённые" then refresh

### Issue: Frontend scroll doesn't work
- **Cause**: Flex container height calculation
- **Fix**: `min-height: 0` on `.main` and `.scroll`

### Issue: "Очистить завершённые" doesn't persist
- **Cause**: Old implementation only cleared localStorage
- **Fix**: Now calls `DELETE /jobs/completed` to clear server memory

### Issue: Deleted jobs reappear after page refresh
- **Cause**: Jobs deleted only from localStorage, not from server
- **Fix**: Delete button now calls `DELETE /jobs/{job_id}` endpoint

### Issue: Multiple devices run sequentially in one job
- **Cause**: Old implementation created one job for all devices
- **Fix**: Now creates separate job for each device (parallel execution)

---

## Testing Scripts

**`test_stream.py`**: Simple streaming test (no flush)
**`test_flow.py`**: ADB commands test (with flush=True)
**`device_info.py`**: Comprehensive device info collector
  - IMEI, IMSI, ICCID, SIM info
  - Battery, network, storage
  - Root detection
  - 9+ methods for IMEI extraction

---

## Development Notes

### Adding New Scripts
1. Create Python script that accepts device serials as args
2. Add to `.env`: `SCRIPT_myname=path/to/script.py`
3. Restart server
4. Script appears in UI automatically

### Modifying Frontend
- Edit `wwwroot/index.html` or `wwwroot/gdash.js`
- No build step required
- Hard refresh browser (Ctrl+Shift+R)

### Modifying Backend
- Edit files in `backend/`
- Restart `python run.py`
- Changes take effect immediately

---

## Running the Project

```bash
# Development
python run.py

# Production (with custom settings)
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1

# Auto-selects free port, opens browser
python run.py
```

---

## Dependencies

```
fastapi
uvicorn
python-dotenv
apscheduler
```

External:
- **ADB** must be in PATH
- Android devices with USB debugging enabled

---

## Future Considerations

- Job history limit (currently unlimited in memory)
- Job output size limit (currently unlimited)
- Multi-user support (currently single-session)
- Authentication (currently none)
- WebSocket alternative to SSE
- Database for job history (currently in-memory)

---

**Last Updated**: 2026-06-13
**Session Context**: Full rebuild with logging, streaming fixes, scheduler integration, frontend scroll fix, project restructuring (backend/ + wwwroot/)
