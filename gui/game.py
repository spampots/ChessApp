"""One game in progress: who plays which side, the moves so far and the result."""
from engine.board import GameState
from engine.notation import san
from engine.rules import gameResult

PIECE_VALUE = {'p': 1, 'N': 3, 'B': 3, 'R': 5, 'Q': 9, 'K': 0}


class Game:
    def __init__(self, humans, engineLimit="movetime 1000", engineName="Engine"):
        """humans: the sides people play, "w", "b", "wb" or "". The engine plays the rest."""
        self.humans = humans
        self.engineLimit = engineLimit
        self.engineName = engineName
        self.restart()

    def restart(self):
        self.gs = GameState()
        self.notation = []  # the moves so far, as shown in the move list
        self.openings = []  # the opening's name after each move, "" if not known yet
        self._refresh()

    def _refresh(self):
        self.validMoves = self.gs.getValidMoves()
        self.result = gameResult(self.gs, self.validMoves)

    def sideToMove(self):
        return 'w' if self.gs.whiteToMove else 'b'

    def humanToMove(self):
        return self.result is None and self.sideToMove() in self.humans

    def engineToMove(self):
        return self.result is None and self.sideToMove() not in self.humans

    def movesFrom(self, square):
        return [m for m in self.validMoves if (m.startRow, m.startCol) == square]

    def movesBetween(self, start, end):
        """Usually one move, but four when a pawn promotes (one per piece)."""
        return [m for m in self.movesFrom(start) if (m.endRow, m.endCol) == end]

    def play(self, move, opening=""):
        """opening: the opening's name if the engine just recognized it."""
        self.openings.append(opening or self.openingName())
        self.notation.append(san(self.gs, move, self.validMoves))
        self.gs.makeMove(move)
        self._refresh()

    def playUci(self, text, opening=""):
        """Plays a move given in UCI notation and returns it."""
        move = next(m for m in self.validMoves if m.uci() == text)
        self.play(move, opening)
        return move

    def openingName(self):
        return self.openings[-1] if self.openings else ""

    def undo(self):
        """Takes back the last move. Against the engine, goes back to the player's own turn."""
        if not self.humans or not self.gs.movelog:
            return
        self._undoOne()
        while self.gs.movelog and self.sideToMove() not in self.humans:
            self._undoOne()
        self._refresh()

    def _undoOne(self):
        self.gs.undoMove()
        self.notation.pop()
        self.openings.pop()

    def uciMoves(self):
        return [m.uci() for m in self.gs.movelog]

    def playerName(self, side):
        if side not in self.humans:
            return self.engineName
        if len(self.humans) == 1:
            return "You"
        return "White" if side == 'w' else "Black"

    def capturedBy(self, side):
        """The enemy pieces this side has taken, most valuable first."""
        taken = [m.pieceCaptured for m in self.gs.movelog
                 if m.pieceCaptured != "--" and m.pieceMoved[0] == side]
        return sorted(taken, key=lambda piece: -PIECE_VALUE[piece[1]])

    def materialLead(self, side):
        """How many pawns' worth of pieces this side is ahead by (negative if behind)."""
        return sum(PIECE_VALUE[square[1]] * (1 if square[0] == side else -1)
                   for row in self.gs.board for square in row if square != "--")

    def statusText(self):
        if self.result:
            winner, reason = self.result
            if winner is None:
                return f"Draw by {reason}"
            return f"{'White' if winner == 'w' else 'Black'} wins by {reason}"
        if self.engineToMove() and self.humans:
            return "Engine is thinking..."
        if len(self.humans) == 1:
            text = "Your turn"
        else:
            text = "White to move" if self.gs.whiteToMove else "Black to move"
        return text + (" (check)" if self.gs.inCheck() else "")
