import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.config import SCRIPTS, load_schedules
from backend.devices import adb_devices
from backend.jobs import create_job, jobs
from backend.scheduler import add_schedule, remove_schedule, start_scheduler
from backend.logger import logger

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("DroidDash starting...")
    logger.info(f"Loaded scripts: {list(SCRIPTS.keys())}")
    logger.info(f"Schedules file: {Path('schedules.json').absolute()}")
    start_scheduler()
    logger.info("Scheduler started")
    logger.info("=" * 60)
    yield
    logger.info("DroidDash shutting down...")


app = FastAPI(lifespan=lifespan)


@app.get("/devices")
def get_devices():
    try:
        devices = adb_devices()
        logger.info(f"GET /devices: found {len(devices)} devices")
        return devices
    except RuntimeError as e:
        logger.error(f"GET /devices: {e}")
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/scripts")
def get_scripts():
    return list(SCRIPTS.keys())


class RunRequest(BaseModel):
    script: str
    devices: list[str]


@app.post("/jobs")
async def run_job(req: RunRequest):
    try:
        job = create_job(req.script, req.devices)
        logger.info(f"POST /jobs: created job {job.job_id} for script '{req.script}' on devices {req.devices}")
    except ValueError as e:
        logger.error(f"POST /jobs: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    asyncio.create_task(job.run())
    return {"job_id": job.job_id}


@app.get("/jobs")
def list_jobs():
    """Get list of all jobs (running and completed)."""
    logger.info(f"GET /jobs: returning {len(jobs)} jobs")
    result = []
    for job in jobs.values():
        result.append({
            "job_id": job.job_id,
            "script": job.script_name,
            "devices": job.devices,
            "status": "running" if job.exit_code is None else "exited",
            "exit_code": job.exit_code,
            "lines_count": len(job.lines)
        })
    return result


@app.delete("/jobs/completed")
def clear_completed_jobs():
    """Delete all completed jobs from memory."""
    completed = [job_id for job_id, job in jobs.items() if job.exit_code is not None]
    for job_id in completed:
        del jobs[job_id]
    logger.info(f"DELETE /jobs/completed: removed {len(completed)} completed jobs")
    return {"deleted": len(completed)}


@app.delete("/jobs/{job_id}")
def delete_job(job_id: str):
    """Delete a specific job from memory."""
    if job_id not in jobs:
        logger.warning(f"DELETE /jobs/{job_id}: job not found")
        raise HTTPException(status_code=404, detail="job not found")
    del jobs[job_id]
    logger.info(f"DELETE /jobs/{job_id}: job deleted")
    return {"status": "deleted"}


@app.get("/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    async def event_generator():
        queue = job.subscribe()
        while True:
            line = await queue.get()
            if line is None:
                yield f"event: exit\ndata: {job.exit_code}\n\n"
                break
            yield f"data: {line}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/jobs/{job_id}/kill")
async def kill_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        logger.warning(f"POST /jobs/{job_id}/kill: job not found")
        raise HTTPException(status_code=404, detail="job not found")
    logger.info(f"POST /jobs/{job_id}/kill: killing job")
    await job.kill()
    return {"status": "killed"}


class ScheduleRequest(BaseModel):
    script: str
    interval_min: float
    interval_max: float


@app.post("/schedules")
def create_schedule(req: ScheduleRequest):
    if req.script not in SCRIPTS:
        logger.error(f"POST /schedules: unknown script '{req.script}'")
        raise HTTPException(status_code=400, detail=f"unknown script: {req.script}")
    sched = add_schedule(req.script, req.interval_min, req.interval_max)
    logger.info(f"POST /schedules: created schedule {sched['id']} for '{req.script}' ({req.interval_min}-{req.interval_max}s)")
    return sched


@app.get("/schedules")
def list_schedules():
    return load_schedules()


@app.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: str):
    logger.info(f"DELETE /schedules/{schedule_id}")
    remove_schedule(schedule_id)
    return {"status": "deleted"}


BASE_DIR = Path(__file__).parent
WWWROOT = BASE_DIR / "wwwroot"


@app.get("/")
def serve_dashboard():
    return FileResponse(WWWROOT / "index.html")


app.mount("/", StaticFiles(directory=WWWROOT), name="static")