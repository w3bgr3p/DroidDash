import asyncio
import os
import sys
import uuid

from backend.config import SCRIPTS
from backend.logger import jobs_logger as logger


class Job:
    def __init__(self, job_id: str, script_name: str, devices: list[str]):
        self.job_id = job_id
        self.script_name = script_name
        self.devices = devices
        self.process: asyncio.subprocess.Process | None = None
        self.lines: list[str] = []
        self.exit_code: int | None = None
        self.subscribers: list[asyncio.Queue] = []

    async def run(self):
        path = SCRIPTS[self.script_name]
        logger.info(f"Job {self.job_id}: starting script '{self.script_name}' on devices {self.devices}")
        logger.debug(f"Job {self.job_id}: executing {sys.executable} {path} {' '.join(self.devices)}")

        # Force line-buffered mode on Windows
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}

        self.process = await asyncio.create_subprocess_exec(
            sys.executable, "-u", path, *self.devices,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            bufsize=0,  # Unbuffered at OS level
            env=env
        )
        line_count = 0

        # Read with readline() instead of async iteration for better responsiveness
        while True:
            line_bytes = await self.process.stdout.readline()
            if not line_bytes:
                break
            line = line_bytes.decode("utf-8", errors="replace").rstrip("\n")
            if line:  # Skip empty lines
                self.lines.append(line)
                line_count += 1
                logger.debug(f"Job {self.job_id}: line {line_count}: {line[:50]}...")
                for queue in self.subscribers:
                    queue.put_nowait(line)

        self.exit_code = await self.process.wait()
        logger.info(f"Job {self.job_id}: finished with exit code {self.exit_code} ({line_count} lines)")
        for queue in self.subscribers:
            queue.put_nowait(None)

    def subscribe(self) -> asyncio.Queue:
        queue = asyncio.Queue()
        for line in self.lines:
            queue.put_nowait(line)
        if self.exit_code is not None:
            queue.put_nowait(None)
        self.subscribers.append(queue)
        return queue

    async def kill(self, terminate_timeout: float = 5.0):
        if not self.process:
            logger.warning(f"Job {self.job_id}: no process to kill")
            return
        logger.info(f"Job {self.job_id}: terminating process")
        self.process.terminate()
        try:
            code = await asyncio.wait_for(self.process.wait(), timeout=terminate_timeout)
            logger.info(f"Job {self.job_id}: terminated with code {code}")
        except asyncio.TimeoutError:
            logger.warning(f"Job {self.job_id}: terminate timeout, sending KILL signal")
            self.process.kill()
            code = await self.process.wait()
            logger.info(f"Job {self.job_id}: killed with code {code}")
        if self.exit_code is None:
            self.exit_code = code


jobs: dict[str, Job] = {}


def create_job(script_name: str, devices: list[str]) -> Job:
    if script_name not in SCRIPTS:
        logger.error(f"Unknown script '{script_name}' requested")
        raise ValueError(f"unknown script: {script_name}")
    job_id = str(uuid.uuid4())
    job = Job(job_id, script_name, devices)
    jobs[job_id] = job
    logger.info(f"Created job {job_id} for script '{script_name}' on {len(devices)} device(s)")
    return job


def busy_devices() -> set[str]:
    busy = set()
    for job in jobs.values():
        if job.exit_code is None:
            busy.update(job.devices)
    return busy
