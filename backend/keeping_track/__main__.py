"""Run the server: python -m keeping_track  (from backend/)"""
import os

import uvicorn

# 8321: a quiet corner of the registered range — no well-known service,
# not a common dev port, below the OS's ephemeral range. Override with
# KT_PORT (app-specific name: generic PORT could be set by other tools).
DEFAULT_PORT = 8321

if __name__ == "__main__":
    uvicorn.run(
        "keeping_track.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("KT_PORT", DEFAULT_PORT)),
    )
