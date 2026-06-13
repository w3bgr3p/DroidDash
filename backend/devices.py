import subprocess
from backend.logger import devices_logger as logger


def adb_devices() -> list[dict]:
    try:
        logger.debug("Running 'adb devices -l'")
        out = subprocess.run(
            ["adb", "devices", "-l"], capture_output=True, text=True
        ).stdout
    except FileNotFoundError as e:
        logger.error(f"adb не найден в PATH: {e}")
        raise RuntimeError(f"adb не найден в PATH: {e}")
    devices = []
    for line in out.strip().splitlines()[1:]:
        parts = line.split()
        if not parts:
            continue
        serial = parts[0]
        status = parts[1] if len(parts) > 1 else ""
        attrs = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        device = {
            "serial": serial,
            "status": status,
            "transport_id": attrs.get("transport_id", ""),
            "model": attrs.get("model", ""),
            "device": attrs.get("device", ""),
            "product": attrs.get("product", ""),
        }
        if status == "device":
            logger.debug(f"Fetching info for device {serial}")
            device.update(_device_info(serial))
        devices.append(device)
    logger.info(f"Found {len(devices)} ADB devices ({sum(1 for d in devices if d['status'] == 'device')} online)")
    return devices


def _getprop(serial: str, prop: str) -> str:
    return subprocess.run(
        ["adb", "-s", serial, "shell", "getprop", prop],
        capture_output=True, text=True
    ).stdout.strip()


def _battery(serial: str) -> dict:
    out = subprocess.run(
        ["adb", "-s", serial, "shell", "dumpsys", "battery"],
        capture_output=True, text=True
    ).stdout
    level = ""
    temp = ""
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("level:"):
            level = line.split(":", 1)[1].strip()
        elif line.startswith("temperature:"):
            temp = line.split(":", 1)[1].strip()
    return {"level": level, "temperature": temp}


def _ip(serial: str) -> str:
    out = subprocess.run(
        ["adb", "-s", serial, "shell", "ip", "-f", "inet", "addr", "show", "wlan0"],
        capture_output=True, text=True
    ).stdout
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("inet "):
            return line.split()[1].split("/")[0]
    return ""


def _device_info(serial: str) -> dict:
    battery = _battery(serial)
    return {
        "android_version": _getprop(serial, "ro.build.version.release"),
        "model_name": _getprop(serial, "ro.product.model"),
        "ip": _ip(serial),
        "battery_level": battery["level"],
        "battery_temp": battery["temperature"],
    }
