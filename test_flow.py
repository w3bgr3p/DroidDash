import subprocess
import sys
import time


def adb(serial, *args):
    result = subprocess.run(
        ["adb", "-s", serial, *args], capture_output=True, text=True
    )
    return result.stdout.strip()


def flow(serial):
    print(f"[{serial}] start", flush=True)

    model = adb(serial, "shell", "getprop", "ro.product.model")
    print(f"[{serial}] model: {model}", flush=True)

    battery = adb(serial, "shell", "dumpsys", "battery")
    level = next(
        (l.split(":")[1].strip() for l in battery.splitlines() if "level:" in l), "?"
    )
    print(f"[{serial}] battery: {level}%", flush=True)

    for i in range(5):
        time.sleep(5)
        print(f"[{serial}] tick {i + 1}/5", flush=True)

    print(f"[{serial}] toggling screen off/on", flush=True)
    adb(serial, "shell", "input", "keyevent", "KEYCODE_POWER")
    time.sleep(2)
    adb(serial, "shell", "input", "keyevent", "KEYCODE_POWER")

    print(f"[{serial}] done", flush=True)


def main():
    devices = sys.argv[1:]
    if not devices:
        print("no devices passed", flush=True)
        return
    for serial in devices:
        flow(serial)


if __name__ == "__main__":
    main()
