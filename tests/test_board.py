import time

import pytest

from engine.board import GameState, STARTING_FEN
from engine import search


@pytest.mark.parametrize("fen", [
    STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "8/8/8/8/8/8/8/K6k b - - 37 90",
])
def test_fen_round_trip(fen):
    assert GameState(fen).getFen() == fen


def play(gs, uci):
    move = next(m for m in gs.getValidMoves() if m.uci() == uci)
    gs.makeMove(move)


def test_fen_tracks_en_passant_and_counters():
    gs = GameState()
    play(gs, "e2e4")
    assert gs.getFen() == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
    play(gs, "g8f6")
    play(gs, "g1f3")
    assert gs.getFen() == "rnbqkb1r/pppppppp/5n2/8/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 2 2"
    gs.undoMove()
    gs.undoMove()
    gs.undoMove()
    assert gs.getFen() == STARTING_FEN


def test_promotion_generates_all_four_pieces():
    gs = GameState("8/P7/8/8/8/8/8/K6k w - - 0 1")
    promos = sorted(m.uci() for m in gs.getValidMoves() if m.isPawnPromotion)
    assert promos == ["a7a8b", "a7a8n", "a7a8q", "a7a8r"]


def test_cannot_castle_through_pawn_attack():
    # The black pawn on e2 attacks f1, so White may not castle kingside.
    gs = GameState("4k3/8/8/8/8/8/4p3/4K2R w K - 0 1")
    assert "e1g1" not in [m.uci() for m in gs.getValidMoves()]


def test_checkmate_and_stalemate_flags():
    mate = GameState("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert mate.getValidMoves() == [] and mate.checkMate
    stale = GameState("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert stale.getValidMoves() == [] and stale.staleMate


@pytest.mark.parametrize("fen,expected", [
    ("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", -search.CHECKMATE),
    ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", search.STALEMATE),
])
def test_search_scores_positions_without_moves(fen, expected):
    gs = GameState(fen)
    turn = 1 if gs.whiteToMove else -1
    score = search.negamax(gs, gs.getValidMoves(), 2, 0, -search.INFINITY, search.INFINITY, turn)
    assert score == expected


@pytest.mark.parametrize("depth", [1, 2, 3, 4])
def test_root_search_prefers_the_fastest_mate(depth):
    # Qf8 mates at once. At depth 4, Kf7 also leads to mate two moves later and
    # must score lower. Kf7 is generated first, so a tie would pick it.
    gs = GameState("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1")
    score, move = search.searchRoot(gs, gs.getValidMoves(), depth, 1)
    assert move.uci() == "f1f8"
    assert score == search.CHECKMATE - 1


def test_quiescence_sees_the_recapture():
    # Qxe5+ wins a pawn but dxe5 wins the queen back. A depth-1 search with no
    # quiescence search would grab the pawn.
    gs = GameState("4k3/8/3p4/4p3/8/8/4Q3/4K3 w - - 0 1")
    assert search.findBestMove(gs, gs.getValidMoves(), depth=1).uci() != "e2e5"


def test_quiescence_takes_a_free_piece():
    gs = GameState("4k3/8/8/3r4/8/8/3Q4/4K3 w - - 0 1")
    assert search.findBestMove(gs, gs.getValidMoves(), depth=1).uci() == "d2d5"


def test_iterative_deepening_reports_each_depth():
    infos = []
    gs = GameState()
    search.findBestMove(gs, gs.getValidMoves(), depth=3,
                        onInfo=lambda d, score, nodes, secs, move: infos.append(d))
    assert infos == [1, 2, 3]


@pytest.mark.parametrize("limit", [0.001, 0.3])
def test_time_limit_is_respected_and_position_restored(limit):
    fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
    gs = GameState(fen)
    moves = gs.getValidMoves()
    start = time.perf_counter()
    best = search.findBestMove(gs, moves, timeLimit=limit)
    assert time.perf_counter() - start < limit + 1.0
    assert best in moves
    assert gs.getFen() == fen
    assert len(gs.movelog) == 0


def test_search_returns_a_legal_move():
    gs = GameState()
    moves = gs.getValidMoves()
    best = search.findBestMove(gs, moves)
    assert best in moves
    assert gs.getFen() == STARTING_FEN
