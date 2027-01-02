"""
The game window. Positions are given in units of a fixed layout, WIDTH by HEIGHT,
and are converted to the window's real pixels only here and in canvas.py. So the
rest of the code never deals with resizing or high-resolution screens.
"""
import os

import pygame as p

MARGIN = 24
SQ_SIZE = 92
BOARD = p.Rect(MARGIN, MARGIN, 8 * SQ_SIZE, 8 * SQ_SIZE)
PANEL = p.Rect(BOARD.right + MARGIN, MARGIN, 360, BOARD.height)
WIDTH, HEIGHT = PANEL.right + MARGIN, BOARD.bottom + MARGIN
MAX_FPS = 60


def openWindow():
    """Opens the window, as large as fits comfortably on the screen."""
    # Without this, Windows stretches a small picture to fit the screen, which looks blurry.
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    p.init()
    p.display.set_caption("Chess")
    p.display.set_mode(windowSize(p.display.get_desktop_sizes()[0]), p.RESIZABLE)


def windowSize(desktop):
    # The rest of the height is for the title bar and the taskbar.
    scale = min(desktop[0] * 0.95 / WIDTH, desktop[1] * 0.85 / HEIGHT)
    return int(WIDTH * scale), int(HEIGHT * scale)


def canvasArea():
    """The part of the window that shows the game: as large as fits, and centered."""
    window = p.display.get_surface().get_rect()
    scale = min(window.width / WIDTH, window.height / HEIGHT)
    area = p.Rect(0, 0, max(1, round(WIDTH * scale)), max(1, round(HEIGHT * scale)))
    area.center = window.center
    return area


def toLayout(pos):
    """Converts a point in the window to the matching point in the layout."""
    area = canvasArea()
    return (pos[0] - area.x) * WIDTH // area.width, (pos[1] - area.y) * HEIGHT // area.height


def mousePos():
    return toLayout(p.mouse.get_pos())


def events():
    """The new events, with mouse positions given in the layout."""
    return [p.event.Event(e.type, {**e.dict, "pos": toLayout(e.pos)}) if hasattr(e, "pos") else e
            for e in p.event.get()]
