"""Put the new file in the place of the original without ever losing the original.

The original is first set aside under another name, then the new file takes
its name. Only when both moves are done is the original sent where the person
asked: the recycle bin, a folder, or nowhere. If the second move fails, the
original goes back to its name.
"""
from __future__ import annotations

import ctypes
import errno
import os
import re
import shutil
import stat
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from h265_compressor.i18n import tr

KEEPING = ("trash", "keep", "folder", "delete")
# The file being made ends like this, after the extension it will have. It is
# not a video extension on purpose: whoever watches the folder (Jellyfin, Plex)
# would take a film half made into the library.
TEMP_SUFFIX = ".h265tmp"
# Names this program (and its older versions) gave to files that are not films:
# the file being made, and the original kept beside the new file.
_HALF_MADE = re.compile(r"(\.h265tmp|__TEMP_H265)$")
_KEPT = re.compile(r"^(?P<film>.+?)(\.original(\.\d+)?|_original(_\d+)?)$")
_OURS = re.compile(r"(\.h265tmp|\.original(\.\d+)?|__TEMP_H265|_original(_\d+)?)$")
# A scanner or an indexer that opens a file for an instant makes Windows refuse
# to rename it: it is tried again this many times, this many seconds apart.
_TRIES = 6
_PAUSE = 0.25


class SwapError(Exception):
    """The files could not be exchanged; the message is for the person."""


class Stranded(SwapError):
    """The original was set aside and could not return to its name. It is whole,
    at `backup`, and the new file is still beside it."""

    def __init__(self, text: str, backup: Path):
        super().__init__(text)
        self.backup = backup


@dataclass(frozen=True)
class Sorted:
    """The video files of some folders, told apart."""
    films: list  # what a person would call a film
    scraps: list  # files left half made
    stranded: list  # (where an original was left, the name it should have)


@dataclass(frozen=True)
class Swapped:
    final: Path  # where the new file is
    backup: Path | None  # where the original is, if it is still somewhere known
    note: str = ""  # something the person should know


def temp_for(source: Path, suffix: str) -> Path:
    """Where the new file is written while it is being made."""
    return source.with_name(f"{source.stem}{suffix}{TEMP_SUFFIX}")


def is_ours(name: str) -> bool:
    """Whether a file is a leftover or a kept original, not a film to look at."""
    return Path(name).suffix.lower() == TEMP_SUFFIX or bool(_OURS.search(Path(name).stem))


def _made_for(path: Path) -> str | None:
    """The name, without extension, of the film a half-made file was for."""
    if path.suffix.lower() == TEMP_SUFFIX:
        return Path(path.stem).stem
    found = _HALF_MADE.search(path.stem)
    return path.stem[:found.start()] if found else None


def swap(source: Path, new: Path, suffix: str, keep: str, trash: Callable[[Path], None],
         folder: Path | None = None) -> Swapped:
    """Give `new` the name of `source` (with `suffix`) and keep the original as asked."""
    if keep not in KEEPING or (keep == "folder" and folder is None):
        raise ValueError(f"unknown way of keeping the original: {keep}")
    final = source.with_suffix(suffix)
    if not source.exists():
        raise SwapError(tr("The original is no longer there: {name}", name=source.name))
    if final != source and final.exists():
        raise SwapError(tr("A file named {name} already exists", name=final.name))
    times = os.stat(source)
    backup = _free(source.with_name(f"{source.stem}.original{source.suffix}"))
    try:
        _rename(source, backup)
    except OSError as error:
        raise SwapError(tr("The original could not be set aside: {error}",
                           error=error)) from None
    try:
        _rename(new, final)
    except OSError as error:
        try:
            _rename(backup, source)
        except OSError:
            raise Stranded(tr("The new file could not be put in place, nor the original given "
                              "back its name: it is intact as “{name}” and gets its name back "
                              "when the folder is scanned", name=backup.name), backup) from None
        raise SwapError(tr("The new file could not be put in place: {error}",
                           error=error)) from None
    _copy_times(final, times)
    try:
        if keep == "trash":
            trash(backup)
            backup = None
        elif keep == "delete":
            backup.unlink()
            backup = None
        elif keep == "folder":
            folder.mkdir(parents=True, exist_ok=True)
            kept = _free(folder / source.name)
            _move(backup, kept)
            backup = kept
    except OSError as error:
        return Swapped(final, backup, _not_kept(keep, error))
    return Swapped(final, backup)


def _not_kept(keep: str, error: OSError) -> str:
    """What to say when the original could not go where it was asked to."""
    if keep == "trash":
        return tr("The original could not be sent to the Recycle Bin ({error}): it is still "
                  "beside the file", error=error)
    if keep == "delete":
        return tr("The original could not be deleted ({error}): it is still beside the file",
                  error=error)
    return tr("The original could not be moved to the backup folder ({error}): it is still "
              "beside the file", error=error)


