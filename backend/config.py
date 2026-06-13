import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SCRIPTS = {
    key[len("SCRIPT_"):]: value
    for key, value in os.environ.items()
    if key.startswith("SCRIPT_")
}

# Log loaded scripts at import time
if SCRIPTS:
    import logging
    logger = logging.getLogger("Config")
    logger.info(f"Loaded {len(SCRIPTS)} scripts from .env: {list(SCRIPTS.keys())}")
else:
    import logging
    logger = logging.getLogger("Config")
    logger.warning("No scripts found in .env (expected SCRIPT_* variables)")

SCHEDULES_FILE = Path("schedules.json")


def load_schedules() -> list[dict]:
    if not SCHEDULES_FILE.exists():
        return []
    return json.loads(SCHEDULES_FILE.read_text(encoding="utf-8"))


def save_schedules(schedules: list[dict]):
    SCHEDULES_FILE.write_text(
        json.dumps(schedules, indent=2, ensure_ascii=False), encoding="utf-8"
    )
