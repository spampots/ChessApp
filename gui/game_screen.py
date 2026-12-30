"""The board and side panel for one game, and turning clicks and keys into moves."""
import pygame as p

from gui import theme
from gui.theme import ICON, IMAGE, drawButton, drawText
from gui.window import BOARD_SIZE, HEIGHT, MAX_FPS, SQ_SIZE, WIDTH, mousePos, show

ANIMATION_FRAMES = 12
ROW_HEIGHT = 31  # of the move list

PANEL = p.Rect(BOARD_SIZE + 16, 16, WIDTH - BOARD_SIZE - 32, HEIGHT - 32)


class GameScreen:
    def __init__(self, screen, game, engine, flipped):
        self.screen = screen
        self.game = game
        self.engine = engine
        self.flipped = flipped    # True puts Black at the bottom
        self.selected = None      # (row, col) of the chosen piece
        self.dragPos = None       # where the mouse is holding the chosen piece
        self.wasSelected = False  # the piece was already chosen before this click
        self.promotion = None     # the four moves to choose from while promoting
        self.finished = False     # the player went back to the menu

        width = (PANEL.width - 10) // 2
        actions = [("Take back", self.undo), ("Flip board", self.flip),
                   ("Restart", self.restart), ("Menu", self.leave)]
        self.buttons = [(label, p.Rect(PANEL.x + (i % 2) * (width + 10), 566 + (i // 2) * 50, width, 40), action)
                        for i, (label, action) in enumerate(actions)]

    # ---- Actions ----

    def undo(self):
        self._stopAndReset()
        self.game.undo()

    def restart(self):
        self._stopAndReset()
        self.game.restart()

    def flip(self):
        self.flipped = not self.flipped

    def leave(self):
        self.finished = True

    def _stopAndReset(self):
        if self.engine:
            self.engine.cancel()
        self.selected = self.dragPos = self.promotion = None

    # ---- Input ----

    def squareAt(self, pos):
        """The (row, col) under a point, or None outside the board."""
        if not (0 <= pos[0] < BOARD_SIZE and 0 <= pos[1] < BOARD_SIZE):
            return None
        r, c = pos[1] // SQ_SIZE, pos[0] // SQ_SIZE
        return (7 - r, 7 - c) if self.flipped else (r, c)

    def squareRect(self, r, c):
        if self.flipped:
            r, c = 7 - r, 7 - c
        return p.Rect(c * SQ_SIZE, r * SQ_SIZE, SQ_SIZE, SQ_SIZE)

    def handleEvent(self, e):
        if e.type == p.KEYDOWN:
            if e.key == p.K_ESCAPE and self.promotion:
                self.selected = self.promotion = None
            elif e.key == p.K_ESCAPE:
                self.leave()
            elif e.key == p.K_LEFT:
                self.undo()
            elif e.key == p.K_r:
                self.restart()
            elif e.key == p.K_f:
                self.flip()
        elif e.type == p.MOUSEBUTTONDOWN and e.button == 1:
            self.mouseDown(e.pos)
        elif e.type == p.MOUSEMOTION and self.dragPos:
            self.dragPos = e.pos
        elif e.type == p.MOUSEBUTTONUP and e.button == 1:
            self.mouseUp(e.pos)

    def mouseDown(self, pos):
        for _, rect, action in self.buttons:
            if rect.collidepoint(pos):
                action()
                return
        if self.promotion:
            for move, rect in zip(self.promotion, self.promotionRects()):
                if rect.collidepoint(pos):
                    self.playMove(move)
                    return
            self.selected = self.promotion = None
            return
        square = self.squareAt(pos)
        if square is None or not self.game.humanToMove():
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

    def tryMove(self, square, animate):
        """Moves the chosen piece to a square if that is legal. Returns whether it was."""
        moves = self.game.movesBetween(self.selected, square)
        if len(moves) > 1:
            self.promotion = moves
        elif moves:
            self.playMove(moves[0], animate)
        return bool(moves)

    # ---- Playing ----

    def playMove(self, move, animate=True):
        self.selected = self.dragPos = self.promotion = None
        self.game.play(move)
        if animate:
            self.animateMove(move)

    def update(self):
        """Starts the engine when it is its turn, and plays its move when it is ready."""
        if not self.game.engineToMove():
            return
        if not self.engine.thinking:
            self.engine.startThinking(self.game.uciMoves(), self.game.engineLimit)
        elif reply := self.engine.poll():
            self.animateMove(self.game.playUci(reply, self.engine.opening))

    # ---- Drawing the board ----

    def draw(self):
        self.screen.fill(theme.BACKGROUND)
        self.drawBoard()
        self.drawHighlights()
        self.drawPieces(hidden=self.selected if self.dragPos else None)
        self.drawTargets()
        self.drawPanel()
        if self.dragPos:
            r, c = self.selected
            image = IMAGE[self.game.gs.board[r][c]]
            self.screen.blit(image, image.get_rect(center=self.dragPos))
        if self.promotion:
            self.drawPromotion()

    def squareColor(self, r, c):
        return theme.LIGHT_SQUARE if (r + c) % 2 == 0 else theme.DARK_SQUARE

    def drawBoard(self):
        for r in range(8):
            for c in range(8):
                p.draw.rect(self.screen, self.squareColor(r, c), self.squareRect(r, c))
        # Ranks down the left edge and files along the bottom, whichever way up the board is.
        for i in range(8):
            r, c = self.squareAt((0, i * SQ_SIZE))
            drawText(self.screen, str(8 - r), 15, self.squareColor(r, c + 1), bold=True,
                     topleft=(4, i * SQ_SIZE + 2))
            r, c = self.squareAt((i * SQ_SIZE, BOARD_SIZE - 1))
            drawText(self.screen, "abcdefgh"[c], 15, self.squareColor(r, c + 1), bold=True,
                     bottomright=((i + 1) * SQ_SIZE - 5, BOARD_SIZE - 2))

    def tint(self, square, color):
        surface = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
        surface.fill(color)
        self.screen.blit(surface, self.squareRect(*square))

    def drawHighlights(self):
        """Marks the last move, the chosen piece and a king in check."""
        gs = self.game.gs
        if gs.movelog:
            last = gs.movelog[-1]
            self.tint((last.startRow, last.startCol), (250, 210, 60, 110))
            self.tint((last.endRow, last.endCol), (250, 210, 60, 150))
        if self.selected:
            self.tint(self.selected, (90, 140, 220, 150))
        if gs.inCheck():
            self.tint(gs.whiteKingLocation if gs.whiteToMove else gs.blackKingLocation, (215, 50, 40, 170))

    def drawTargets(self):
        """A dot on each square the chosen piece can move to, or a ring around a piece it can take."""
        if not self.selected:
            return
        for move in self.game.movesFrom(self.selected):
            if move.isPawnPromotion and move.promotionChoice != 'Q':
                continue  # four moves share this square; mark it once
            surface = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
            center = (SQ_SIZE // 2, SQ_SIZE // 2)
            if move.pieceCaptured == "--":
                p.draw.circle(surface, (30, 50, 40, 110), center, SQ_SIZE // 7)
            else:
                p.draw.circle(surface, (30, 50, 40, 110), center, SQ_SIZE // 2 - 2, width=8)
            self.screen.blit(surface, self.squareRect(move.endRow, move.endCol))

    def drawPieces(self, hidden=None):
        for r in range(8):
            for c in range(8):
                piece = self.game.gs.board[r][c]
                if piece != '--' and (r, c) != hidden:
                    self.screen.blit(IMAGE[piece], self.squareRect(r, c))

    def promotionRects(self):
        left, top = (BOARD_SIZE - 4 * 130) // 2, (BOARD_SIZE - 130) // 2
        return [p.Rect(left + i * 130, top, 130, 130) for i in range(4)]

    def drawPromotion(self):
        shade = p.Surface((BOARD_SIZE, BOARD_SIZE), p.SRCALPHA)
        shade.fill((0, 0, 0, 120))
        self.screen.blit(shade, (0, 0))
        rects = self.promotionRects()
        p.draw.rect(self.screen, theme.LIGHT_SQUARE, rects[0].unionall(rects), border_radius=12)
        for move, rect in zip(self.promotion, rects):
            if rect.collidepoint(mousePos()):
                p.draw.rect(self.screen, theme.ACCENT, rect, border_radius=12)
            image = IMAGE[move.pieceMoved[0] + move.promotionChoice]
            self.screen.blit(image, image.get_rect(center=rect.center))

    def animateMove(self, move):
        """Slides the piece to its new square. The move has already been made on the board."""
        start, end = self.squareRect(move.startRow, move.startCol), self.squareRect(move.endRow, move.endCol)
        clock = p.time.Clock()
        for frame in range(1, ANIMATION_FRAMES + 1):
            self.screen.fill(theme.BACKGROUND)
            self.drawBoard()
            self.drawPieces(hidden=(move.endRow, move.endCol))
            # Keep a captured piece in place until the capturing piece arrives.
            if move.pieceCaptured != '--':
                capturedRow = move.startRow if move.isEnPassantMove else move.endRow
                self.screen.blit(IMAGE[move.pieceCaptured], self.squareRect(capturedRow, move.endCol))
            progress = frame / ANIMATION_FRAMES
            self.screen.blit(IMAGE[move.pieceMoved], (start.x + (end.x - start.x) * progress,
                                                      start.y + (end.y - start.y) * progress))
            self.drawPanel()
            show(self.screen)
            clock.tick(MAX_FPS)

    # ---- Drawing the side panel ----

    def drawPanel(self):
        top, bottom = ('w', 'b') if self.flipped else ('b', 'w')
        self.drawPlayer(top, PANEL.y)
        self.drawStatus(p.Rect(PANEL.x, PANEL.y + 92, PANEL.width, 48))
        self.drawMoves(p.Rect(PANEL.x, PANEL.y + 152, PANEL.width, 386))
        for label, rect, _ in self.buttons:
            drawButton(self.screen, label, rect, 18)
        self.drawPlayer(bottom, PANEL.bottom - 80)

    def drawPlayer(self, side, y):
        """A card with the player's name, the pieces they have taken and their material lead."""
        rect = p.Rect(PANEL.x, y, PANEL.width, 80)
        p.draw.rect(self.screen, theme.SURFACE, rect, border_radius=10)
        if self.game.result is None and self.game.sideToMove() == side:
            p.draw.rect(self.screen, theme.ACCENT, rect, width=2, border_radius=10)
        p.draw.circle(self.screen, (245, 245, 245) if side == 'w' else (20, 20, 20), (rect.x + 24, rect.y + 25), 9)
        p.draw.circle(self.screen, theme.MUTED_TEXT, (rect.x + 24, rect.y + 25), 9, width=1)
        drawText(self.screen, self.game.playerName(side), 21, theme.TEXT, bold=True,
                 midleft=(rect.x + 42, rect.y + 24))

        captured = self.game.capturedBy(side)
        if captured:
            # Black pieces are hard to see on the dark card, so put them on a lighter strip.
            strip = p.Rect(rect.x + 10, rect.y + 44, 12 + 13 * len(captured) + 14, 28)
            p.draw.rect(self.screen, theme.MUTED_TEXT, strip, border_radius=6)
            for i, piece in enumerate(captured):
                self.screen.blit(ICON[piece], (strip.x + 6 + i * 13, strip.y + 1))
        lead = self.game.materialLead(side)
        if lead > 0:
            drawText(self.screen, f"+{lead}", 18, theme.ACCENT, bold=True, midright=(rect.right - 12, rect.y + 24))

    def drawStatus(self, rect):
        over = self.game.result is not None
        p.draw.rect(self.screen, theme.ACCENT if over else theme.SURFACE, rect, border_radius=10)
        text = self.game.statusText()
        size = 18 if theme.font(18, over).size(text)[0] <= rect.width - 16 else 15
        drawText(self.screen, text, size, theme.BACKGROUND if over else theme.TEXT, bold=over, center=rect.center)

    def drawMoves(self, rect):
        p.draw.rect(self.screen, theme.SURFACE, rect, border_radius=10)
        notation = self.game.notation
        if not notation:
            drawText(self.screen, "No moves yet", 17, theme.MUTED_TEXT, center=rect.center)
            return
        top = rect.y + 8
        if opening := self.game.openingName():
            family, _, variation = opening.partition(": ")
            drawText(self.screen, family, 17, theme.TEXT, bold=True, topleft=(rect.x + 14, top))
            drawText(self.screen, variation, 15, theme.MUTED_TEXT, topleft=(rect.x + 14, top + 23))
            top += 50 if variation else 30

        rows = (rect.bottom - top) // ROW_HEIGHT
        firstRow = max(0, (len(notation) + 1) // 2 - rows)  # keep the latest moves in view
        for i in range(firstRow * 2, len(notation)):
            y = top + ROW_HEIGHT // 2 + (i // 2 - firstRow) * ROW_HEIGHT
            if i % 2 == 0:
                drawText(self.screen, f"{i // 2 + 1}.", 17, theme.MUTED_TEXT, midleft=(rect.x + 14, y))
            latest = i == len(notation) - 1
            drawText(self.screen, notation[i], 18, theme.ACCENT if latest else theme.TEXT, bold=latest,
                     midleft=(rect.x + (62 if i % 2 == 0 else 156), y))
