"""
Bench: searches a fixed set of positions to a fixed depth and reports nodes and time.

A change meant only to speed things up should lower the time; any change in
the node count or best moves means the search itself changed.

Usage:
    python -m engine.bench
    python -m engine.bench --depth 4
"""
import argparse
import contextlib
import io
import time

from engine.board import GameState, STARTING_FEN
from engine import search

BENCH_POSITIONS = [
    ("start", STARTING_FEN),
    ("kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"),
    ("pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"),
    ("pos4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"),
    ("pos5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"),
    ("pos6", "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10"),
]


def run(depth):
    search.DEPTH = depth
    totalNodes, totalTime = 0, 0.0
    print(f"{'position':<10}{'best':>7}{'nodes':>10}{'time':>9}{'nodes/s':>10}")
    for name, fen in BENCH_POSITIONS:
        gs = GameState(fen)
        start = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            best = search.findBestMove(gs, gs.getValidMoves())
        elapsed = time.perf_counter() - start
        nodes = search.counter
        totalNodes += nodes
        totalTime += elapsed
        print(f"{name:<10}{best.uci():>7}{nodes:>10,}{elapsed:>8.2f}s{nodes / elapsed:>10,.0f}")
    print(f"{'total':<10}{'':>7}{totalNodes:>10,}{totalTime:>8.2f}s{totalNodes / totalTime:>10,.0f}")
    return totalNodes, totalTime


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fixed-depth search benchmark.")
    parser.add_argument("--depth", type=int, default=search.DEPTH)
    args = parser.parse_args(argv)
    run(args.depth)


if __name__ == "__main__":
    main()
