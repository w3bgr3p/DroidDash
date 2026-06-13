"""
Test script for DroidDash streaming.
NO FLUSH - relies on -u flag from jobs.py
"""
import sys
import time

def main():
    devices = sys.argv[1:] if len(sys.argv) > 1 else []

    print(f"[STREAM-TEST] Starting on {len(devices)} device(s)")
    print(f"[STREAM-TEST] Python buffering: {sys.stdout.line_buffering}")

    for i in range(1, 6):
        time.sleep(2)
        print(f"[STREAM-TEST] Message {i}/5 at {time.strftime('%H:%M:%S')}")

    print("[STREAM-TEST] Completed")
    return 0

if __name__ == "__main__":
    sys.exit(main())
