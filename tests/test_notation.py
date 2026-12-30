import pytest

from engine.board import GameState
from engine.notation import san


@pytest.mark.parametrize("fen,uci,expected", [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e4", "e4"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "g1f3", "Nf3"),
    ("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "e4d5", "exd5"),
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", "exd6"),               # en passant
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1", "O-O"),
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1c1", "O-O-O"),
    ("5k2/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1", "O-O+"),                  # the rook gives check
    ("8/P6k/8/8/8/8/8/K7 w - - 0 1", "a7a8n", "a8=N"),
    ("1n5k/P7/8/8/8/8/8/K7 w - - 0 1", "a7b8q", "axb8=Q+"),
    ("6k1/5ppp/8/8/8/8/8/K3R3 w - - 0 1", "e1e8", "Re8#"),
    # Two pieces of the same kind can reach the square.
    ("8/7k/8/8/8/8/K7/R5R1 w - - 0 1", "a1d1", "Rad1"),
    ("8/7k/R7/8/8/8/1K6/R7 w - - 0 1", "a1a4", "R1a4"),
    ("8/k7/8/8/4Q2Q/8/8/K6Q w - - 0 1", "h4e1", "Qh4e1"),
    # The other knight is pinned, so there is nothing to tell apart.
    ("4r2k/8/8/8/8/4N3/8/4K1N1 w - - 0 1", "g1e2", "Ne2"),
])
def test_san(fen, uci, expected):
    gs = GameState(fen)
    moves = gs.getValidMoves()
    move = next(m for m in moves if m.uci() == uci)
    assert san(gs, move, moves) == expected
    assert gs.getFen() == fen and not gs.movelog  # the position is left as it was
