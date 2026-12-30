import pytest

from engine.board import GameState, STARTING_FEN
from engine.evaluation import evaluate, EG_VALUE, EG_TABLE


def mirror(fen):
    """Swaps colors and flips the board vertically (same position, other side)."""
    placement, side, castling, ep = fen.split()[:4]
    placement = "/".join(reversed(placement.split("/"))).swapcase()
    side = "b" if side == "w" else "w"
    castling = "".join(sorted(castling.swapcase())) if castling != "-" else "-"
    ep = ep if ep == "-" else ep[0] + ("6" if ep[1] == "3" else "3")
    return f"{placement} {side} {castling} {ep} 0 1"


def score(fen):
    return evaluate(GameState(fen).board)


def test_starting_position_is_equal():
    assert score(STARTING_FEN) == 0


@pytest.mark.parametrize("fen", [
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
])
def test_mirrored_position_scores_the_opposite(fen):
    # Catches mistakes in flipping the tables for Black.
    assert score(mirror(fen)) == -score(fen)


def test_pawn_endgame_uses_endgame_values():
    # No pieces besides kings and pawns: phase 0, so only endgame values count.
    gs = GameState("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
    kingTerms = EG_TABLE['K'][60] - EG_TABLE['K'][4 ^ 56]
    assert evaluate(gs.board) == EG_VALUE['p'] + EG_TABLE['p'][52] + kingTerms


def test_advanced_pawn_and_central_knight_score_higher():
    assert score("4k3/8/4P3/8/8/8/8/4K3 w - - 0 1") > score("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
    assert score("rnbqkbnr/pppppppp/8/8/4N3/8/PPPPPPPP/R1BQKBNR w KQkq - 0 1") > \
        score("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
