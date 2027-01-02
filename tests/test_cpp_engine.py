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
from engine.rules import positionKey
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
    # "Plain" turns off everything the Python engine does not have.
    uci.send("setoption name Plain value true")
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


def test_keeps_looking_for_a_shorter_mate(uci):
    fen = "5rk1/1p2bp1p/3p2p1/p2p3P/P5n1/4P1P1/1PqP1n2/1RB3K1 w - - 0 26"
    uci.send("setoption name MultiPV value 3", f"position fen {fen}", "go movetime 5000")
    best = [line for line in uci.until("bestmove") if " multipv 1 " in line]
    assert "score mate -2" in best[-1]


@pytest.mark.parametrize("fen", [
    "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",  # checkmate
    "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",  # stalemate
])
def test_no_move_when_the_game_is_over(uci, fen):
    uci.send(f"position fen {fen}")
    assert uci.ask("go depth 3", "bestmove") == "bestmove (none)"


def test_only_move_is_played_at_once_on_a_clock(uci):
    uci.send("position fen 7k/8/8/8/8/8/1r6/7K w - - 0 1")
    start = time.perf_counter()
    assert uci.ask("go wtime 100000 btime 100000", "bestmove") == "bestmove h1g1"
    assert time.perf_counter() - start < 1


def test_only_move_is_still_analysed(uci):
    # This used to stop at depth 1, so the analysis board kept showing a wrong score.
    uci.send("position fen 1r6/p4p2/2b1B2n/1p1p2P1/1PPkpB2/3P2R1/P1N2P1P/R2K4 b - - 2 31", "go movetime 5000")
    assert "score mate -2" in uci.until("bestmove")[-2]
    uci.send("position fen k1R3nr/6b1/5p1p/2B3pb/2PpPP2/8/3P4/4KB2 b - - 0 39", "go movetime 200")
    assert int(uci.until("bestmove")[-2].split()[2]) > 5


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


# ---- Search improvements ----

def test_key_depends_only_on_the_position(uci):
    # makeMove() updates the key as it goes. It must equal the key of the same
    # position set up from scratch, and differ from every other position's.
    rng, keys = random.Random(3), {}
    for _ in range(20):
        gs, played = GameState(), []
        while len(played) < 80 and (moves := gs.getValidMoves()):
            move = rng.choice(moves)
            gs.makeMove(move)
            played.append(move.uci())
            uci.send("position startpos moves " + " ".join(played))
            key = uci.ask("key")
            uci.send(f"position fen {gs.getFen()}")
            assert uci.ask("key") == key, gs.getFen()
            assert keys.setdefault(key, positionKey(gs)) == positionKey(gs)


def test_finds_a_draw_by_repetition(uci):
    # White is far behind and about to be mated, but can check forever with
    # Qe8+ Kh7, Qh5+ Kg8.
    uci.send("position fen 6k1/6p1/8/7Q/8/1q6/r7/6K1 w - - 0 1")
    assert uci.scores(8)[-1] == "cp 0"


def test_avoids_a_draw_by_repetition_when_winning(uci):
    # White is a rook up. The position after Kf1-e1 has occurred twice already.
    fen = "4k3/8/8/8/8/8/8/R4K2 w - - 0 1"
    shuffle = "f1e1 e8d8 e1f1 d8e8 f1e1 e8d8 e1f1 d8e8"
    uci.send(f"position fen {fen} moves {shuffle}")
    assert uci.ask("go depth 6", "bestmove") != "bestmove f1e1"


def test_knows_the_50_move_rule(uci):
    # The rook can't force mate within the one move left.
    uci.send("position fen 4k3/8/8/8/8/8/8/R4K2 w - - 98 80")
    assert uci.scores(6)[-1] == "cp 0"
    # Checkmate on the very last move still counts.
    uci.send("position fen 6k1/5ppp/8/8/8/8/8/R4K2 w - - 99 80")
    assert uci.scores(4)[-1] == "mate 1"


@pytest.mark.parametrize("fen,mate", [
    ("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", 1),
    ("kbK5/pp6/1P6/8/8/8/8/R7 w - - 0 1", 2),                                # Morphy
    ("r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1", 3),
])
def test_finds_forced_mates(uci, fen, mate):
    uci.send(f"position fen {fen}")
    assert uci.scores(9)[-1] == f"mate {mate}"


