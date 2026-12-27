"""Start jstMyRB and open it in the browser."""
import socket
import threading
import time
import webbrowser

import uvicorn

from server import app

HOST, FIRST_PORT = "127.0.0.1", 8000


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((HOST, port)) == 0


def open_when_ready(url: str, port: int) -> None:
    for _ in range(100):
        if port_in_use(port):
            webbrowser.open(url)
            return
        time.sleep(0.2)


if __name__ == "__main__":
    port = next((p for p in range(FIRST_PORT, FIRST_PORT + 20) if not port_in_use(p)), FIRST_PORT)
    url = f"http://{HOST}:{port}"
    print(f"jstMyRB is starting at {url} (press Ctrl+C to stop)")
    threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()
    uvicorn.run(app, host=HOST, port=port, log_level="warning")
