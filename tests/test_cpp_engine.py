"""
Tests for the C++ engine in cpp/, run through its UCI interface.

The Python engine is the reference: both use the same search and evaluation,
so they must agree exactly on every position.

Build first:  cmake -S cpp -B cpp/build -G Ninja && cmake --build cpp/build
Without a build these tests are skipped, except in CI, where that is an error.
"""
import os
import pathlib
import random
import subprocess
import time

import pytest

from engine import search
from engine.board import GameState, STARTING_FEN
from engine.evaluation import evaluate
from test_perft import POSITIONS

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE = ROOT / "cpp" / "build" / ("chess-engine.exe" if os.name == "nt" else "chess-engine")
# Skips the deepest perft counts, which take several seconds each.
PERFT_MAX_NODES = int(os.environ.get("CPP_PERFT_MAX_NODES", "20000000"))

if not ENGINE.exists():
    if os.environ.get("CI"):
        raise RuntimeError(f"C++ engine not built: {ENGINE}")
    pytest.skip("C++ engine not built", allow_module_level=True)


class Uci:
    """A running engine process. send() writes a line, until() reads up to a line."""

    def __init__(self):
        self.process = subprocess.Popen([str(ENGINE)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, bufsize=1)

    def send(self, *commands):
        for command in commands:
            self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def until(self, prefix):
        lines = []
        while not lines or not lines[-1].startswith(prefix):
            line = self.process.stdout.readline()
            assert line, f"engine exited while waiting for {prefix!r}; got {lines}"
            lines.append(line.rstrip("\n"))
        return lines

    def ask(self, command, prefix=""):
        self.send(command)
        return self.until(prefix)[-1]

    def scores(self, depth):
        """Searches the current position; returns the score text for each depth."""
        self.send(f"go depth {depth}")
        infos = [line.split() for line in self.until("bestmove") if line.startswith("info depth")]
        return [" ".join(w[w.index("score") + 1:w.index("nodes")]) for w in infos]


@pytest.fixture
def uci():
    engine = Uci()
    yield engine
    engine.send("quit")
    assert engine.process.wait(timeout=10) == 0


def random_positions(count, seed):
    """Positions reached by playing random legal moves from the start."""
    rng = random.Random(seed)
    fens = []
    while len(fens) < count:
        gs = GameState()
        for _ in range(rng.randint(4, 120)):
            moves = gs.getValidMoves()
            if not moves or gs.halfmoveClock >= 100:
                break
            gs.makeMove(rng.choice(moves))
        fens.append(gs.getFen())
    return fens


def uci_score(score):
    """The Python engine's score, written the way UCI reports it."""
    if score >= search.MATE_THRESHOLD:
        return f"mate {(search.CHECKMATE - score + 1) // 2}"
    if score <= -search.MATE_THRESHOLD:
        return f"mate -{(search.CHECKMATE + score) // 2}"
    return f"cp {score}"


@pytest.mark.parametrize("fen,depth,expected", [
    pytest.param(fen, depth, nodes, id=f"{name}-d{depth}")
    for name, (fen, counts) in POSITIONS.items()
    for depth, nodes in enumerate(counts, start=1) if nodes <= PERFT_MAX_NODES
])
def test_perft(uci, fen, depth, expected):
    uci.send(f"position fen {fen}")
    assert uci.ask(f"go perft {depth}", "Nodes searched") == f"Nodes searched: {expected}"


def test_fen_and_evaluation_match_python(uci):
    for fen in random_positions(200, seed=1):
        uci.send(f"position fen {fen}")
        assert uci.ask("fen") == fen
        assert uci.ask("eval") == f"eval cp {evaluate(GameState(fen).board)} (White's side)"


def test_position_moves_match_python(uci):
    # Plays whole random games through "position startpos moves ...". This also
    # checks the evaluation total that makeMove() updates as it goes.
    rng = random.Random(2)
    for _ in range(20):
        gs, played = GameState(), []
        while len(played) < 150 and (moves := gs.getValidMoves()):
            move = rng.choice(moves)
            gs.makeMove(move)
            played.append(move.uci())
        uci.send("position startpos moves " + " ".join(played))
        assert uci.ask("fen") == gs.getFen()
        assert uci.ask("eval") == f"eval cp {evaluate(gs.board)} (White's side)"


@pytest.mark.parametrize("fens,depth", [
    pytest.param([fen for fen, _ in POSITIONS.values()], 2, id="perft-positions"),
    pytest.param(random_positions(40, seed=3), 2, id="random-games"),
])
def test_search_scores_match_python(uci, fens, depth):
    for fen in fens:
        gs = GameState(fen)
        expected = []
        search.findBestMove(gs, gs.getValidMoves(), depth=depth,
                            onInfo=lambda d, score, nodes, secs, move: expected.append(uci_score(score)))
        uci.send(f"position fen {fen}")
        assert uci.scores(depth) == expected, fen


def test_handshake(uci):
    assert "id name ChessApp C++" in (uci.send("uci") or uci.until("uciok"))
    assert uci.ask("isready", "readyok") == "readyok"


def test_reports_mate_and_the_line(uci):
    uci.send("position fen 7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "go depth 5")
    *_, info, best = uci.until("bestmove")
    assert "score mate 1" in info and info.endswith("pv f1f8")
    assert best == "bestmove f1f8"


@pytest.mark.parametrize("fen", [
    "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",  # checkmate
    "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",  # stalemate
])
def test_no_move_when_the_game_is_over(uci, fen):
    uci.send(f"position fen {fen}")
    assert uci.ask("go depth 3", "bestmove") == "bestmove (none)"


def test_movetime_is_respected(uci):
    uci.send(f"position fen {POSITIONS['kiwipete'][0]}")
    start = time.perf_counter()
    uci.ask("go movetime 200", "bestmove")
    assert time.perf_counter() - start < 1.0


def test_answers_while_thinking_and_stops_on_request(uci):
    uci.send("position startpos", "go infinite")
    uci.until("info depth 1")
    assert uci.ask("isready", "readyok") == "readyok"
    start = time.perf_counter()
    assert uci.ask("stop", "bestmove").startswith("bestmove ")
    assert time.perf_counter() - start < 1.0


def test_infinite_search_waits_for_stop_even_after_finding_mate(uci):
    uci.send("position fen 7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "go infinite")
    uci.until("info depth 1")
    time.sleep(0.2)
    # readyok must arrive before bestmove, which is only allowed after "stop".
    assert uci.ask("isready") == "readyok"
    assert uci.ask("stop") == "bestmove f1f8"


@pytest.mark.parametrize("fen", [
    "8/8/8/8/8/8/8/8 w - - 0 1",                                        # no kings
    "4k3/8/8/8/8/8/8/4K2 w - - 0 1",                                    # 7 squares in a rank
    "4k3/8/8/8/8/8/8/4K3/8 w - - 0 1",                                  # 9 ranks
    "4k3/8/8/8/8/8/8/P3K3 w - - 0 1",                                   # pawn on rank 1
    "4k3/4R3/8/8/8/8/8/4K3 w - - 0 1",                                  # king could be captured
    "QQQQQQQk/QQQQQQQQ/8/8/8/8/8/K7 w - - 0 1",                         # too many queens
    "rnbqkbnr/ppppxppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",         # unknown letter
    "nonsense",
])
def test_bad_fen_is_reported_and_ignored(uci, fen):
    assert uci.ask(f"position fen {fen}").startswith("info string invalid fen")
    assert uci.ask("fen") == STARTING_FEN


def test_castling_rights_without_a_rook_are_dropped(uci):
    uci.send("position fen 4k3/8/8/8/8/8/8/4K2R w KQkq - 0 1")
    assert uci.ask("fen") == "4k3/8/8/8/8/8/8/4K2R w K - 0 1"
