"""
Draws text, shapes and pieces with smooth edges at the window's real resolution.
All positions and sizes are in layout units (see window.py).
"""
import contextlib
import functools
import os

import pygame as p

from gui import theme
from gui.window import WIDTH, canvasArea

PIECES = [side + kind for side in "wb" for kind in "KQRBNp"]
CACHE_SIZE = 2000  # pictures to keep, since drawing them again every frame would be slow


@functools.lru_cache(maxsize=None)
def pieceImage(piece):
    """A piece such as "wN" at a large size."""
    image = p.image.load(theme.resourcePath(f"gui/images/{piece}.svg"))
    # Shrinking mixes neighboring pixels, even transparent ones. Give those the color
    # of the outline, or they would leave a pale edge around the piece.
    clean = p.Surface(image.get_size(), p.SRCALPHA)
    clean.fill((52, 58, 70, 0) if piece[0] == "w" else (20, 22, 27, 0))
    clean.blit(image, (0, 0))
    return clean


def fontPath(bold):
    """Segoe UI on Windows, where pygame would pick its thin variant by itself. None on other systems."""
    path = os.path.join(os.environ.get("WINDIR", ""), "Fonts", "seguisb.ttf" if bold else "segoeui.ttf")
    return path if os.path.exists(path) else None


def loadFont(size, bold):
    path = fontPath(bold)
    return p.font.Font(path, size) if path else p.font.SysFont("dejavusans,arial,helvetica", size, bold=bold)


class Canvas:
    def __init__(self):
        self.size = None
        self.pointing = self.pointed = False  # whether the mouse is over a button, now and as last shown
        self.fit()

    def fit(self):
        """Follows the size of the window."""
        area = canvasArea()
        if area.size != self.size:
            self.size = area.size
            self.scale = area.width / WIDTH
            self.surface = p.Surface(area.size).convert()
            self.cache = {}

    def show(self):
        """Puts what has been drawn on screen."""
        if self.pointing != self.pointed:
            self.pointed = self.pointing
            with contextlib.suppress(p.error):  # some systems have no such cursors
                p.mouse.set_cursor(p.SYSTEM_CURSOR_HAND if self.pointing else p.SYSTEM_CURSOR_ARROW)
        window = p.display.get_surface()
        window.fill(theme.BACKGROUND)
        window.blit(self.surface, canvasArea())
        p.display.flip()

    def clear(self):
        """Starts a new picture."""
        self.fit()
        self.pointing = False
        self.surface.fill(theme.BACKGROUND)

    def _cached(self, key, make):
        if key not in self.cache:
            if len(self.cache) >= CACHE_SIZE:
                self.cache.clear()
            self.cache[key] = make()
        return self.cache[key]

    def _pixels(self, rect):
        # Rounding the edges rather than the size leaves no gaps between neighbors.
        left, top = round(rect[0] * self.scale), round(rect[1] * self.scale)
        return p.Rect(left, top, round((rect[0] + rect[2]) * self.scale) - left,
                      round((rect[1] + rect[3]) * self.scale) - top)

    def _smooth(self, size, color, paint):
        """
        Smooths the edges of a shape by drawing it larger and then shrinking it.
        paint(surface, zoom) draws it, in one color.
        """
        def make():
            # Four times as large takes too long for an arrow across the board, and twice looks just as good.
            times = 4 if size[0] * size[1] < 100_000 else 2
            large = p.Surface((size[0] * times, size[1] * times), p.SRCALPHA)
            large.fill((*color[:3], 0))
            paint(large, self.scale * times)
            return p.transform.smoothscale(large, size)
        return make

    def rect(self, color, rect, radius=0, border=0):
        """color may have an alpha value. border: draws only an outline of that width."""
        area = self._pixels(rect)
        if area.width <= 0 or area.height <= 0:
            return
        if not border and len(color) == 3:
            self._solidRect(color, area, min(round(radius * self.scale), area.width // 2, area.height // 2))
            return
        image = self._cached(("rect", area.size, color, radius, border), self._smooth(
            area.size, color, lambda large, zoom: p.draw.rect(
                large, color, large.get_rect(), width=round(border * zoom), border_radius=round(radius * zoom))))
        self.surface.blit(image, area)

    def _solidRect(self, color, area, radius):
        """Only the corners need smoothing. Drawing the rest as plain rectangles is much faster."""
        x, y, width, height = area
        self.surface.fill(color, (x + radius, y, width - 2 * radius, height))
        if not radius:
            return
        self.surface.fill(color, (x, y + radius, radius, height - 2 * radius))
        self.surface.fill(color, (x + width - radius, y + radius, radius, height - 2 * radius))
        disc = self._cached(("disc", radius, color), self._smooth(
            (2 * radius, 2 * radius), color, lambda large, _: p.draw.circle(
                large, color, large.get_rect().center, large.get_width() // 2)))
        for right in (0, 1):
            for bottom in (0, 1):
                self.surface.blit(disc, (x + right * (width - radius), y + bottom * (height - radius)),
                                  (right * radius, bottom * radius, radius, radius))

    def circle(self, color, center, radius, border=0):
        self.rect(color, (center[0] - radius, center[1] - radius, 2 * radius, 2 * radius), radius, border)

    def polygon(self, color, points):
        left, top = min(x for x, _ in points), min(y for _, y in points)
        area = self._pixels((left, top, max(x for x, _ in points) - left, max(y for _, y in points) - top))
        moved = tuple((round(x - left, 2), round(y - top, 2)) for x, y in points)
        image = self._cached(("polygon", area.size, color, moved), self._smooth(
            area.size, color, lambda large, zoom: p.draw.polygon(large, color, [(x * zoom, y * zoom) for x, y in moved])))
        self.surface.blit(image, area)

    def _font(self, size, bold):
        pixels = max(1, round(size * self.scale))
        return self._cached(("font", pixels, bold), lambda: loadFont(pixels, bold))

    def textWidth(self, text, size, bold=False):
        return self._font(size, bold).size(text)[0] / self.scale

    def shorten(self, text, size, width, bold=False):
        """Cuts off the end of a text that is too wide."""
        def cut():
            start = text[:200]
            if start == text and self.textWidth(text, size, bold) <= width:
                return text
            while start and self.textWidth(start + "\u2026", size, bold) > width:
                start = start[:-1]
            return start.rstrip() + "\u2026"
        return self._cached(("shortened", text, size, width, bold), cut)

    def text(self, text, size, color, bold=False, **position):
        """Draws text placed by any pygame rect attribute, e.g. center=(x, y) or topleft=(x, y)."""
        image = self._cached(("text", text, size, color, bold),
                             lambda: self._font(size, bold).render(text, True, color))
        (name, (x, y)), = position.items()
        self.surface.blit(image, image.get_rect(**{name: (round(x * self.scale), round(y * self.scale))}))

    def piece(self, piece, center, size):
        pixels = round(size * self.scale)
        image = self._cached(("piece", piece, pixels),
                             lambda: p.transform.smoothscale(pieceImage(piece), (pixels, pixels)))
        place = image.get_rect(center=(round(center[0] * self.scale), round(center[1] * self.scale)))
        self.surface.blit(image, place)

    @contextlib.contextmanager
    def clip(self, rect):
        """Cuts off anything drawn outside rect."""
        before = self.surface.get_clip()
        self.surface.set_clip(self._pixels(rect))
        try:
            yield
        finally:
            self.surface.set_clip(before)
