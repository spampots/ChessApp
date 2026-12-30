"""
Move generation checked against published perft counts:
https://www.chessprogramming.org/Perft_Results

Depth is capped by PERFT_MAX_DEPTH (default 3 so a local run is quick;
CI uses 4). Depths with no published count in the table are skipped.
"""
import os

import pytest

from engine.board import GameState
from engine.perft import perft

POSITIONS = {
    "start": ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
              [20, 400, 8902, 197281, 4865609, 119060324]),
    "kiwipete": ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
                 [48, 2039, 97862, 4085603, 193690690]),
    "pos3": ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
             [14, 191, 2812, 43238, 674624, 11030083, 178633661]),
    "pos4": ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
             [6, 264, 9467, 422333, 15833292]),
    "pos5": ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
             [44, 1486, 62379, 2103487, 89941194]),
    "pos6": ("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
             [46, 2079, 89890, 3894594, 164075551]),
}

MAX_DEPTH = int(os.environ.get("PERFT_MAX_DEPTH", "3"))

CASES = [
    pytest.param(fen, depth, counts[depth - 1], id=f"{name}-d{depth}")
    for name, (fen, counts) in POSITIONS.items()
    for depth in range(1, min(MAX_DEPTH, len(counts)) + 1)
]


@pytest.mark.parametrize("fen,depth,expected", CASES)
def test_perft(fen, depth, expected):
    assert perft(GameState(fen), depth) == expected


def test_perft_leaves_position_unchanged():
    fen = POSITIONS["kiwipete"][0]
    gs = GameState(fen)
    perft(gs, 2)
    assert gs.getFen() == fen
