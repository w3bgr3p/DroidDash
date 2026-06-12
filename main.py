import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import SCRIPTS, load_schedules
from devices import adb_devices
from jobs import create_job, jobs
from scheduler import add_schedule, remove_schedule, start_scheduler

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/devices")
def get_devices():
    try:
        return adb_devices()
    except RuntimeError as e:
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
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    asyncio.create_task(job.run())
    return {"job_id": job.job_id}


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
        raise HTTPException(status_code=404, detail="job not found")
    await job.kill()
    return {"status": "killed"}


class ScheduleRequest(BaseModel):
    script: str
    interval_min: float
    interval_max: float


@app.post("/schedules")
def create_schedule(req: ScheduleRequest):
    if req.script not in SCRIPTS:
        raise HTTPException(status_code=400, detail=f"unknown script: {req.script}")
    return add_schedule(req.script, req.interval_min, req.interval_max)


@app.get("/schedules")
def list_schedules():
    return load_schedules()


@app.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: str):
    remove_schedule(schedule_id)
    return {"status": "deleted"}


BASE_DIR = Path(__file__).parent


@app.get("/")
def serve_dashboard():
    return FileResponse(BASE_DIR / "GDash.html")


app.mount("/", StaticFiles(directory=BASE_DIR), name="static")