import asyncio
import sys
import uuid

from config import SCRIPTS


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
        self.process = await asyncio.create_subprocess_exec(
            sys.executable, path, *self.devices,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        async for raw_line in self.process.stdout:
            line = raw_line.decode("utf-8", errors="replace").rstrip("\n")
            self.lines.append(line)
            for queue in self.subscribers:
                queue.put_nowait(line)
        self.exit_code = await self.process.wait()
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
            return
        self.process.terminate()
        try:
            code = await asyncio.wait_for(self.process.wait(), timeout=terminate_timeout)
        except asyncio.TimeoutError:
            self.process.kill()
            code = await self.process.wait()
        if self.exit_code is None:
            self.exit_code = code


jobs: dict[str, Job] = {}


def create_job(script_name: str, devices: list[str]) -> Job:
    if script_name not in SCRIPTS:
        raise ValueError(f"unknown script: {script_name}")
    job_id = str(uuid.uuid4())
    job = Job(job_id, script_name, devices)
    jobs[job_id] = job
    return job


def busy_devices() -> set[str]:
    busy = set()
    for job in jobs.values():
        if job.exit_code is None:
            busy.update(job.devices)
    return busy
