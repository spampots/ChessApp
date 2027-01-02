"""
Plays a match between two engines and reports the Elo difference.

An engine is the path of a UCI program, or "python" for the engine in engine/.
Each engine gets a time limit: seconds per move ("1.0"), or a clock with an
increment in seconds ("60+0.6"; UCI programs only).

The C++ engine against the Python one, 0.1 s per move:
    python tools/match.py cpp/build/chess-engine.exe python --limit-a 0.1 --limit-b 0.1

Against Stockfish at a calibrated strength, to estimate a rating:
    python tools/match.py cpp/build/chess-engine.exe stockfish.exe --stockfish-elo 1900

Stockfish's UCI_Elo setting is calibrated at 60+0.6 against the CCRL 40/4 list,
which is why that is the default limit for the second engine.
"""
import argparse
import math
import os
import pathlib
import random
import subprocess
import sys
import time
from collections import Counter
from multiprocessing import Pool

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine import search  # noqa: E402
from engine.board import GameState  # noqa: E402

MAX_PLIES = 400

OPENING_PLIES = 8


def loadOpenings():
    """The first moves of the lines in the opening book, without the ones that have weak moves."""
    path = pathlib.Path(__file__).resolve().parent.parent / "cpp" / "openings.txt"
    lines = [line.split(" = ")[1].split() for line in path.read_text(encoding="utf-8").splitlines() if " = " in line]
    starts = {" ".join(moves[:OPENING_PLIES]) for moves in lines if len(moves) >= OPENING_PLIES}
    openings = sorted(start for start in starts if "?" not in start)
    random.Random(1).shuffle(openings)  # mixed, but the same every time
    return openings


class PythonEngine:
    def __init__(self, limit):
        self.seconds = float(limit)

    def choose(self, gs, played):
        move = search.findBestMove(gs, gs.getValidMoves(), timeLimit=self.seconds)
        return move.uci()

    def close(self):
        pass