def moves_to_mate(uci, fen, level, nodes=50000):
    """The level plays the side to move and the full engine defends. Returns None if it doesn't win."""
    gs, played = GameState(fen), []
    while gs.halfmoveClock < 100 and (moves := gs.getValidMoves()):
        uci.send(f"setoption name Level value {0 if len(played) % 2 else level}",
                 f"position fen {fen} moves {' '.join(played)}")
        played.append(uci.ask(f"go nodes {nodes}", "bestmove").split()[1])
        gs.makeMove(next(m for m in moves if m.uci() == played[-1]))
    return (len(played) + 1) // 2 if gs.inCheck() and not gs.getValidMoves() else None


@pytest.mark.parametrize("level,limit", [(0, 20), (5, 20), (4, 20), (3, 20), (2, 20), (1, 40)])
def test_every_level_can_mate_with_a_rook(uci, level, limit):
    # Mate in 13. In the game this is from, the engine only moved back and forth.
    moves = moves_to_mate(uci, "7r/8/8/4K3/8/1k6/8/8 b - - 0 1", level)
    assert moves and moves <= limit


@pytest.mark.parametrize("fen,limit", [  # limit: a little more than the longest mate there is with these pieces
    pytest.param("8/8/8/3k4/8/8/8/KQ6 w - - 0 1", 12, id="queen"),
    pytest.param("8/8/8/3k4/8/8/8/KBB5 w - - 0 1", 22, id="two-bishops"),
    pytest.param("8/8/8/3k4/8/8/8/KBN5 w - - 0 1", 38, id="bishop-and-knight"),
    pytest.param("knb5/8/8/8/4K3/8/8/8 b - - 0 1", 38, id="bishop-and-knight-other-colors"),
])
def test_mates_a_bare_king(uci, fen, limit):
    moves = moves_to_mate(uci, fen, level=0, nodes=300000)
    assert moves and moves <= limit


@pytest.mark.parametrize("pieces", ["K7", "KB6", "KN6", "KNN5", "KB1B4"])
def test_knows_when_there_is_too_little_left_to_win(uci, pieces):
    uci.send(f"position fen 8/8/8/3k4/8/8/8/{pieces} w - - 0 1")
    assert set(uci.scores(6)) == {"cp 0"}
    uci.send(f"position fen {pieces.lower()}/8/8/8/3K4/8/8/8 w - - 0 1")
    assert set(uci.scores(6)) == {"cp 0"}


def test_taking_the_last_pawn_is_worth_it(uci):
    # Against a bare king the score is worked out differently, but it must not
    # drop: here that would mean valuing White's own far-advanced pawns less.
    uci.send("position fen 8/8/1P1P4/8/k6p/8/1K6/7R w - - 0 1")
    assert uci.ask("go depth 1", "bestmove") == "bestmove h1h4"


def test_a_lone_pawn_still_counts(uci):
    uci.send("position fen 8/8/8/8/8/k7/6P1/K7 w - - 0 1")  # too far away to catch
    kind, score = uci.scores(12)[-1].split()
    assert kind == "mate" or int(score) > 500


def test_node_limit(uci):
    uci.send("setoption name Threads value 4", f"position fen {POSITIONS['kiwipete'][0]}")
    answers = []
    for _ in range(2):  # the same every time, because only one thread is used
        uci.send("ucinewgame", f"position fen {POSITIONS['kiwipete'][0]}", "go nodes 20000")
        *infos, best = uci.until("bestmove")
        assert 5000 < int(infos[-1].split()[infos[-1].split().index("nodes") + 1]) <= 20000
        answers.append(best)
    assert answers[0] == answers[1]


def lines(uci, limit):
    """The lines from the last depth, as (number, score, first move)."""
    uci.send("go " + limit)
    infos = [line.split() for line in uci.until("bestmove") if " multipv " in line]
    def score(words):
        kind, value = words[words.index("score") + 1:words.index("score") + 3]
        return int(value) if kind == "cp" else (100000 if int(value) > 0 else -100000)
    return [(int(w[w.index("multipv") + 1]), score(w), w[w.index("pv") + 1])
            for w in infos if w[2] == infos[-1][2]]


def test_multipv_finds_the_best_moves_in_order(uci):
    fen = "r3k3/pp6/8/3q1r2/4P3/8/PP6/R3K3 w - - 0 1"  # takes the queen, takes the rook, or neither
    uci.send("setoption name MultiPV value 3", f"position fen {fen}")
    found = lines(uci, "depth 5")
    assert [number for number, _, _ in found] == [1, 2, 3]
    assert [move for _, _, move in found[:2]] == ["e4d5", "e4f5"]
    scores = [score for _, score, _ in found]
    assert scores == sorted(scores, reverse=True) and scores[0] - scores[1] > 200


