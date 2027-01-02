"""Colors, buttons and icons shared by all screens."""
import os
import sys

import pygame as p

from gui.window import mousePos

BACKGROUND = (22, 24, 29)
SURFACE = (33, 36, 44)
BUTTON = (42, 46, 56)
BUTTON_HOVER = (58, 64, 78)
ACCENT = (105, 201, 154)
ACCENT_HOVER = (128, 216, 173)
SELECTED = (36, 58, 54)
TEXT = (236, 238, 243)
MUTED_TEXT = (148, 154, 169)
ERROR = (244, 124, 116)
CAPTURED = (112, 121, 142)  # behind captured pieces: black ones are hard to see on a dark card
WHITE_AHEAD = (236, 238, 243)
BLACK_AHEAD = (10, 11, 14)

LIGHT_SQUARE = (231, 236, 243)
DARK_SQUARE = (122, 146, 175)
LAST_MOVE = (247, 206, 70, 125)
CHOSEN = (64, 164, 120, 150)
CHECK = (226, 66, 62, 165)
TARGET = (24, 34, 52, 75)
BEST_MOVE = (32, 150, 103, 215)
GOOD_MOVE = (32, 150, 103, 130)
DRAWN = (240, 145, 40, 215)  # arrows and circles drawn by the player

RADIUS = 14  # of the corners of cards; buttons are a little sharper


def resourcePath(relativePath):
    """Finds a bundled file, both when run from source and inside the packaged program."""
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, *relativePath.split("/"))


# How a button looks: its background, the same under the mouse, and its text.
PLAIN = (BUTTON, BUTTON_HOVER, TEXT)
MAIN = (ACCENT, ACCENT_HOVER, BACKGROUND)  # the most likely thing to do next; one per screen
CHOSEN_ONE = (SELECTED, SELECTED, ACCENT)  # the current choice among several


def drawButton(screen, label, rect, size=20, style=PLAIN):
    background, underMouse, color = style
    if rect.collidepoint(mousePos()):
        screen.pointing = True
        background = underMouse
        if p.mouse.get_pressed()[0]:
            rect = rect.inflate(-4, -2)
    screen.rect(background, rect, radius=9)
    if style == CHOSEN_ONE:
        screen.rect(ACCENT, rect, radius=9, border=1.5)
    if label in ICONS:
        ICONS[label](screen, rect.centerx, rect.centery, color)
    else:
        screen.text(label, size, color, bold=True, center=rect.center)


def _arrow(direction, bar):
    def draw(screen, x, y, color):
        x -= direction * (3 if bar else 1)
        screen.polygon(color, [(x + 6 * direction, y), (x - 4 * direction, y - 7), (x - 4 * direction, y + 7)])
        if bar:
            screen.rect(color, (x + 7.5 * direction - 1.25, y - 7, 2.5, 14), radius=1)
    return draw


def _minus(screen, x, y, color):
    screen.rect(color, (x - 7, y - 1.25, 14, 2.5), radius=1)


def _plus(screen, x, y, color):
    _minus(screen, x, y, color)
    screen.rect(color, (x - 1.25, y - 7, 2.5, 14), radius=1)


# Labels that are drawn as a picture instead.
ICONS = {"|<": _arrow(-1, True), "<": _arrow(-1, False), ">": _arrow(1, False), ">|": _arrow(1, True),
         "-": _minus, "+": _plus}
