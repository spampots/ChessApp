"""The usual ways to write moves (SAN: Nf3, exd5, O-O) and whole games (PGN), and to read them."""
import re
import textwrap

from engine.board import STARTING_FEN

RESULTS = ("1-0", "0-1", "1/2-1/2", "*")
_MOVE = re.compile(r"([KQRBN]?)([a-h]?)([1-8]?)[x-]?([a-h][1-8])(?:=?([QRBN]))?")  # e.g. Ngf3, R1xe4, e8=Q
_CASTLING = re.compile(r"[Oo0]-[Oo0](-[Oo0])?")
_TAG = re.compile(r'\{[^}]*\}|\[\s*(\w+)\s+"((?:[^"\\]|\\.)*)"\s*\]')  # a comment, or [Name "Value"]
_COMMENT = re.compile(r"\{[^}]*\}?|;[^\n]*")


def san(gs, move, validMoves):
    """Writes a legal move, given the position before it is played and that position's legal moves."""
    if move.isCastleMove:
        text = "O-O" if move.endCol > move.startCol else "O-O-O"
    else:
        startFile, startRank = move.colsToFiles[move.startCol], move.rowsToRanks[move.startRow]
        target = move.colsToFiles[move.endCol] + move.rowsToRanks[move.endRow]
        capture = "x" if move.pieceCaptured != "--" else ""
        if move.pieceMoved[1] == 'p':
            text = (startFile if capture else "") + capture + target
            if move.isPawnPromotion:
                text += "=" + move.promotionChoice
        else:
            # If another piece of the same kind could go there too, say which one moved.
            rivals = [m for m in validMoves
                      if m.pieceMoved == move.pieceMoved
                      and (m.endRow, m.endCol) == (move.endRow, move.endCol)
                      and (m.startRow, m.startCol) != (move.startRow, move.startCol)]
            origin = ""
            if rivals:
                if all(m.startCol != move.startCol for m in rivals):
                    origin = startFile
                elif all(m.startRow != move.startRow for m in rivals):
                    origin = startRank
                else:
                    origin = startFile + startRank
            text = move.pieceMoved[1] + origin + capture + target

    gs.makeMove(move)
    if gs.inCheck():
        text += "+" if gs.getValidMoves() else "#"
    gs.undoMove()
    return text


def findSan(text, validMoves):
    """
    The legal move that is written like this, or None. Accepts what other programs
    write too: 0-0 for O-O, e8Q for e8=Q, more detail than needed, and marks like "!?".
    """
    text = re.sub(r"(e\.p\.)?[+#!?]*$", "", text)
    if castling := _CASTLING.fullmatch(text):
        found = [m for m in validMoves if m.isCastleMove and (m.endCol < m.startCol) == bool(castling[1])]
    elif match := _MOVE.fullmatch(text):
        piece, startFile, startRank, target, promotion = match.groups()
        found = [m for m in validMoves
                 if m.pieceMoved[1] == (piece or "p") and m.uci()[2:4] == target
                 and m.uci()[0].startswith(startFile) and m.uci()[1].startswith(startRank)
                 and (m.promotionChoice == (promotion or "Q") if m.isPawnPromotion else not promotion)]
    else:
        found = []
    return found[0] if len(found) == 1 else None


def readPgn(text):
    """Splits a PGN file into its games. Returns (tags, moves) for each, with the moves as text for mainLine()."""
    games, tags, end = [], {}, 0
    for tag in _TAG.finditer(text):
        if tag[1] is None:  # a comment, which can contain anything
            continue
        before = text[end:tag.start()]
        if tags and before.strip():  # those were moves, so this tag belongs to the next game
            games.append((tags, before))
            tags = {}
        tags[tag[1]] = re.sub(r"\\(.)", r"\1", tag[2])
        end = tag.end()
    if text[end:].strip():
        games.append((tags, text[end:]))
    return games


def mainLine(text):
    """The moves of a game as they are written in a PGN file, without comments and side lines."""
    moves, depth = [], 0
    for word in re.findall(r"[()]|[^\s()]+", _COMMENT.sub(" ", text)):
        if word in "()":
            depth = max(0, depth + (1 if word == "(" else -1))
        elif depth == 0:
            if word in RESULTS:
                break
            word = re.sub(r"^\d*[.\u2026]+", "", word)  # the number can be written right before the move
            if re.search(r"[a-h][1-8]", word) or _CASTLING.match(word):  # not numbers, "$1" or "e.p."
                moves.append(word)
    return moves


def pgn(moves, tags, result="*", startFen=STARTING_FEN):
    """
    Writes a game in PGN, the format chess programs use to exchange games.
    moves: in SAN. tags: a dict, e.g. {"White": "Player"}. result: one of RESULTS.
    """
    tags = {"Event": "?", "Site": "?", "Date": "????.??.??", "Round": "?", "White": "?", "Black": "?", **tags,
            "Result": result}
    if startFen != STARTING_FEN:
        tags |= {"SetUp": "1", "FEN": startFen}
    header = []
    for name, value in tags.items():
        value = value.replace("\\", "\\\\").replace('"', '\\"')
        header.append(f'[{name} "{value}"]')

    side, number = startFen.split()[1], int(startFen.split()[5])
    words = []
    for i, move in enumerate(moves):
        if side == "w":
            words.append(f"{number}.")
        elif i == 0:
            words.append(f"{number}...")
        words.append(move)
        if side == "b":
            number += 1
        side = "b" if side == "w" else "w"
    text = "\n".join(textwrap.wrap(" ".join(words + [result]), 80))
    return "\n".join(header) + "\n\n" + text + "\n"