def test_multipv_with_fewer_moves_than_lines(uci):
    uci.send("setoption name MultiPV value 5", "position fen 7k/8/8/8/8/8/1r6/7K w - - 0 1")  # one legal move
    assert [move for _, _, move in lines(uci, "depth 4")] == ["h1g1"]


def test_the_best_line_is_the_same_with_multipv(uci):
    # Without the table, looking for more lines can't change what is found for the first.
    uci.send("setoption name Plain value true", f"position fen {POSITIONS['kiwipete'][0]}")
    alone = uci.scores(4)[-1]
    uci.send("setoption name MultiPV value 4")
    assert f"cp {lines(uci, 'depth 4')[0][1]}" == alone


def test_low_levels_vary_their_moves_and_high_levels_do_not(uci):
    def moves(level):
        uci.send(f"setoption name Level value {level}")
        found = set()
        for _ in range(12):
            uci.send("ucinewgame", "position startpos")
            found.add(uci.ask("go movetime 1000", "bestmove"))
        return found
    assert len(moves(1)) >= 3
    assert len(moves(5)) == 1


def test_low_levels_play_the_mates_they_see(uci):
    # There are slower mates too, and picking one at random each time could go on forever.
    uci.send("setoption name Level value 2", "position fen 7k/p7/6K1/8/8/8/8/5Q2 w - - 0 1")
    assert {uci.ask("go movetime 1000", "bestmove") for _ in range(10)} == {"bestmove f1f8"}


def test_the_lowest_level_always_has_moves_to_choose_from(uci):
    # Its few positions can run out before all lines are searched once.
    uci.send("setoption name Level value 1", f"position fen {POSITIONS['kiwipete'][0]}")
    assert len(lines(uci, "movetime 1000")) == 10


def test_level_does_not_limit_analysis(uci):
    uci.send("setoption name Level value 1", "position startpos", "go infinite")
    uci.until("info depth 9")
    assert uci.ask("stop", "bestmove") != "bestmove (none)"


@pytest.mark.parametrize("fen,mate", [
    ("kbK5/pp6/1P6/8/8/8/8/R7 w - - 0 1", 2),
    ("r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1", 3),
])
def test_threads_agree_on_forced_mates(uci, fen, mate):
    uci.send("setoption name Threads value 4", f"position fen {fen}")
    assert uci.scores(9)[-1] == f"mate {mate}"


def test_threads_can_be_changed_between_searches(uci):
    rng = random.Random(8)
    uci.send("setoption name Hash value 1")  # small, so that threads keep writing the same entries
    for fen in random_positions(40, seed=9):
        legal = {move.uci() for move in GameState(fen).getValidMoves()} or {"(none)"}
        uci.send(f"setoption name Threads value {rng.choice([1, 2, 3, 8])}", f"position fen {fen}")
        for limit in ("movetime 1", "movetime 20", "depth 5"):
            assert uci.ask("go " + limit, "bestmove").split()[1] in legal, fen


def test_threads_stop_on_request(uci):
    uci.send("setoption name Threads value 4", "position startpos")
    uci.ask("isready", "readyok")  # starting the engine can take longer than stopping it
    for _ in range(20):
        uci.send("go infinite")
        start = time.perf_counter()
        assert uci.ask("stop", "bestmove") != "bestmove (none)"
        assert time.perf_counter() - start < 1


def test_quits_while_threads_are_searching():
    engine = Uci()
    engine.send("setoption name Threads value 4", "position startpos", "go infinite")
    engine.until("info depth 5")
    engine.send("quit")
    assert engine.process.wait(timeout=5) == 0


def test_plain_mode_is_the_same_with_threads(uci):
    # Threads only help through the table, which plain mode doesn't use.
    uci.send("setoption name Plain value true", f"position fen {POSITIONS['kiwipete'][0]}")
    alone = uci.scores(5)
    uci.send("setoption name Threads value 4")
    assert uci.scores(5) == alone


def test_hash_size_can_be_changed(uci):
    uci.send("setoption name Hash value 1", "position startpos")
    assert uci.ask("go depth 6", "bestmove") != "bestmove (none)"


# ---- Opening book ----

def bookLines():
    text = (ROOT / "cpp" / "openings.txt").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    return [(name, moves.split()) for name, moves in (line.split(" = ") for line in lines)]


