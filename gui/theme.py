"""Colors, fonts, images and buttons shared by the menus and the board."""
import functools
import os
import sys

import pygame as p

from gui.window import BACKGROUND, SQ_SIZE, mousePos  # noqa: F401 (BACKGROUND is used as theme.BACKGROUND)

SURFACE = (43, 49, 63)
BUTTON = (62, 71, 92)
BUTTON_HOVER = (80, 93, 122)
ACCENT = (222, 158, 65)
TEXT = (236, 239, 244)
MUTED_TEXT = (152, 161, 179)

LIGHT_SQUARE = (240, 217, 181)
DARK_SQUARE = (176, 129, 92)

IMAGE = {}  # piece code, e.g. "wN", to its board-sized picture
ICON = {}   # the same pictures, small, for captured pieces


def resourcePath(relativePath):
    """Finds a bundled file, both when run from source and inside the packaged program."""
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, *relativePath.split("/"))


def load():
    """Loads the piece images. Call after creating the window."""
    font.cache_clear()
    for piece in ['wp', 'bp', 'wR', 'bR', 'bK', 'wK', 'bB', 'wB', 'wQ', 'bQ', 'wN', 'bN']:
        image = p.image.load(resourcePath(f"gui/images/{piece}.png")).convert_alpha()
        IMAGE[piece] = p.transform.smoothscale(image, (SQ_SIZE, SQ_SIZE))
        ICON[piece] = p.transform.smoothscale(image, (26, 26))


@functools.lru_cache(maxsize=None)
def font(size, bold=False):
    return p.font.SysFont("segoeui,arial,helvetica", size, bold=bold)


def drawText(screen, text, size, color, bold=False, **position):
    """Draws text placed by any pygame rect attribute, e.g. center=(x, y) or topleft=(x, y)."""
    image = font(size, bold).render(text, True, color)
    screen.blit(image, image.get_rect(**position))


def drawButton(screen, label, rect, size=20):
    hovered = rect.collidepoint(mousePos())
    p.draw.rect(screen, BUTTON_HOVER if hovered else BUTTON, rect, border_radius=8)
    drawText(screen, label, size, TEXT, center=rect.center)
