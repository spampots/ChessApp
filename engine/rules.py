"""When a game is over, including the draws that move generation doesn't know about."""


def gameResult(gs, validMoves):
    """
    Returns (winner, reason) if the game is over, with winner 'w', 'b' or None
    for a draw. Returns None while the game is still going.
    """
    if not validMoves:
        if gs.inCheck():
            return ('b' if gs.whiteToMove else 'w'), "checkmate"
        return None, "stalemate"
    if insufficientMaterial(gs.board):
        return None, "insufficient material"
    if gs.halfmoveClock >= 100:
        return None, "the 50-move rule"
    if repetitions(gs) >= 3:
        return None, "repetition"
    return None


def insufficientMaterial(board):
    """True if neither side could ever checkmate: bare kings, or one extra bishop or knight."""
    pieces = [square[1] for row in board for square in row if square != "--" and square[1] != 'K']
    return not pieces or (len(pieces) == 1 and pieces[0] in "NB")


def positionKey(gs):
    """Equal for two positions exactly when they count as the same for repetition."""
    placement, side, castling, enPassant = gs.getFen().split()[:4]
    if gs.enpassantPossible:
        # The en passant square only matters if a pawn stands ready to capture on it.
        r, c = gs.enpassantPossible
        pawn, pawnRow = ('wp', r + 1) if gs.whiteToMove else ('bp', r - 1)
        if not any(0 <= cc <= 7 and gs.board[pawnRow][cc] == pawn for cc in (c - 1, c + 1)):
            enPassant = "-"
    return placement, side, castling, enPassant


def repetitions(gs):
    """How many times the current position has occurred in this game, counting now."""
    key, count, undone = positionKey(gs), 1, []
    # Captures and pawn moves can't be reversed, so nothing before the last one can match.
    for _ in range(min(gs.halfmoveClock, len(gs.movelog))):
        undone.append(gs.movelog[-1])
        gs.undoMove()
        if positionKey(gs) == key:
            count += 1
    for move in reversed(undone):
        gs.makeMove(move)
    return count