class UciEngine:
    def __init__(self, path, limit, options):
        self.process = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, bufsize=1)
        self.clock = None
        if "+" in limit:
            base, increment = limit.split("+")
            self.clock, self.increment = int(float(base) * 1000), int(float(increment) * 1000)
        else:
            self.moveTime = int(float(limit) * 1000)
        self.send("uci")
        self.until("uciok")
        for name, value in options.items():
            self.send(f"setoption name {name} value {value}")
        self.send("ucinewgame")
        self.send("isready")
        self.until("readyok")

    def send(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def until(self, prefix):
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError(f"{self.process.args[0]} exited unexpectedly")
            if line.startswith(prefix):
                return line.strip()

    def choose(self, gs, played):
        self.send("position startpos moves " + " ".join(played))
        start = time.perf_counter()
        if self.clock is None:
            self.send(f"go movetime {self.moveTime}")
        else:
            self.send(f"go wtime {self.clock} btime {self.clock} winc {self.increment} binc {self.increment}")
        move = self.until("bestmove").split()[1]
        if self.clock is not None:
            used = int((time.perf_counter() - start) * 1000)
            self.clock = max(100, self.clock - used + self.increment)
        return move

    def close(self):
        self.send("quit")
        self.process.wait(timeout=10)


def makeEngine(spec):
    name, limit, options = spec
    return PythonEngine(limit) if name == "python" else UciEngine(name, limit, options)


def insufficientMaterial(board):
    pieces = [square[1] for row in board for square in row if square != "--" and square[1] != 'K']
    return not pieces or (len(pieces) == 1 and pieces[0] in "NB")


def result(gs, seen):
    """(winner, reason) if the game is over, where winner is 'w', 'b' or None; otherwise None."""
    if not gs.getValidMoves():
        if gs.inCheck():
            return ('b' if gs.whiteToMove else 'w'), "checkmate"
        return None, "stalemate"
    if seen[max(seen, key=seen.get)] >= 3:
        return None, "repetition"
    if gs.halfmoveClock >= 100:
        return None, "50-move rule"
    if insufficientMaterial(gs.board):
        return None, "insufficient material"
    if len(gs.movelog) >= MAX_PLIES:
        return None, "move limit"
    return None


def playGame(job):
    """Returns (engine A's score, reason, A's seconds per move, B's seconds per move)."""
    opening, aIsWhite, specA, specB = job
    engines = {'a': makeEngine(specA), 'b': makeEngine(specB)}
    times = {'a': [], 'b': []}
    gs, played, seen = GameState(), [], Counter()

    def play(uci):
        move = next((m for m in gs.getValidMoves() if m.uci() == uci), None)
        if move is None:
            raise RuntimeError(f"illegal move {uci} in {gs.getFen()}")
        gs.makeMove(move)
        played.append(uci)
        seen[" ".join(gs.getFen().split()[:4])] += 1

    try:
        for uci in opening.split():
            play(uci)
        while (over := result(gs, seen)) is None:
            side = 'a' if gs.whiteToMove == aIsWhite else 'b'
            start = time.perf_counter()
            uci = engines[side].choose(gs, played)
            times[side].append(time.perf_counter() - start)
            play(uci)
    finally:
        for engine in engines.values():
            engine.close()

    winner, reason = over
    score = 0.5 if winner is None else float((winner == 'w') == aIsWhite)
    return score, reason, times['a'], times['b']


def eloDifference(score):
    score = min(max(score, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / score - 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("a", help="the engine being tested")
    parser.add_argument("b", help="its opponent")
    parser.add_argument("--limit-a", default="1.0")
    parser.add_argument("--limit-b", default="60+0.6")
    parser.add_argument("--stockfish-elo", type=int, help="limit B's strength with UCI_Elo")
    parser.add_argument("--options-a", nargs="*", default=[], metavar="NAME=VALUE",
                        help="UCI options, e.g. Threads=4 (with a lower --concurrency) or Level=2")
    parser.add_argument("--options-b", nargs="*", default=[], metavar="NAME=VALUE")
    parser.add_argument("--games", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=max(1, (os.cpu_count() or 2) // 2 - 2))
    args = parser.parse_args()

    def resolve(engine):
        return engine if engine == "python" else str(pathlib.Path(engine).resolve())

    optionsA, optionsB = (dict(option.split("=") for option in options)
                          for options in (args.options_a, args.options_b))
    if args.stockfish_elo:
        optionsB |= {"Threads": 1, "Hash": 16, "UCI_LimitStrength": "true", "UCI_Elo": args.stockfish_elo}
    specA, specB = (resolve(args.a), args.limit_a, optionsA), (resolve(args.b), args.limit_b, optionsB)
    # Each opening is played twice, with colors swapped.
    pairs = [(opening, aIsWhite) for opening in loadOpenings() for aIsWhite in (True, False)]
    jobs = [(*pairs[i % len(pairs)], specA, specB) for i in range(args.games)]

    start, results = time.time(), []
    with Pool(args.concurrency) as pool:
        for r in pool.imap_unordered(playGame, jobs):
            results.append(r)
            total = sum(x[0] for x in results)
            print(f"game {len(results)}/{len(jobs)}: {r[0]} ({r[1]}), A has {total}/{len(results)}", flush=True)

    scores = [r[0] for r in results]
    n, wins, losses = len(scores), scores.count(1.0), scores.count(0.0)
    draws, score = n - wins - losses, sum(scores) / n
    error = 1.96 * math.sqrt(sum((s - score) ** 2 for s in scores) / n / n)

    print(f"\nA: +{wins} -{losses} ={draws} in {n} games, score {score:.1%} ({(time.time() - start) / 60:.1f} min)")
    print("Endings:", ", ".join(f"{count} {reason}" for reason, count in Counter(r[1] for r in results).most_common()))
    for name, column in (("A", 2), ("B", 3)):
        times = [t for r in results for t in r[column]]
        print(f"{name}: {sum(times) / len(times):.2f} s per move on average, {max(times):.2f} s at most")
    if score in (0.0, 1.0):
        print("One side won every game, so this only shows it is much stronger, not by how much.")
    else:
        print(f"Elo difference: {eloDifference(score):+.0f} (95%: {eloDifference(score - error):+.0f} "
              f"to {eloDifference(score + error):+.0f})")
    if args.stockfish_elo:
        print(f"For tools/rating.py: {args.stockfish_elo}:{wins}:{losses}:{draws}")


if __name__ == "__main__":
    main()
