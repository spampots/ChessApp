"""A chessboard on screen: drawing it, and turning clicks and dragging into moves."""
import time

import pygame as p

from gui import theme
from gui.theme import drawButton
from gui.window import BOARD, MAX_FPS, PANEL, SQ_SIZE, mousePos

ANIMATION_FRAMES = 12
NOTICE_SECONDS = 4


def buttonGrid(actions, top, columns=3, height=36, gap=8):
    """Lays out buttons in rows across the side panel. Returns (label, rect, action) for each."""
    width = (PANEL.width - gap * (columns - 1)) / columns
    return [(label, p.Rect(round(PANEL.x + (i % columns) * (width + gap)), top + (i // columns) * (height + gap),
                           round(width), height), action)
            for i, (label, action) in enumerate(actions)]


class BoardView:
    """
    Shows game.gs and lets the player move its pieces when game.humanToMove().
    Subclasses add the side panel: self.buttons, drawPanel(), update() and more keys.
    """

    def __init__(self, screen, game, flipped):
        self.screen = screen
        self.game = game
        self.flipped = flipped    # True puts Black at the bottom
        self.selected = None      # (row, col) of the chosen piece
        self.dragPos = None       # where the mouse is holding the chosen piece
        self.wasSelected = False  # the piece was already chosen before this click
        self.promotion = None     # the four moves to choose from while promoting
        self.arrows = []          # drawn by the player: (start, end) squares, the same twice for a circle
        self.drawing = None       # the arrow being drawn, whose end is None outside the board
        self.finished = False     # the player went back to the menu
        self.request = None       # the name of another screen that the player asked for
        self.buttons = []         # (label, rect, action)
        self.pressed = None       # the button the mouse went down on
        self.notice = ("", 0)     # a short message, and when to stop showing it

    # ---- Actions ----

    def flip(self):
        self.flipped = not self.flipped

    def leave(self):
        self.finished = True

    def letGo(self):
        """Drops whatever the player was in the middle of, and their arrows."""
        self.selected = self.dragPos = self.promotion = self.drawing = None
        self.arrows = []

    def ask(self, screenName):
        self.letGo()
        self.request = screenName

    def notify(self, text):
        self.notice = (text, time.monotonic() + NOTICE_SECONDS)

    def noticeText(self):
        text, until = self.notice
        return text if time.monotonic() < until else ""

    # ---- Input ----

    def squareAt(self, pos):
        """The (row, col) under a point, or None outside the board."""
        if not BOARD.collidepoint(pos):
            return None
        r, c = (pos[1] - BOARD.y) // SQ_SIZE, (pos[0] - BOARD.x) // SQ_SIZE
        return (7 - r, 7 - c) if self.flipped else (r, c)

    def squareRect(self, r, c):
        if self.flipped:
            r, c = 7 - r, 7 - c
        return p.Rect(BOARD.x + c * SQ_SIZE, BOARD.y + r * SQ_SIZE, SQ_SIZE, SQ_SIZE)

    def handleEvent(self, e):
        if e.type == p.KEYDOWN:
            if e.key == p.K_ESCAPE:
                self.letGo()  # never leaves the game, which would lose it
            elif e.key == p.K_f:
                self.flip()
            else:
                self.keyPressed(e.key)
        elif e.type == p.MOUSEBUTTONDOWN and e.button == 1:
            self.mouseDown(e.pos)
        elif e.type == p.MOUSEBUTTONDOWN and e.button == 3:
            self.startArrow(self.squareAt(e.pos))
        elif e.type == p.MOUSEMOTION:
            if self.dragPos:
                self.dragPos = e.pos
            if self.drawing:
                self.drawing = self.drawing[0], self.squareAt(e.pos)
        elif e.type == p.MOUSEBUTTONUP and e.button == 3:
            self.finishArrow(self.squareAt(e.pos))
        elif e.type == p.MOUSEBUTTONUP and e.button == 1:
            pressed, self.pressed = self.pressed, None
            if pressed:
                _, rect, action = pressed
                if rect.collidepoint(e.pos):
                    action()
            else:
                self.mouseUp(e.pos)

    def keyPressed(self, key):
        """For keys that only some screens have."""

    def panelClicked(self, pos):
        """For clicks on the side panel, outside its buttons."""

    def mouseDown(self, pos):
        self.pressed = next((button for button in self.buttons if button[1].collidepoint(pos)), None)
        if self.pressed:
            return  # it acts when the mouse button is released
        if self.promotion:
            for move, rect in zip(self.promotion, self.promotionRects()):
                if rect.collidepoint(pos):
                    self.playMove(move)
                    return
            self.letGo()
            return
        square = self.squareAt(pos)
        if square is None:
            self.panelClicked(pos)
            return
        self.arrows = []
        if not self.game.humanToMove():
            return
        if self.selected and self.tryMove(square, animate=True):
            return
        self.wasSelected = square == self.selected
        if self.game.movesFrom(square):
            self.selected, self.dragPos = square, pos
        else:
            self.selected = None

    def mouseUp(self, pos):
        if not self.dragPos:
            return
        self.dragPos = None
        square = self.squareAt(pos)
        if square == self.selected:
            # A plain click: keep the piece chosen, or let go of it on a second click.
            if self.wasSelected:
                self.selected = None
        elif square:
            # Dropped somewhere it can't go: it returns to its square, still chosen.
            self.tryMove(square, animate=False)

    def startArrow(self, square):
        if self.dragPos:
            self.letGo()  # the other mouse button puts back the piece being dragged
        elif square and not self.promotion:
            self.drawing = square, square

    def finishArrow(self, square):
        """Keeps the arrow that was drawn. A second one like it removes both."""
        if self.drawing and square:
            arrow = self.drawing[0], square
            if arrow in self.arrows:
                self.arrows.remove(arrow)
            else:
                self.arrows.append(arrow)
        self.drawing = None

    def tryMove(self, square, animate):
        """Moves the chosen piece to a square if that is legal. Returns whether it was."""
        moves = self.game.movesBetween(self.selected, square)
        if len(moves) > 1:
            self.promotion = moves
        elif moves:
            self.playMove(moves[0], animate)
        return bool(moves)

    def playMove(self, move, animate=True):
        self.letGo()
        self.game.play(move)
        if animate:
            self.animateMove(move)

    # ---- Drawing ----

    def animating(self):
        """Whether something is moving, so the screen needs drawing again right away."""
        return False

    def draw(self):
        self.screen.clear()
        self.drawBoard()
        self.drawHighlights()
        self.drawPieces(hidden=self.selected if self.dragPos else None)
        self.drawTargets()
        self.drawArrows()
        self.drawPanel()
        if self.dragPos:
            r, c = self.selected
            self.screen.piece(self.game.gs.board[r][c], self.dragPos, SQ_SIZE * 1.1)
        if self.promotion:
            self.drawPromotion()

    def drawPanel(self):
        for label, rect, _ in self.buttons:
            drawButton(self.screen, label, rect, 14)

    def squareColor(self, r, c):
        return theme.LIGHT_SQUARE if (r + c) % 2 == 0 else theme.DARK_SQUARE

    def drawBoard(self):
        for r in range(8):
            for c in range(8):
                self.screen.rect(self.squareColor(r, c), self.squareRect(r, c))
        # Ranks down the left edge and files along the bottom, whichever way up the board is.
        for i in range(8):
            r, c = self.squareAt((BOARD.x, BOARD.y + i * SQ_SIZE))
            self.screen.text(str(8 - r), 13, self.squareColor(r, c + 1), bold=True,
                             topleft=(BOARD.x + 5, BOARD.y + i * SQ_SIZE + 3))
            r, c = self.squareAt((BOARD.x + i * SQ_SIZE, BOARD.bottom - 1))
            self.screen.text("abcdefgh"[c], 13, self.squareColor(r, c + 1), bold=True,
                             bottomright=(BOARD.x + (i + 1) * SQ_SIZE - 5, BOARD.bottom - 2))

    def tint(self, square, color):
        self.screen.rect(color, self.squareRect(*square))

    def drawHighlights(self):
        """Marks the last move, the chosen piece and a king in check."""
        gs = self.game.gs
        if gs.movelog:
            last = gs.movelog[-1]
            self.tint((last.startRow, last.startCol), theme.LAST_MOVE)
            self.tint((last.endRow, last.endCol), theme.LAST_MOVE)
        if self.selected:
            self.tint(self.selected, theme.CHOSEN)
        if gs.inCheck():
            self.tint(gs.whiteKingLocation if gs.whiteToMove else gs.blackKingLocation, theme.CHECK)

    def drawTargets(self):
        """A dot on each square the chosen piece can move to, or a ring around a piece it can take."""
        if not self.selected:
            return
        for move in self.game.movesFrom(self.selected):
            if move.isPawnPromotion and move.promotionChoice != 'Q':
                continue  # four moves share this square; mark it once
            center = self.squareRect(move.endRow, move.endCol).center
            if move.pieceCaptured == "--":
                self.screen.circle(theme.TARGET, center, 14)
            else:
                self.screen.circle(theme.TARGET, center, SQ_SIZE // 2 - 2, border=7)

    def drawPieces(self, hidden=None):
        for r in range(8):
            for c in range(8):
                piece = self.game.gs.board[r][c]
                if piece != '--' and (r, c) != hidden:
                    self.screen.piece(piece, self.squareRect(r, c).center, SQ_SIZE)

    def promotionRects(self):
        left, top = BOARD.centerx - 2 * 116, BOARD.centery - 58
        return [p.Rect(left + i * 116, top, 116, 116) for i in range(4)]

    def drawPromotion(self):
        self.screen.rect((12, 14, 18, 150), BOARD)
        rects = self.promotionRects()
        self.screen.rect(theme.LIGHT_SQUARE, rects[0].unionall(rects).inflate(16, 16), radius=theme.RADIUS)
        for move, rect in zip(self.promotion, rects):
            if rect.collidepoint(mousePos()):
                self.screen.pointing = True
                self.screen.rect(theme.ACCENT, rect, radius=10)
            self.screen.piece(move.pieceMoved[0] + move.promotionChoice, rect.center, 104)

    def animateMove(self, move):
        """Slides the piece to its new square. The move has already been made on the board."""
        start = p.Vector2(self.squareRect(move.startRow, move.startCol).center)
        end = p.Vector2(self.squareRect(move.endRow, move.endCol).center)
        clock = p.time.Clock()
        for frame in range(1, ANIMATION_FRAMES + 1):
            self.screen.clear()
            self.drawBoard()
            self.drawPieces(hidden=(move.endRow, move.endCol))
            # Keep a captured piece in place until the capturing piece arrives.
            if move.pieceCaptured != '--':
                capturedRow = move.startRow if move.isEnPassantMove else move.endRow
                self.screen.piece(move.pieceCaptured, self.squareRect(capturedRow, move.endCol).center, SQ_SIZE)
            progress = 1 - (1 - frame / ANIMATION_FRAMES) ** 3  # fast at first, then slowing down
            self.screen.piece(move.pieceMoved, start.lerp(end, progress), SQ_SIZE)
            self.drawPanel()
            self.screen.show()
            clock.tick(MAX_FPS)

    def drawArrow(self, start, end, color, width=13):
        """An arrow from one square to another. It starts beside the piece, so as not to cover it."""
        a, b = p.Vector2(self.squareRect(*start).center), p.Vector2(self.squareRect(*end).center)
        along = (b - a).normalize()
        side = p.Vector2(-along.y, along.x)
        a += along * 30
        neck = b - along * (15 + width)  # where the head begins
        shaft, head = side * width / 2, side * (6 + width)
        self.screen.polygon(color, [a + shaft, neck + shaft, neck + head, b, neck - head, neck - shaft, a - shaft])

    def drawArrows(self):
        """What the player has drawn, and is drawing."""
        for start, end in self.arrows + ([self.drawing] if self.drawing else []):
            if start == end:
                self.screen.circle(theme.DRAWN, self.squareRect(*start).center, SQ_SIZE // 2 - 2, border=5)
            elif end:
                self.drawArrow(start, end, theme.DRAWN)
