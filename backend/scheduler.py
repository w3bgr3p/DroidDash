import asyncio
import random
import uuid
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from backend.config import load_schedules, save_schedules
from backend.devices import adb_devices
from backend.jobs import busy_devices, create_job
from backend.logger import scheduler_logger as logger

scheduler = AsyncIOScheduler()


def _get_schedule(schedule_id: str) -> dict | None:
    return next((s for s in load_schedules() if s["id"] == schedule_id), None)


async def _fire(schedule_id: str):
    sched = _get_schedule(schedule_id)
    if sched is None:
        logger.warning(f"Schedule {schedule_id} not found, skipping execution")
        return

    logger.info(f"Schedule {schedule_id} fired for script '{sched['script']}'")

    try:
        connected = {d["serial"] for d in adb_devices() if d["status"] == "device"}
        free = connected - busy_devices()

        if free:
            logger.info(f"Found {len(free)} free devices: {free}")
            # Create separate job for each device (parallel execution)
            for device_serial in free:
                job = create_job(sched["script"], [device_serial])
                logger.info(f"Job {job.job_id} created for device {device_serial}, starting task...")
                asyncio.create_task(job.run())
            logger.info(f"Started {len(free)} parallel tasks")
        else:
            logger.warning(f"No free devices available (connected: {len(connected)}, busy: {len(busy_devices())})")
    except Exception as e:
        logger.error(f"Error in schedule {schedule_id}: {e}", exc_info=True)

    _schedule_next(sched)


def _schedule_next(sched: dict):
    delay = random.uniform(sched["interval_min"], sched["interval_max"])
    run_date = datetime.now() + timedelta(seconds=delay)
    logger.info(f"Scheduling next run for '{sched['script']}' in {delay:.1f}s (at {run_date.strftime('%H:%M:%S')})")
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
    logger.info(f"Added schedule {sched['id']}: script='{script}', interval={interval_min}-{interval_max}s")
    _schedule_next(sched)
    return sched


def remove_schedule(schedule_id: str):
    schedules = load_schedules()
    removed = [s for s in schedules if s["id"] == schedule_id]
    schedules = [s for s in schedules if s["id"] != schedule_id]
    save_schedules(schedules)
    if scheduler.get_job(schedule_id):
        scheduler.remove_job(schedule_id)
    if removed:
        logger.info(f"Removed schedule {schedule_id}: {removed[0]}")
    else:
        logger.warning(f"Schedule {schedule_id} not found for removal")


def start_scheduler():
    scheduler.start()
    schedules = load_schedules()
    logger.info(f"Loading {len(schedules)} saved schedules")
    for sched in schedules:
        logger.info(f"Restoring schedule {sched['id']}: script='{sched['script']}'")
        _schedule_next(sched)
