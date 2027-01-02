"""The scrolling list of moves in the side panel."""
import pygame as p

from gui import theme

ROW_HEIGHT = 32


class MoveList:
    def __init__(self, rect):
        self.rect = rect
        self.places = []  # (rect, index) of each move on screen, for clicks

    def moveAt(self, pos):
        """The index of the move under a point, or None."""
        return next((i for rect, i in self.places if rect.collidepoint(pos)), None)

    def draw(self, screen, notation, current, opening="", firstNumber=1, blackFirst=False):
        """
        current: index of the move to highlight and keep in view (-1 for none).
        firstNumber, blackFirst: where the numbering starts, for games that don't
        begin at the starting position.
        """
        rect, self.places = self.rect, []
        screen.rect(theme.SURFACE, rect, radius=theme.RADIUS)
        top = rect.y + 10
        if opening:
            family, _, variation = opening.partition(": ")
            screen.text(family, 17, theme.TEXT, bold=True, topleft=(rect.x + 16, top + 2))
            screen.text(variation, 14, theme.MUTED_TEXT, topleft=(rect.x + 16, top + 26))
            top += 56 if variation else 36
        if not notation:
            screen.text("No moves yet", 15, theme.MUTED_TEXT, center=rect.center)
            return

        shift = 1 if blackFirst else 0  # an empty place for White's missing move
        visible = (rect.bottom - 6 - top) // ROW_HEIGHT
        rows = (len(notation) + shift + 1) // 2
        currentRow = (max(current, 0) + shift) // 2
        firstRow = max(0, min(currentRow - visible // 2, rows - visible))
        for i, text in enumerate(notation):
            row, column = divmod(i + shift, 2)
            if not firstRow <= row < firstRow + visible:
                continue
            y = top + ROW_HEIGHT // 2 + (row - firstRow) * ROW_HEIGHT
            if column == 0 or i == 0:
                screen.text(f"{firstNumber + row}.", 15, theme.MUTED_TEXT, midleft=(rect.x + 16, y))
            place = p.Rect(rect.x + 58 + column * 146, y - 14, 140, 28)
            if i == current:
                screen.rect(theme.BUTTON, place, radius=7)
            screen.text(text, 16, theme.ACCENT if i == current else theme.TEXT, bold=True, midleft=(place.x + 10, y))
            self.places.append((place, i))
