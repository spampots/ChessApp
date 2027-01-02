"""The analysis board: explore a position freely while the engine shows what it thinks."""
import pygame as p

from engine.board import GameState
from engine.notation import san
from gui import clipboard, theme
from gui.board_view import BoardView, buttonGrid
from gui.files import savePgn
from gui.move_list import MoveList
from gui.theme import drawButton
from gui.window import BOARD, PANEL

LINE_COUNT = 3     # best moves to show
SHOWN_MOVES = 8    # of each line
REFRESH_MS = 100   # reading faster-changing numbers is impossible anyway
DEEPEST = 64       # the engine stops there by itself (MAX_DEPTH in cpp/src/search.h)

ENGINE_CARD = p.Rect(PANEL.x, PANEL.y, PANEL.width, 184)
MOVES = p.Rect(PANEL.x, ENGINE_CARD.bottom + 34, PANEL.width, 338)  # the status goes in between
EVALUATION_BAR = p.Rect(BOARD.x - 15, BOARD.y, 8, BOARD.height)


def scoreText(line, whiteToMove):
    """The score from White's side, as chess programs show it: +0.35, or -M3 if Black mates in 3."""
    sign = 1 if whiteToMove else -1
    if line.mate is not None:
        return f"{'-' if line.mate * sign < 0 else ''}M{abs(line.mate)}"
    return f"{line.cp * sign / 100:+.2f}"


def whiteShare(line, whiteToMove):
    """How much of the evaluation bar is White's, from 0 to 1."""
    if line.mate is not None:
        whiteWins = (line.mate > 0) == whiteToMove
        return 1.0 if whiteWins else 0.0
    return 1 / (1 + 10 ** (-(line.cp if whiteToMove else -line.cp) / 400))


def countText(count):
    """A large number in a few characters: 950, 12.3k, 4.5M."""
    for size, unit in ((10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "k")):
        if count >= size:
            return f"{count / size:.1f}{unit}"
    return str(count)


def movesText(gs, pv):
    """The start of a line of UCI moves, in the usual notation."""
    gs, words = GameState(gs.getFen()), []
    for i, text in enumerate(pv[:SHOWN_MOVES]):
        moves = gs.getValidMoves()
        move = next((m for m in moves if m.uci() == text), None)
        if move is None:
            break
        if gs.whiteToMove:
            words.append(f"{gs.fullmoveNumber}.")
        elif i == 0:
            words.append(f"{gs.fullmoveNumber}...")
        words.append(san(gs, move, moves))
        gs.makeMove(move)
    return " ".join(words)


