"""A game in progress, and a position being analysed."""
from engine.board import STARTING_FEN, GameState
from engine.notation import RESULTS, findSan, mainLine, san
from engine.rules import gameResult

PIECE_VALUE = {'p': 1, 'N': 3, 'B': 3, 'R': 5, 'Q': 9, 'K': 0}


def playersText(tags):
    """Both names, or "" if neither is known. tags: as in a PGN file."""
    names = [tags.get(side) or "?" for side in ("White", "Black")]
    return "" if names == ["?", "?"] else " \u2013 ".join(names)


class Position:
    """A board with its legal moves and result: what the board on screen needs to know."""

    def __init__(self, startFen=STARTING_FEN):
        self.startFen = startFen
        self.gs = GameState(startFen)
        self._refresh()

    def _refresh(self):
        self.validMoves = self.gs.getValidMoves()
        self.result = gameResult(self.gs, self.validMoves)

    def sideToMove(self):
        return 'w' if self.gs.whiteToMove else 'b'

    def movesFrom(self, square):
        return [m for m in self.validMoves if (m.startRow, m.startCol) == square]

    def movesBetween(self, start, end):
        """Usually one move, but four when a pawn promotes (one per piece)."""
        return [m for m in self.movesFrom(start) if (m.endRow, m.endCol) == end]

    def findMove(self, text):
        """The legal move with this UCI notation."""
        return next(m for m in self.validMoves if m.uci() == text)

    def firstMoveNumber(self):
        return int(self.startFen.split()[5])

    def blackMovesFirst(self):
        return self.startFen.split()[1] == "b"

    def resultText(self):
        """How the game ended, or "" if it hasn't."""
        if self.result is None:
            return ""
        winner, reason = self.result
        if winner is None:
            return f"Draw by {reason}"
        return f"{'White' if winner == 'w' else 'Black'} wins by {reason}"

    def pgnResult(self):
        if self.result is None:
            return "*"
        return {"w": "1-0", "b": "0-1", None: "1/2-1/2"}[self.result[0]]


class Game(Position):
    def __init__(self, humans, engineLimit="movetime 1000", engineName="Engine", level=0,
                 startFen=STARTING_FEN, moves=()):
        """
        humans: the sides people play, "w", "b", "wb" or "". The engine plays the rest.
        level: the engine's Level option, 0 for full strength.
        moves: already played before this game starts, in UCI notation. Taking back
        and restarting stop after these.
        """
        self.humans = humans
        self.engineLimit = engineLimit
        self.engineName = engineName
        self.level = level
        self.startFen = startFen
        self.startMoves = list(moves)
        self.restart()

    def restart(self):
        super().__init__(self.startFen)
        self.notation = []  # the moves so far, as shown in the move list
        self.openings = []  # the opening's name after each move, "" if not known yet
        for text in self.startMoves:
            self.playUci(text)

    def humanToMove(self):
        return self.result is None and self.sideToMove() in self.humans

    def engineToMove(self):
        return self.result is None and self.sideToMove() not in self.humans

    def play(self, move, opening=""):
        """opening: the opening's name if the engine just recognized it."""
        self.openings.append(opening or self.openingName())
        self.notation.append(san(self.gs, move, self.validMoves))
        self.gs.makeMove(move)
        self._refresh()

    def playUci(self, text, opening=""):
        """Plays a move given in UCI notation and returns it."""
        move = self.findMove(text)
        self.play(move, opening)
        return move

    def openingName(self):
        return self.openings[-1] if self.openings else ""

    def undo(self):
        """Takes back the last move. Against the engine, goes back to the player's own turn."""
        if not self.humans or not self._canUndo():
            return
        self._undoOne()
        while self._canUndo() and self.sideToMove() not in self.humans:
            self._undoOne()
        self._refresh()

    def _canUndo(self):
        return len(self.gs.movelog) > len(self.startMoves)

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

    def pgnTags(self):
        """The players' names for a PGN file, where "You" would mean the reader."""
        names = {"White": self.playerName("w"), "Black": self.playerName("b")}
        return {color: "Player" if name == "You" else name for color, name in names.items()}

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
            return self.resultText()
        if self.engineToMove() and self.humans:
            return "Engine is thinking..."
        if len(self.humans) == 1:
            text = "Your turn"
        else:
            text = "White to move" if self.gs.whiteToMove else "Black to move"
        return text + (" (check)" if self.gs.inCheck() else "")


class Analysis(Position):
    """A line of moves to explore. The board can stand anywhere along it."""

    def __init__(self, startFen=STARTING_FEN, moves=(), tags=None):
        """moves: in UCI notation. tags: what else is known about the game, as in a PGN file."""
        super().__init__(startFen)
        self.moves = []     # the whole line
        self.notation = []  # the same moves, as shown in the move list
        self.cursor = 0     # how many of them have been played on the board
        self.tags = dict(tags or {})
        for text in moves:
            self.play(self.findMove(text))

    @classmethod
    def fromPgn(cls, tags, moves, startFen=STARTING_FEN):
        """
        Sets up a game from readPgn(), with the board at its start. startFen: where it
        starts, checked. Raises ValueError saying what is wrong with the game.
        """
        game = cls(startFen)
        for text in mainLine(moves):
            move = findSan(text, game.validMoves)
            if move is None:
                number = f"{game.gs.fullmoveNumber}{'.' if game.gs.whiteToMove else '...'}"
                raise ValueError(f"{number} {text[:12]} isn't a possible move")
            game.play(move)
        if not game.moves:
            raise ValueError("there are no moves in it")
        game.goTo(0)
        game.tags = dict(tags)
        return game

    def humanToMove(self):
        return bool(self.validMoves)  # drawn positions can still be explored

    def play(self, move):
        """Plays a move. The rest of the line is kept if this was its next move, and replaced if not."""
        if self.cursor == len(self.moves) or self.moves[self.cursor].uci() != move.uci():
            del self.moves[self.cursor:], self.notation[self.cursor:]
            self.tags.pop("Result", None)  # which was for the old line
            self.moves.append(move)
            self.notation.append(san(self.gs, move, self.validMoves))
        self.goTo(self.cursor + 1)

    def goTo(self, cursor):
        """Goes to the position after that many moves."""
        cursor = max(0, min(cursor, len(self.moves)))
        while self.cursor > cursor:
            self.gs.undoMove()
            self.cursor -= 1
        while self.cursor < cursor:
            self.gs.makeMove(self.moves[self.cursor])
            self.cursor += 1
        self._refresh()

    def pgnResult(self):
        """The result at the end of the line, wherever the board stands."""
        cursor = self.cursor
        self.goTo(len(self.moves))
        result = super().pgnResult()
        self.goTo(cursor)
        if result == "*" and self.tags.get("Result") in RESULTS:  # someone resigned, or agreed to a draw
            return self.tags["Result"]
        return result

    def uciMoves(self):
        """The moves up to the position on the board."""
        return [m.uci() for m in self.moves[:self.cursor]]
