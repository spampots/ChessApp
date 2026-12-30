import pytest

from engine.board import GameState
from engine.rules import gameResult, repetitions


def play(gs, *moves):
    for uci in moves:
        gs.makeMove(next(m for m in gs.getValidMoves() if m.uci() == uci))


def result(gs):
    return gameResult(gs, gs.getValidMoves())


@pytest.mark.parametrize("fen,expected", [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", None),
    ("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", ('b', "checkmate")),
    ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", (None, "stalemate")),
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", (None, "insufficient material")),
    ("4k3/8/8/8/8/8/8/4KN2 w - - 0 1", (None, "insufficient material")),
    ("4k3/8/8/8/8/8/8/4KR2 w - - 0 1", None),
    ("4k3/8/8/8/8/8/8/4KR2 w - - 99 80", None),
    ("4k3/8/8/8/8/8/8/4KR2 w - - 100 80", (None, "the 50-move rule")),
    # Checkmate on the last move before the 50-move rule still wins.
    ("4R1k1/5ppp/8/8/8/8/8/4K3 b - - 100 80", ('w', "checkmate")),
])
def test_result(fen, expected):
    assert result(GameState(fen)) == expected


def test_threefold_repetition():
    gs = GameState()
    shuffle = ("g1f3", "g8f6", "f3g1", "f6g8")
    play(gs, *shuffle)
    assert repetitions(gs) == 2 and result(gs) is None
    play(gs, *shuffle)
    before = gs.getFen()
    assert repetitions(gs) == 3 and result(gs) == (None, "repetition")
    assert gs.getFen() == before and len(gs.movelog) == 8  # counting leaves the game as it was


def test_losing_castling_rights_is_a_different_position():
    gs = GameState("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    play(gs, "e1e2", "e8e7", "e2e1", "e7e8")
    assert repetitions(gs) == 1


@pytest.mark.parametrize("fen,push,shuffle,expected", [
    # No black pawn can take on e3, so the position after e2e4 is an ordinary one.
    ("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "e2e4", ("e8e7", "e1e2", "e7e8", "e2e1"), 2),
    # Here d4 can take on e3, but only straight away, so it never comes back.
    ("4k3/8/8/8/3p4/8/4P3/4K3 w - - 0 1", "e2e4", ("e8e7", "e1e2", "e7e8", "e2e1"), 1),
])
def test_en_passant_only_counts_when_a_pawn_could_capture(fen, push, shuffle, expected):
    gs = GameState(fen)
    play(gs, push, *shuffle)
    assert repetitions(gs) == expected
