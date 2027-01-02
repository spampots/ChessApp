"""The screen for playing a game: the board, both players, the moves and the buttons."""
import time

import pygame as p

from gui import theme
from gui.board_view import BoardView, buttonGrid
from gui.files import savePgn
from gui.move_list import MoveList
from gui.window import PANEL

# The engine takes at least this long over every move, so that a game has a steady pace.
# Its answer is often ready at once: at the easy levels, from the book and in endgames.
MIN_MOVE_SECONDS = 1.0


class GameScreen(BoardView):
    def __init__(self, screen, game, engine, flipped, leaveLabel="Menu"):
        super().__init__(screen, game, flipped)
        self.engine = engine
        self.reply = None     # the engine's move, while it waits to be played
        self.replyTime = 0    # when it may be played
        self.moveList = MoveList(p.Rect(PANEL.x, PANEL.y + 124, PANEL.width, 432))
        self.buttons = buttonGrid([
            ("Take back", self.undo), ("Analyse", self.analyse), ("Flip board", self.flip),
            ("Restart", self.restart), ("Save PGN", self.save), (leaveLabel, self.leave)], top=PANEL.y + 566)

    # ---- Actions ----

    def undo(self):
        self._stopAndReset()
        self.game.undo()

    def restart(self):
        self._stopAndReset()
        self.game.restart()

    def analyse(self):
        self._stopAndReset()
        self.ask("analysis")

    def save(self):
        self.notify(savePgn(self.game, self.game.pgnTags()))

    def _stopAndReset(self):
        if self.engine:
            self.engine.cancel()
        self.reply = None
        self.letGo()

    def keyPressed(self, key):
        if key == p.K_LEFT:
            self.undo()
        elif key == p.K_r:
            self.restart()

    # ---- Playing ----

    def update(self):
        """Starts the engine when it is its turn, and plays its move when it is ready and not too early."""
        if not self.game.engineToMove():
            return
        if self.reply is None and not self.engine.thinking:
            self.engine.startThinking(self.game.startFen, self.game.uciMoves(), self.game.engineLimit,
                                      self.game.level)
            self.replyTime = time.monotonic() + MIN_MOVE_SECONDS
        elif self.reply is None:
            self.reply = self.engine.poll()
        if self.reply and time.monotonic() >= self.replyTime:
            reply, self.reply = self.reply, None
            self.letGo()
            self.animateMove(self.game.playUci(reply, self.engine.opening))

    # ---- Drawing the side panel ----

    def drawPanel(self):
        top, bottom = ('w', 'b') if self.flipped else ('b', 'w')
        self.drawPlayer(top, PANEL.y)
        self.drawStatus(PANEL.y + 100)
        self.moveList.draw(self.screen, self.game.notation, len(self.game.notation) - 1, self.game.openingName(),
                           self.game.firstMoveNumber(), self.game.blackMovesFirst())
        super().drawPanel()
        self.drawPlayer(bottom, PANEL.bottom - 80)

    def drawPlayer(self, side, y):
        """A card with the player's name, the pieces they have taken and their material lead."""
        rect = p.Rect(PANEL.x, y, PANEL.width, 80)
        toMove = self.game.result is None and self.game.sideToMove() == side
        self.screen.rect(theme.SURFACE, rect, radius=theme.RADIUS)
        if toMove:
            self.screen.rect(theme.ACCENT, (rect.x, rect.y + 18, 4, rect.height - 36), radius=2)
        self.screen.rect(theme.LIGHT_SQUARE if side == 'b' else theme.DARK_SQUARE,
                         (rect.x + 16, rect.y + 16, 48, 48), radius=10)
        self.screen.piece(side + "K", (rect.x + 40, rect.y + 40), 44)

        captured = self.game.capturedBy(side)
        self.screen.text(self.game.playerName(side), 17, theme.TEXT, bold=True,
                         midleft=(rect.x + 78, rect.y + (27 if captured else 40)))
        if captured:
            strip = p.Rect(rect.x + 76, rect.y + 43, 12 * len(captured) + 16, 25)
            self.screen.rect(theme.CAPTURED, strip, radius=7)
            for i, piece in enumerate(captured):
                self.screen.piece(piece, (strip.x + 14 + i * 12, strip.centery), 23)
        lead = self.game.materialLead(side)
        if lead > 0:
            self.screen.text(f"+{lead}", 16, theme.ACCENT, bold=True, midright=(rect.right - 18, rect.y + 27))

    def drawStatus(self, y):
        notice = self.noticeText()
        over = self.game.result is not None and not notice
        text = notice or self.game.statusText()
        if over:
            self.screen.rect(theme.ACCENT, (PANEL.x, y - 14, PANEL.width, 30), radius=9)
        self.screen.text(text, 15, theme.BACKGROUND if over else theme.MUTED_TEXT, bold=over, center=(PANEL.centerx, y + 1))
