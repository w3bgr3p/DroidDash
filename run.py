"""
Convenience runner for DroidDash.
Usage: python run.py [--host HOST] [--port PORT]
"""
import socket
import sys
import webbrowser
import uvicorn


def find_free_port(start_port: int = 8000, max_attempts: int = 100) -> int:
    """Find first available port starting from start_port."""
    for port in range(start_port, start_port + max_attempts):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    raise RuntimeError(f"No free ports found in range {start_port}-{start_port + max_attempts}")


if __name__ == "__main__":
    host = "127.0.0.1"
    port = None

    # Parse simple args
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--host" and i + 1 < len(args):
            host = args[i + 1]
        elif arg == "--port" and i + 1 < len(args):
            port = int(args[i + 1])

    # Auto-find free port if not specified
    if port is None:
        port = find_free_port(8000)
        print(f"Auto-selected free port: {port}")

    url = f"http://{host}:{port}"
    print(f"Starting DroidDash on {url}")
    print(f"Opening browser...")

    # Open browser after short delay
    import threading
    def open_browser():
        import time
        time.sleep(1.5)  # Wait for server to start
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        log_level="info",
    )
