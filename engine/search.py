"""
Search: iterative deepening over negamax with alpha-beta pruning, and a
quiescence search at the leaves.

Scores are in centipawns from the side to move's point of view, except
evaluate() which is always from White's point of view.
"""
import random
import time

from engine.evaluation import evaluate

# Rough piece values in pawns, used only to order captures (MVV-LVA).
pieceScore = {"K": 0, "Q": 10, "R": 5, "B": 3.3, "N": 3, "p": 1}

# Mate scores are CHECKMATE minus the distance in plies, which keeps them far
# above any normal evaluation and makes a closer mate score higher.
CHECKMATE = 100000
MATE_THRESHOLD = CHECKMATE - 1000  # any score beyond this is a forced mate
INFINITY = CHECKMATE + 1
STALEMATE = 0

DEPTH = 3       # depth searched when no time limit is given
MAX_DEPTH = 64  # depth cap when searching on a time limit
MAX_PLY = 100   # hard stop for very long quiescence lines

nextMove = None  # best root move found by the last search
counter = 0      # nodes (including quiescence nodes) visited by the last search

_deadline = None  # time.perf_counter() value at which to stop, or None


class SearchTimeout(Exception):
    """Raised inside the search when the time limit has passed."""


def findRandomMove(validMoves):
    return validMoves[random.randint(0, len(validMoves) - 1)]


def findBestMove(gs, validMoves, depth=None, timeLimit=None, onInfo=None):
    """
    Iterative deepening: searches to depth 1, then 2, then 3, and so on, and
    returns the best move from the deepest search that finished.

    depth:     deepest search to run. Defaults to DEPTH, or MAX_DEPTH when a
               time limit is given.
    timeLimit: seconds to think. When it runs out, the unfinished search is
               dropped and the previous depth's move is used.
    onInfo:    optional callback onInfo(depth, score, nodes, seconds, move),
               called after each finished depth.

    The position is left exactly as it was, even when time runs out.
    """
    global nextMove, counter, _deadline
    counter = 0
    nextMove = None
    if not validMoves:
        return None
    if depth is None:
        depth = MAX_DEPTH if timeLimit else DEPTH

    start = time.perf_counter()
    _deadline = start + timeLimit if timeLimit else None
    startPly = len(gs.movelog)
    turn = 1 if gs.whiteToMove else -1

    moves = sorted(validMoves, key=lambda m: -scoreMove(m, gs))
    bestMove = moves[0]  # used only if not even depth 1 finishes in time
    try:
        for d in range(1, depth + 1):
            score, move = searchRoot(gs, moves, d, turn)
            bestMove = move
            # Search this depth's best move first at the next depth.
            moves.remove(move)
            moves.insert(0, move)
            elapsed = time.perf_counter() - start
            if onInfo:
                onInfo(d, score, counter, elapsed, move)
            if abs(score) >= MATE_THRESHOLD:
                break  # a forced mate was found; searching deeper won't change the move
            if timeLimit and elapsed > timeLimit / 2:
                break  # the next depth takes several times longer and would not finish
    except SearchTimeout:
        # Unwind the moves the interrupted search had made.
        while len(gs.movelog) > startPly:
            gs.undoMove()
    finally:
        _deadline = None

    nextMove = bestMove
    return bestMove


def searchRoot(gs, moves, depth, turn):
    """Searches every root move to the given depth; returns (score, best move)."""
    alpha, bestMove = -INFINITY, moves[0]
    for move in moves:
        gs.makeMove(move)
        nextMoves = gs.getValidMoves() if depth > 1 else None
        score = -negamax(gs, nextMoves, depth - 1, 1, -INFINITY, -alpha, -turn)
        gs.undoMove()
        if score > alpha:
            alpha, bestMove = score, move
    return alpha, bestMove


def checkTime():
    # Reading the clock costs time too, so only do it every 1024 nodes.
    if _deadline is not None and counter & 1023 == 0 and time.perf_counter() > _deadline:
        raise SearchTimeout


