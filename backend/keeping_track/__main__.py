"""Run the server: python -m keeping_track  (from backend/)"""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "keeping_track.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "8000")),
    )
