"""Saving games as PGN files and opening them, wherever the player keeps them."""
import ctypes
import datetime
import os
import pathlib

import pygame as p

from engine.notation import pgn

FILE_TYPES = [("Chess game", "*.pgn"), ("All files", "*.*")]
MAX_SIZE = 20_000_000  # bytes; larger ones would take a while to read


def askForFile(saveAs=None):
    """
    Shows the system's own window for choosing a file: where to save one if saveAs
    suggests a name for it, and otherwise which one to open. Returns the path, or None
    if the player cancels.
    """
    path = _askOnWindows(saveAs) if os.name == "nt" else _askElsewhere(saveAs)
    return pathlib.Path(path) if path else None


def _askOnWindows(saveAs):
    from ctypes import wintypes

    class OpenFileName(ctypes.Structure):  # OPENFILENAMEW in the Windows documentation
        _fields_ = [
            ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", ctypes.c_void_p), ("lpstrCustomFilter", ctypes.c_void_p),
            ("nMaxCustFilter", wintypes.DWORD), ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", ctypes.c_void_p), ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", ctypes.c_void_p),
            ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
            ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR), ("pvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD)]

    OVERWRITE_PROMPT, HIDE_READ_ONLY, PATH_MUST_EXIST, FILE_MUST_EXIST = 0x2, 0x4, 0x800, 0x1000
    chosen = ctypes.create_unicode_buffer(saveAs or "", 4096)
    types = ctypes.create_unicode_buffer("".join(f"{label} ({pattern})\0{pattern}\0" for label, pattern in FILE_TYPES))
    request = OpenFileName(
        lStructSize=ctypes.sizeof(OpenFileName), hwndOwner=p.display.get_wm_info().get("window"),
        lpstrFilter=ctypes.addressof(types), lpstrFile=ctypes.addressof(chosen), nMaxFile=len(chosen),
        lpstrTitle="Save game" if saveAs else "Open game", lpstrDefExt="pgn",
        Flags=HIDE_READ_ONLY | PATH_MUST_EXIST | (OVERWRITE_PROMPT if saveAs else FILE_MUST_EXIST))
    windows = ctypes.windll.comdlg32
    ask = windows.GetSaveFileNameW if saveAs else windows.GetOpenFileNameW
    ask.argtypes, ask.restype = [ctypes.POINTER(OpenFileName)], wintypes.BOOL
    folder = os.getcwd()
    try:
        return chosen.value if ask(ctypes.byref(request)) else None
    finally:
        os.chdir(folder)  # Windows moves the program to the chosen folder, which then couldn't be deleted or ejected


def _askElsewhere(saveAs):
    import tkinter
    from tkinter import filedialog
    try:
        root = tkinter.Tk()
    except tkinter.TclError as error:  # it can't open windows here
        raise ImportError(str(error)) from error
    root.withdraw()
    try:
        if saveAs:
            return filedialog.asksaveasfilename(initialfile=saveAs, title="Save game", defaultextension=".pgn",
                                                filetypes=FILE_TYPES)
        return filedialog.askopenfilename(title="Open game", filetypes=FILE_TYPES)
    finally:
        root.destroy()


def openPgn():
    """
    Returns the text of the file that the player chooses, or None if they cancel.
    Raises ValueError with a message for them if it can't be read.
    """
    try:
        path = askForFile()
        if path is None:
            return None
        if path.stat().st_size > MAX_SIZE:
            raise ValueError("That file is too large")
        data = path.read_bytes()
    except OSError as error:
        raise ValueError(f"Could not open the file: {error.strerror}") from error
    except ImportError:
        raise ValueError("Could not show the files on this computer") from None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")  # as in many older files
    return text.replace("\0", "")  # which can't be shown


def savePgn(game, tags):
    """
    Saves a Game or an Analysis where the player says. Returns a message for them, "" if
    they cancel. tags: what else to write about the game, e.g. {"White": "Player"}.
    """
    if not game.notation:
        return "There are no moves to save yet"
    now = datetime.datetime.now()
    tags = {"Event": "Chess", "Date": now.strftime("%Y.%m.%d"), **tags}
    text = pgn(game.notation, tags, game.pgnResult(), game.startFen)
    try:
        path = askForFile(now.strftime("Chess %Y-%m-%d %H.%M.pgn"))
        if path is None:
            return ""
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        return f"Could not save the game: {error.strerror}"
    except ImportError:
        return "Could not open the save window"
    return f"Saved as {path.name}"
