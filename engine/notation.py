"""Standard algebraic notation (SAN), the usual way to write moves: Nf3, exd5, O-O."""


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