def restore(source: Path, final: Path, backup: Path, trash: Callable[[Path], None]) -> str:
    """Undo a swap: the original returns to its name and the new file goes to the bin.

    The new file only leaves once the original is back. Gives something the
    person should know, if there is anything.
    """
    if not backup.exists():
        raise SwapError(tr("The original is no longer at {backup}", backup=backup))
    if final != source and source.exists():
        raise SwapError(tr("A file named {name} already exists", name=source.name))
    aside = None
    if final.exists():
        aside = _free(temp_for(final, final.suffix))
        try:
            _rename(final, aside)
        except OSError as error:
            raise SwapError(tr("The compressed file could not be set aside: {error}",
                               error=error)) from None
    try:
        _move(backup, source)
    except OSError as error:
        if aside is not None:
            try:
                _rename(aside, final)
            except OSError:
                raise SwapError(tr("The original could not be restored ({error}): it is still "
                                   "in {backup}, and the compressed file was left as “{name}”",
                                   error=error, backup=backup, name=aside.name)) from None
        raise SwapError(tr("The original could not be restored: {error}",
                           error=error)) from None
    if aside is not None:
        try:
            trash(aside)
        except OSError:
            return tr("The original is back. The compressed file could not be sent to the "
                      "Recycle Bin: it was left as “{name}”", name=aside.name)
    return ""


def sort_out(paths: Iterable[Path]) -> Sorted:
    """Tell the films from what this program left beside them.

    An original kept beside its film is neither a film nor a scrap. One whose
    film is missing while a half-made file is there was left without its name
    by an exchange that never finished.
    """
    paths = list(paths)
    half_made = [path for path in paths if _made_for(path) is not None]
    rest = [path for path in paths if _made_for(path) is None]
    making = {(path.parent, _made_for(path).lower()) for path in half_made}
    looks_kept = {path: _KEPT.match(path.stem) for path in rest}
    plain = {(path.parent, path.stem.lower()) for path, kept in looks_kept.items() if not kept}
    films, stranded = [], []
    for path in rest:
        kept = looks_kept[path]
        of = (path.parent, kept["film"].lower()) if kept else None
        if kept and of in plain:
            continue
        if kept and of in making:
            stranded.append((path, path.with_name(kept["film"] + path.suffix)))
        else:
            films.append(path)
    return Sorted(films, half_made, stranded)


def recover(aside: Path, name: Path) -> bool:
    """Give back its name to an original an unfinished exchange left aside."""
    if name.exists() or not aside.exists():
        return False
    try:
        _rename(aside, name)
    except OSError:
        return False
    return True


def discard(path: Path) -> bool:
    """Remove a half-made file, waiting a moment for whoever still holds it.
    Never raises: a scrap that stays is told by the next scan."""
    for attempt in range(_TRIES):
        try:
            path.unlink(missing_ok=True)
            return True
        except OSError:
            if attempt < _TRIES - 1:
                time.sleep(_PAUSE)
    return False


def set_created(path: Path, nanoseconds: int) -> None:
    """Set the date Windows shows as "created" (Python can only set the other two)."""
    if sys.platform != "win32":
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                     wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                     wintypes.HANDLE]
    kernel32.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                                     wintypes.LPVOID, wintypes.LPVOID]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    write_attributes, share_all, open_existing, backup_semantics = 0x100, 7, 3, 0x02000000
    handle = kernel32.CreateFileW(str(path), write_attributes, share_all, None, open_existing,
                                  backup_semantics, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), f"cannot open {path}")
    try:
        ticks = nanoseconds // 100 + 116_444_736_000_000_000  # since 1601, in 100 ns
        created = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        if not kernel32.SetFileTime(handle, ctypes.byref(created), None, None):
            raise OSError(ctypes.get_last_error(), f"cannot set the dates of {path}")
    finally:
        kernel32.CloseHandle(handle)


def send_to_bin(path: Path) -> None:
    """Send a file to the Windows recycle bin."""

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", wintypes.LPVOID), ("lpszProgressTitle", wintypes.LPCWSTR)]

    delete, allow_undo, no_confirmation, silent, no_error_ui = 3, 0x40, 0x10, 0x4, 0x400
    # If the bin cannot take the file, Windows asks before destroying it
    # instead of destroying it without a word.
    warn_before_destroying = 0x4000
    names = ctypes.create_unicode_buffer(str(path) + "\0")  # the list ends with two nulls
    operation = Operation(None, delete, ctypes.cast(names, wintypes.LPCWSTR), None,
                          allow_undo | no_confirmation | silent | no_error_ui
                          | warn_before_destroying, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if code or operation.fAnyOperationsAborted or Path(path).exists():
        raise OSError(code, f"the recycle bin did not take {path}")


def _rename(source: Path, target: Path) -> None:
    """Rename a file, trying again while another program holds it."""
    for attempt in range(_TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == _TRIES - 1:
                raise
            time.sleep(_PAUSE)


def _move(source: Path, target: Path) -> None:
    """Move a file, to another disk too. A copy only takes the name it goes to
    when it is whole: half a copy is never left under it."""
    try:
        _rename(source, target)
        return
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
    part = target.with_name(f"{target.name}.copia{TEMP_SUFFIX}")
    try:
        shutil.copy2(source, part)
        os.replace(part, target)
    except OSError:
        discard(part)
        raise
    try:
        os.chmod(source, stat.S_IWRITE)  # a file marked read-only cannot be removed
        source.unlink()
    except OSError:
        pass  # it is whole in both places: nothing was lost


def _free(path: Path) -> Path:
    """This path, or the first numbered one beside it that nobody uses."""
    number = 2
    free = path
    while free.exists():
        free = path.with_name(f"{path.stem}.{number}{path.suffix}")
        number += 1
    return free


def _copy_times(path: Path, times: os.stat_result) -> None:
    """Give a file the dates another had; a film keeps its place in "recently added"."""
    try:
        os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
        set_created(path, times.st_ctime_ns)
    except OSError:
        pass  # the dates are a courtesy: the file is in place either way
