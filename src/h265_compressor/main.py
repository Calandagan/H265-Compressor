"""Start the program: the worker, its page and a window to see it in.

The program has no window of its own. It serves a page to this computer
only and opens it in Edge (or Chrome) as an app window. Closing that window
does not stop work in progress; opening the program again shows it. With
nothing going on and no window, it ends by itself.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

from h265_compressor.core import fetch, swap, tools
from h265_compressor.core.app import App
from h265_compressor.core.process import Control
from h265_compressor.core.store import Store
from h265_compressor.web.server import Server

PORT = 47265  # the same every day, so the window remembers its size and place
GRACE = 12.0  # seconds without a page before leaving
GRACE_TO_OPEN = 180.0  # the same, before the window opens for the first time
_SCRAP = re.compile(r"^(piece\d+\.\w+|try\d+\.\w+|vmaf-[0-9a-f]+\.json"
                    r"|cover-[0-9a-f]+-\d+\.\w+)$")
_BROWSERS = (("ProgramFiles(x86)", r"Microsoft\Edge\Application\msedge.exe"),
             ("ProgramFiles", r"Microsoft\Edge\Application\msedge.exe"),
             ("ProgramFiles", r"Google\Chrome\Application\chrome.exe"),
             ("ProgramFiles(x86)", r"Google\Chrome\Application\chrome.exe"),
             ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"))


def data_folder(places=os.environ) -> Path:
    """Where the history, the settings and the work files are kept."""
    return Path(places.get("LOCALAPPDATA") or Path.home()) / "H265Compressor"


def browser(places=os.environ, exists=os.path.isfile) -> str | None:
    """A browser that can show the page as a window of its own."""
    for place, rest in _BROWSERS:
        if places.get(place) and exists(os.path.join(places[place], rest)):
            return os.path.join(places[place], rest)
    return None


def window_command(found: str, address: str) -> list[str]:
    return [found, f"--app={address}", "--window-size=1320,880"]


def open_window(address: str) -> None:
    found = browser()
    try:
        if found:
            subprocess.Popen(window_command(found, address), close_fds=True)  # noqa: S603
            return
    except OSError:
        pass
    webbrowser.open(address)


def time_to_leave(quiet: float, seen: bool, busy: bool) -> bool:
    """Whether the program should end: nobody is looking and nothing is going on."""
    return not busy and quiet > (GRACE if seen else GRACE_TO_OPEN)


def clear_work(work: Path) -> None:
    """Remove what a crash left in the work folder; only files this program names."""
    if not work.is_dir():
        return
    for path in work.iterdir():
        if path.is_file() and _SCRAP.match(path.name):
            path.unlink(missing_ok=True)


def _first_here() -> bool:
    """Whether no other copy of the program is running (the mark lasts while this one lives)."""
    if os.name != "nt":
        return True
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    handle = kernel.CreateMutexW(None, 0, "Local\\H265Compressor.3")
    return bool(handle) and ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def arguments(told: list[str] | None = None) -> argparse.Namespace:
    reader = argparse.ArgumentParser(prog="H265Compressor", add_help=False)
    reader.add_argument("--no-window", dest="window", action="store_false",
                        help="start without opening the window")
    reader.add_argument("--port", type=int, default=PORT, help="the port of the page")
    return reader.parse_known_args(told)[0]


def _serve(app: App, port: int) -> Server:
    try:
        return Server(app, port=port)
    except OSError:
        return Server(app)


def main(told: list[str] | None = None) -> int:
    asked = arguments(told)
    folder = data_folder()
    folder.mkdir(parents=True, exist_ok=True)
    running = folder / "running.json"
    if not _first_here():
        try:
            if asked.window:
                open_window(json.loads(running.read_text(encoding="utf-8"))["address"])
        except (OSError, ValueError, KeyError):
            pass
        return 0

    clear_work(folder / "work")
    store = Store(folder / "library.db")

    fetched = folder / "ffmpeg"  # where the ffmpeg this program downloads is kept

    def finder() -> tools.Found:
        return tools.find(beside=tools.program_folder(), fetched=fetched)

    def fetcher(told) -> None:
        fetch.fetch(fetched, told=told)

    found = finder()
    control = Control()
    kit = tools.Tools(found.ffmpeg or "ffmpeg", found.ffprobe or "ffprobe", folder / "work",
                      control=control)
    app = App(store, kit, swap.send_to_bin, control=control, found=found, finder=finder,
              fetcher=fetcher)
    server = _serve(app, asked.port)
    server.start()
    try:
        running.write_text(json.dumps({"address": server.address, "pid": os.getpid()}),
                           encoding="utf-8")
        if asked.window:
            open_window(server.address)
        while not server.quit.wait(1.0):
            if time_to_leave(server.quiet_for(), server.seen, app.busy):
                break
    finally:
        app.stop(now=True)
        app.close()
        server.close()
        store.close()
        clear_work(folder / "work")
        running.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