def negamax(gs, validMoves, depth, ply, alpha, beta, turnMultiplier):
    """
    Alpha-beta search. validMoves are the legal moves of this position, or
    None at depth 0, where quiescence search takes over. ply is the distance
    from the root.
    """
    global counter
    counter += 1
    checkTime()

    if depth == 0:
        return quiesce(gs, ply, alpha, beta, turnMultiplier)

    # No legal moves: checkmate if in check, otherwise stalemate.
    if not validMoves:
        return -(CHECKMATE - ply) if gs.inCheck() else STALEMATE

    validMoves.sort(key=lambda move: -scoreMove(move, gs))
    best = -INFINITY
    for move in validMoves:
        gs.makeMove(move)
        # Depth-0 children go to quiescence search, which builds its own moves.
        nextMoves = gs.getValidMoves() if depth > 1 else None
        score = -negamax(gs, nextMoves, depth - 1, ply + 1, -beta, -alpha, -turnMultiplier)
        gs.undoMove()
        if score > best:
            best = score
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    break
    return best


def quiesce(gs, ply, alpha, beta, turnMultiplier):
    """
    Quiescence search: before trusting the evaluation, play out captures until
    the position is quiet. This stops the engine from thinking it won material
    when the reply recaptures (the horizon effect).
    """
    global counter
    counter += 1
    checkTime()

    if ply >= MAX_PLY:
        return turnMultiplier * evaluate(gs.board)

    if gs.inCheck():
        # In check the side to move can't "stand pat", so every legal reply is
        # searched; having none is checkmate.
        moves = gs.getValidMoves()
        if not moves:
            return -(CHECKMATE - ply)
        moves.sort(key=lambda move: -scoreMove(move, gs))
        best = -INFINITY
        for move in moves:
            gs.makeMove(move)
            score = -quiesce(gs, ply + 1, -beta, -alpha, -turnMultiplier)
            gs.undoMove()
            if score > best:
                best = score
                if score > alpha:
                    alpha = score
                    if alpha >= beta:
                        break
        return best

    # "Stand pat": the side to move can usually avoid capturing, so the
    # static evaluation is a lower bound on its score.
    standPat = turnMultiplier * evaluate(gs.board)
    if standPat >= beta:
        return standPat
    if standPat > alpha:
        alpha = standPat
    best = standPat

    # Captures and queen promotions only, checked for legality one at a time.
    candidates = [m for m in gs.getAllPossibleMovees()
                  if m.pieceCaptured != "--" or (m.isPawnPromotion and m.promotionChoice == 'Q')]
    candidates.sort(key=lambda move: -scoreMove(move, gs))
    moverIsWhite = gs.whiteToMove
    for move in candidates:
        gs.makeMove(move)
        kingRow, kingCol = gs.whiteKingLocation if moverIsWhite else gs.blackKingLocation
        if gs.isSquareAttacked(kingRow, kingCol, byWhite=not moverIsWhite):
            gs.undoMove()  # illegal: leaves our own king in check
            continue
        score = -quiesce(gs, ply + 1, -beta, -alpha, -turnMultiplier)
        gs.undoMove()
        if score > best:
            best = score
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    break
    return best


def scoreBoard(gs):
    """Static evaluation in centipawns from White's point of view."""
    # Checkmate and stalemate are scored by the search when a node has no legal
    # moves; gs.checkMate/staleMate may be stale here and must not be read.
    return evaluate(gs.board)


def scoreMove(move, gs):
    """Move-ordering score: likely-good moves first, so alpha-beta prunes more."""
    score = 0
    if move.pieceCaptured != '--':
        # MVV-LVA: More valuable victim, less valuable attacker
        score += 10 * pieceScore[move.pieceCaptured[1]] - pieceScore[move.pieceMoved[1]]
    if move.isPawnPromotion and move.promotionChoice == 'Q':
        score += 9  # promotion
    if move.pieceMoved[1] == 'p' and move.startCol != move.endCol:
        score += 2  # pawn capture
    return score
