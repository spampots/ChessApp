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
    score = search.findMoveNegaMaxAlphaBeta(
        gs, gs.getValidMoves(), 2, -search.CHECKMATE, search.CHECKMATE, turn)
    assert score == expected


def test_search_returns_a_legal_move(capsys):
    gs = GameState()
    moves = gs.getValidMoves()
    best = search.findBestMove(gs, moves)
    assert best in moves
    assert gs.getFen() == STARTING_FEN