@pytest.fixture
def book(uci):
    uci.send("setoption name OwnBook value true")
    yield uci
    uci.send("setoption name OwnBook value false")


def test_book_lines_are_legal():
    for name, moves in bookLines():
        gs = GameState()
        for text in moves:
            move = next((m for m in gs.getValidMoves() if m.uci() == text.rstrip("?")), None)
            assert move, f"{text} is illegal in {name}"
            gs.makeMove(move)


def test_book_is_built_in_and_every_position_is_found(book):
    positions = set()
    for _, moves in bookLines():
        for i in range(len(moves)):
            if not moves[i].endswith("?"):
                positions.add(" ".join(moves[:i]).replace("?", ""))
    assert len(positions) > 2000
    for played in positions:
        book.send("position startpos moves " + played, "go depth 1")
        lines = book.until("bestmove")
        # Book answers come without a search, so without "info depth" lines.
        assert not any(line.startswith("info depth") for line in lines), played


def test_book_varies_its_moves(book):
    book.send("position startpos")
    first = {book.ask("go depth 1", "bestmove") for _ in range(200)}
    assert {"bestmove e2e4", "bestmove d2d4"} <= first


@pytest.mark.parametrize("played,weak,reply", [
    ("e2e4 e7e5 g1f3", {"f7f5", "f7f6", "d8f6", "d8e7", "d7d5"}, None),   # Latvian, Damiano and others
    ("e2e4 e7e5", {"d1h5", "f2f4", "d1f3"}, None),                         # Wayward Queen, King's Gambit
    ("e2e4 e7e5 d1h5", set(), {"b8c6"}),                                   # but it knows what to answer
    ("d2d4 e7e5", set(), {"d4e5"}),
])
def test_book_answers_weak_moves_but_never_plays_them(book, played, weak, reply):
    book.send("position startpos moves " + played)
    answers = {book.ask("go depth 1", "bestmove").split()[1] for _ in range(300)}
    assert not answers & weak
    assert reply is None or answers == reply


def test_book_finds_transpositions(book):
    # The Queen's Gambit Declined by a move order that no line uses.
    book.send("position startpos moves c2c4 e7e6 d2d4 d7d5", "go depth 1")
    assert any("info string opening Queen's Gambit Declined" in line for line in book.until("bestmove"))


@pytest.mark.parametrize("moves,name", [
    ("e2e4 c7c5", "Sicilian Defense"),
    ("e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 g7g6", "Sicilian Defense: Dragon"),
    ("e2e4 e7e5 g1f3 b8c6 f1b5", "Ruy Lopez"),
])
def test_book_names_openings_as_soon_as_they_are_clear(book, moves, name):
    book.send("position startpos moves " + moves, "go depth 1")
    opening = next(line for line in book.until("bestmove") if "opening" in line)
    assert opening.removeprefix("info string opening ").startswith(name)


@pytest.mark.parametrize("position,name", [
    ("startpos", ""),
    ("startpos moves e2e4 c7c5", "Sicilian Defense"),
    ("startpos moves e2e4 c7c5 a2a3 h7h6 h2h3", "Sicilian Defense"),            # left the book: the last name stays
    ("startpos moves c2c4 e7e6 d2d4 d7d5", "Queen's Gambit Declined"),          # another move order
    ("fen 4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", ""),
])
def test_opening_command_names_the_game_without_playing_from_the_book(uci, position, name):
    uci.send("position " + position)
    assert uci.ask("opening", "info string opening").removeprefix("info string opening").strip() == name
    assert any(line.startswith("info depth") for line in (uci.send("go depth 1"), uci.until("bestmove"))[1])


def test_book_does_not_guess_a_name_too_early(book):
    book.send("position startpos")
    for _ in range(20):
        book.send("go depth 1")
        lines = book.until("bestmove")
        if lines[-1] in ("bestmove e2e4", "bestmove d2d4"):  # these could become almost anything
            assert not any("opening" in line for line in lines)


def test_engine_searches_outside_the_book_and_when_it_is_off(uci):
    uci.send("position startpos", "go depth 2")
    assert any(line.startswith("info depth") for line in uci.until("bestmove"))
    uci.send("setoption name OwnBook value true", "position startpos moves a2a3 a7a6", "go depth 2")
    assert any(line.startswith("info depth") for line in uci.until("bestmove"))
    uci.send("setoption name OwnBook value false")


def test_infinite_analysis_ignores_the_book(book):
    book.send("position startpos", "go infinite")
    book.until("info depth 3")
    book.ask("stop", "bestmove")