class AnalysisScreen(BoardView):
    def __init__(self, screen, analysis, engine, flipped, settings, leaveLabel="Menu"):
        super().__init__(screen, analysis, flipped)
        self.engine = engine
        self.settings = settings
        self.stopped = False    # the player switched the engine off
        self.hidden = False     # the window is minimized
        self.position = None    # the position the engine was last given
        self.searched = False   # it was also told to search it
        self.opening = ""
        self.whiteShare = 0.5   # the evaluation bar, which moves gradually to its new place
        self.lines = []         # the engine's best Lines at the last refresh, best first
        self.shown = []         # (score, whether White is ahead, moves) for each of them
        self.nextRefresh = 0
        self.moveList = MoveList(MOVES)
        self.stopButton = p.Rect(ENGINE_CARD.right - 86, ENGINE_CARD.y + 14, 72, 30)
        self.buttons = buttonGrid([
            ("|<", lambda: self.goTo(0)), ("<", self.back),
            (">", self.forward), (">|", lambda: self.goTo(len(self.game.moves)))],
            top=MOVES.bottom + 12, columns=4)
        self.buttons += buttonGrid([("Load PGN", lambda: self.ask("game")), ("Play from here", self.playFromHere)],
                                   top=MOVES.bottom + 56, columns=2)
        self.buttons += buttonGrid([
            ("Set position", lambda: self.ask("position")), ("Copy FEN", self.copyFen), ("Save PGN", self.save),
            ("Flip board", self.flip), ("Settings", lambda: self.ask("settings")), (leaveLabel, self.leave)],
            top=MOVES.bottom + 100)

    @property
    def stats(self):
        """The best line, or None if there is none yet."""
        return self.lines[0] if self.lines else None

    # ---- Actions ----

    def goTo(self, cursor):
        self.letGo()
        self.game.goTo(cursor)

    def back(self):
        self.goTo(self.game.cursor - 1)

    def forward(self):
        self.goTo(self.game.cursor + 1)

    def toggleEngine(self):
        if self.engine.thinking:
            self.engine.cancel()
            self.stopped = True
        else:
            self.stopped = self.searched = False

    def playFromHere(self):
        if self.game.result:
            self.notify("The game is already over in this position")
        else:
            self.ask("play")

    def copyFen(self):
        self.notify("FEN copied" if clipboard.copy(self.game.gs.getFen()) else "Could not reach the clipboard")

    def save(self):
        self.notify(savePgn(self.game, self.game.tags))

    def setPosition(self, analysis):
        self.letGo()
        self.game = analysis

    def searchAgain(self):
        """For when the engine was used for something else, or its settings have changed."""
        self.engine.cancel()
        self.position = None

    def handleEvent(self, e):
        if e.type == p.WINDOWMINIMIZED:
            self.hidden = True
        elif e.type in (p.WINDOWRESTORED, p.WINDOWMAXIMIZED):
            self.hidden = False
        super().handleEvent(e)

    def keyPressed(self, key):
        actions = {p.K_LEFT: self.back, p.K_RIGHT: self.forward, p.K_SPACE: self.toggleEngine,
                   p.K_HOME: lambda: self.goTo(0), p.K_END: lambda: self.goTo(len(self.game.moves))}
        if key in actions:
            actions[key]()

    def panelClicked(self, pos):
        if self.stopButton.collidepoint(pos):
            self.toggleEngine()
        elif (index := self.moveList.moveAt(pos)) is not None:
            self.goTo(index + 1)

    # ---- Engine ----

    def update(self):
        """Keeps the engine on the position shown, and collects what it says."""
        position = (self.game.startFen, tuple(self.game.uciMoves()))
        if self.hidden:
            # Nobody is looking, so don't use the processor. Start again afterwards.
            self.engine.cancel()
            self.searched = False
            return
        if position != self.position:
            self.position, self.searched = position, False
            self.lines, self.shown, self.nextRefresh = [], [], 0
            self.engine.setPosition(*position)
        if self.game.validMoves and not self.searched and not self.stopped:
            self.searched = True
            self.engine.startAnalysis(self.settings.analysisLimit(), LINE_COUNT)
        finished = self.engine.poll()
        if self.engine.opening is not None:
            self.opening = self.engine.opening
        now = p.time.get_ticks()
        if finished or (self.engine.thinking and self.engine.lines and now >= self.nextRefresh):
            self.nextRefresh = now + REFRESH_MS
            self.refresh()

    def refresh(self):
        # While the engine is between depths, a move can have a new place and still be in its old one.
        self.lines, first = [], set()
        for _, line in sorted(self.engine.lines.items()):
            if line.pv[0] not in first:
                self.lines.append(line)
                first.add(line.pv[0])
        white = self.game.gs.whiteToMove
        self.shown = [(scoreText(line, white), whiteShare(line, white) >= 0.5,
                       self.asManyAsFit(movesText(self.game.gs, line.pv))) for line in self.lines]

    def asManyAsFit(self, moves):
        while self.screen.textWidth(moves, 14) > ENGINE_CARD.width - 96:
            moves = moves.rpartition(" ")[0]
        last = moves.rpartition(" ")[2]
        return moves.removesuffix(" " + last) if last.endswith(".") else moves  # no number without its move

    def statusText(self):
        if notice := self.noticeText():
            return notice
        if not self.game.validMoves or (self.game.result and not self.stats):
            return self.game.resultText()
        side = "White" if self.game.gs.whiteToMove else "Black"
        if self.engine.thinking:
            return f"{side} to move, analysing..."
        if self.stopped or not self.stats:
            return f"{side} to move, engine is off"
        if self.stats.mate is not None:
            return f"{side} to move, found mate"
        if self.stats.depth == DEEPEST:
            return f"{side} to move, nothing left to search"
        limit = {"continuous": f"paused after {self.settings.pauseMinutes} min",
                 "depth": f"reached depth {self.stats.depth}", "time": f"analysed for {self.settings.seconds} s"}
        return f"{side} to move, {limit[self.settings.analysis]}"

    # ---- Drawing ----

    def targetShare(self):
        if not self.game.validMoves and self.game.result:
            return {"w": 1.0, "b": 0.0, None: 0.5}[self.game.result[0]]
        # Keep the last value until the engine has looked at the new position.
        return whiteShare(self.stats, self.game.gs.whiteToMove) if self.stats else self.whiteShare

    def animating(self):
        return abs(self.targetShare() - self.whiteShare) > 0.002

    def draw(self):
        self.whiteShare += (self.targetShare() - self.whiteShare) * 0.2
        super().draw()

    def drawTargets(self):
        super().drawTargets()
        if not self.selected:
            self.drawBestMoves()

    def drawBestMoves(self):
        """An arrow for the best move, and thinner ones for others that are nearly as good."""
        shares = [whiteShare(line, True) for line in self.lines]  # as if White were to move, whoever is
        for i, line in reversed(list(enumerate(self.lines))):
            worse = max(0, shares[0] - shares[i])
            move = next((m for m in self.game.validMoves if m.uci() == line.pv[0]), None)
            if move and worse < 0.1:
                self.drawArrow((move.startRow, move.startCol), (move.endRow, move.endCol),
                               theme.GOOD_MOVE if i else theme.BEST_MOVE, round(9 - 50 * worse) if i else 13)

    def drawPanel(self):
        self.drawEvaluationBar(EVALUATION_BAR)
        self.drawEngine(ENGINE_CARD)
        self.screen.text(self.statusText(), 14, theme.MUTED_TEXT,
                         center=(PANEL.centerx, (ENGINE_CARD.bottom + MOVES.top) // 2))
        self.moveList.draw(self.screen, self.game.notation, self.game.cursor - 1, self.opening,
                           self.game.firstMoveNumber(), self.game.blackMovesFirst())
        super().drawPanel()

    def drawEvaluationBar(self, rect):
        """The more of it is white, the better White stands. White's part is on White's side of the board."""
        if self.stopped and not self.stats:  # nothing is known about this position
            self.screen.rect(theme.SURFACE, rect, radius=4)
            return
        self.screen.rect(theme.BLACK_AHEAD, rect, radius=4)
        height = round(rect.height * self.whiteShare)
        if height >= 8:
            top = rect.y if self.flipped else rect.bottom - height
            self.screen.rect(theme.WHITE_AHEAD, (rect.x, top, rect.width, height), radius=4)

    def drawEngine(self, rect):
        """The evaluation, how hard the engine is working, and the best lines."""
        self.screen.rect(theme.SURFACE, rect, radius=theme.RADIUS)
        left = rect.x + 16
        if self.game.validMoves:
            score = self.shown[0][0] if self.shown else "..." if self.engine.thinking else "-"
            drawButton(self.screen, "Stop" if self.engine.thinking else "Start", self.stopButton, 13,
                       theme.PLAIN if self.engine.thinking else theme.MAIN)
        else:  # checkmate or stalemate
            score = {"w": "1-0", "b": "0-1", None: "\u00bd-\u00bd"}[self.game.result[0]]
        self.screen.text(score, 28, theme.TEXT, bold=True, midleft=(left, rect.y + 30))
        if self.stats:
            text = (f"Depth {self.stats.depth}  \u00b7  {countText(self.stats.nodes)} positions  \u00b7  "
                    f"{countText(self.stats.nps)}/s")
            self.screen.text(text, 13, theme.MUTED_TEXT, midleft=(left, rect.y + 62))
        for i, (lineScore, whiteAhead, moves) in enumerate(self.shown):
            y = rect.y + 94 + i * 31
            chip = p.Rect(left, y - 11, 54, 23)
            self.screen.rect(theme.WHITE_AHEAD if whiteAhead else theme.BLACK_AHEAD, chip, radius=6)
            self.screen.text(lineScore, 13, theme.BLACK_AHEAD if whiteAhead else theme.WHITE_AHEAD, bold=True,
                             center=chip.center)
            self.screen.text(moves, 14, theme.TEXT, midleft=(chip.right + 10, y))
