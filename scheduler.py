import asyncio
import random
import uuid
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import load_schedules, save_schedules
from devices import adb_devices
from jobs import busy_devices, create_job

scheduler = AsyncIOScheduler()


def _get_schedule(schedule_id: str) -> dict | None:
    return next((s for s in load_schedules() if s["id"] == schedule_id), None)


async def _fire(schedule_id: str):
    sched = _get_schedule(schedule_id)
    if sched is None:
        return

    connected = {d["serial"] for d in adb_devices() if d["status"] == "device"}
    free = connected - busy_devices()

    if free:
        job = create_job(sched["script"], list(free))
        asyncio.create_task(job.run())

    _schedule_next(sched)


def _schedule_next(sched: dict):
    delay = random.uniform(sched["interval_min"], sched["interval_max"])
    run_date = datetime.now() + timedelta(seconds=delay)
    scheduler.add_job(
        _fire,
        "date",
        run_date=run_date,
        args=[sched["id"]],
        id=sched["id"],
        replace_existing=True,
    )


def add_schedule(script: str, interval_min: float, interval_max: float) -> dict:
    schedules = load_schedules()
    sched = {
        "id": str(uuid.uuid4()),
        "script": script,
        "interval_min": interval_min,
        "interval_max": interval_max,
    }
    schedules.append(sched)
    save_schedules(schedules)
    _schedule_next(sched)
    return sched


def remove_schedule(schedule_id: str):
    schedules = load_schedules()
    schedules = [s for s in schedules if s["id"] != schedule_id]
    save_schedules(schedules)
    if scheduler.get_job(schedule_id):
        scheduler.remove_job(schedule_id)


def start_scheduler():
    scheduler.start()
    for sched in load_schedules():
        _schedule_next(sched)
