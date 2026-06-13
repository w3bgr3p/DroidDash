# DroidDash

Web-based dashboard for managing Android devices via ADB.

## Project Structure

```
DroidDash/
├── main.py              # Entry point - FastAPI application
├── run.py               # Convenience launcher with auto port selection
├── README.md
├── LOGGING.md
├── requirements.txt
├── .env                 # Configuration (SCRIPT_* variables)
├── backend/             # Backend modules
│   ├── config.py        # Configuration loader
│   ├── devices.py       # ADB device management
│   ├── jobs.py          # Job execution and management
│   ├── scheduler.py     # APScheduler integration
│   └── logger.py        # Centralized logging
├── wwwroot/             # Frontend static files
│   ├── index.html       # Main dashboard HTML
│   ├── gdash.js         # Dashboard JavaScript
│   ├── colors_and_type.css
│   └── fonts/
└── logs/                # Application logs
    └── app.log
```

## Features

- **Device Management**: View connected ADB devices with battery, IP, and system info
- **Script Execution**: Run Python scripts on multiple devices
- **Scheduler**: Automatically execute scripts on random intervals
- **Real-time Logs**: Stream job output via Server-Sent Events
- **Web UI**: Simple HTML dashboard

## Quick Start

1. **Install dependencies**:
```bash
pip install fastapi uvicorn python-dotenv apscheduler
```

2. **Configure scripts** (create `.env` file):
```env
SCRIPT_test=W:\scripts\test_device.py
SCRIPT_benchmark=W:\scripts\benchmark.py
```

3. **Run**:
```bash
# Simple (auto-selects free port and opens browser)
python run.py

# Custom host/port
python run.py --host 0.0.0.0 --port 9000

# Or with uvicorn directly
uvicorn main:app --host 127.0.0.1 --port 8000
```

4. **Open**: Browser opens automatically, or navigate to the displayed URL

## Logs

Logs are written to:
- **Console** (stdout)
- **File**: `logs/app.log`

Log format:
```
2026-06-12 20:45:30 | INFO     | DroidDash           | Server starting...
2026-06-12 20:45:31 | INFO     | Jobs                | Job abc123: starting script 'test'
```

## API Endpoints

### Devices
- `GET /devices` - List ADB devices

### Scripts
- `GET /scripts` - List available scripts
- `POST /jobs` - Run script on devices
  ```json
  {"script": "test", "devices": ["serial1", "serial2"]}
  ```
- `GET /jobs` - List all jobs (running and completed)
- `GET /jobs/{job_id}/stream` - Stream job output (SSE)
- `POST /jobs/{job_id}/kill` - Kill running job
- `DELETE /jobs/completed` - Clear completed jobs

### Scheduler
- `GET /schedules` - List schedules
- `POST /schedules` - Create schedule
  ```json
  {"script": "test", "interval_min": 60, "interval_max": 120}
  ```
- `DELETE /schedules/{schedule_id}` - Remove schedule

## Requirements

- Python 3.11+
- ADB in PATH
- Android devices with USB debugging enabled
