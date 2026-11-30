"""Run the server: python -m keeping_track  (from backend/)"""
import os

import uvicorn

# 8321: a quiet corner of the registered range — no well-known service,
# not a common dev port, below the OS's ephemeral range. Override with
# KT_PORT (app-specific name: generic PORT could be set by other tools).
DEFAULT_PORT = 8321

SW_MINIMIZE = 6


def _minimize_console() -> None:
    """On Windows, minimize our own persistent console. No child process
    is spawned, so nothing flickers; silent where there is no console."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        kernel32.GetConsoleWindow.restype = ctypes.c_void_p
        user32.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
        user32.ShowWindow.restype = ctypes.c_bool
        hwnd = kernel32.GetConsoleWindow()
        if hwnd:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
    except Exception:
        pass


if __name__ == "__main__":
    _minimize_console()
    uvicorn.run(
        "keeping_track.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("KT_PORT", DEFAULT_PORT)),
    )
