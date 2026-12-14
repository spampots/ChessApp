"""
Perft: counts the leaf nodes of the legal move tree to a fixed depth.

Comparing these counts with published values is the standard way to prove
move generation is correct (castling, en passant, promotions, pins, checks).

Usage:
    python -m engine.perft --depth 4
    python -m engine.perft --fen "<fen>" --depth 3 --divide
"""
import argparse
import time

from engine.board import GameState, STARTING_FEN


def perft(gs, depth):
    if depth == 0:
        return 1
    moves = gs.getValidMoves()
    if depth == 1:
        return len(moves)
    nodes = 0
    for move in moves:
        gs.makeMove(move)
        nodes += perft(gs, depth - 1)
        gs.undoMove()
    return nodes


def divide(gs, depth):
    """Returns {uci_move: node_count} for each root move, for finding mismatches."""
    result = {}
    for move in gs.getValidMoves():
        gs.makeMove(move)
        result[move.uci()] = perft(gs, depth - 1)
        gs.undoMove()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Count legal move tree nodes.")
    parser.add_argument("--fen", default=STARTING_FEN)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--divide", action="store_true", help="show counts per root move")
    args = parser.parse_args(argv)

    gs = GameState(args.fen)
    start = time.perf_counter()
    if args.divide:
        counts = divide(gs, args.depth)
        for uci in sorted(counts):
            print(f"{uci}: {counts[uci]}")
        nodes = sum(counts.values())
    else:
        nodes = perft(gs, args.depth)
    elapsed = time.perf_counter() - start
    print(f"\nNodes: {nodes}")
    print(f"Time:  {elapsed:.2f}s ({nodes / max(elapsed, 1e-9):,.0f} nodes/s)")


if __name__ == "__main__":
    main()
