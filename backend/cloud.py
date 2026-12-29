"""Single-container profile. Exit on worker failure so the host can restart both."""
import os
import subprocess
import sys

import uvicorn


class CloudServer(uvicorn.Server):
    async def on_tick(self, counter):
        if self.worker.poll() is not None:
            return True
        return await super().on_tick(counter)


if __name__ == "__main__":
    server = CloudServer(uvicorn.Config("app:app", host="0.0.0.0",
                                       port=int(os.getenv("PORT", "8000")), access_log=False))
    process = subprocess.Popen([sys.executable, "worker.py"])
    server.worker = process
    try:
        server.run()
        if process.poll() is not None:
            raise SystemExit("Worker exited")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
