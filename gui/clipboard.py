"""Copying and pasting text."""
import pygame as p


def copy(text):
    """Returns whether it worked."""
    try:
        p.scrap.init()
        p.scrap.put(p.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except p.error:
        return False


def paste():
    """The text on the clipboard, or "" if there is none."""
    try:
        p.scrap.init()
        data = p.scrap.get(p.SCRAP_TEXT)
    except p.error:
        return ""
    return data.decode("utf-8", errors="replace").replace("\0", "") if data else ""
