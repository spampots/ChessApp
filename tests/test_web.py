"""
The website: its rules and notation compared with the Python engine, and all of its pages
used in a real browser. Needs Node and the engine compiled for browsers (python
tools/build_web.py), and for the pages also Chrome or Edge. Without them these tests are skipped.
"""
import json
import pathlib
import random
import shutil
import subprocess
import threading

import pytest

from engine.board import STARTING_FEN
from engine.notation import pgn, san
from gui.game import Game
from tools.serve_web import makeServer

TESTS = pathlib.Path(__file__).parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE or not (TESTS.parent / "web" / "engine" / "rules.js").exists(),
                                reason="needs Node and python tools/build_web.py")


def node(script, *args, input=None):
    """Runs a script from this folder and returns what it prints."""
    done = subprocess.run([NODE, "--no-warnings", str(TESTS / script), *map(str, args)], input=input, timeout=300,
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode == 3:
        pytest.skip("needs Chrome or Edge")
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


STARTS = [
    STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",  # castling and pins
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",  # en passant that would expose the king
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",  # promotions
    "1k6/8/8/8/Q6Q/8/8/2K4Q w - - 0 30",  # three queens that can go to the same square
    "7k/8/6K1/8/8/8/8/5Q2 b - - 96 80",  # the 50-move rule is close
    "8/8/8/8/8/1kn5/8/K7 b - - 0 1",  # neither side can win
]


def test_same_rules_and_notation_as_python():
    rng = random.Random(7)
    games = []
    for i in range(70):
        game = Game(humans="wb", startFen=STARTS[i % len(STARTS)])
        while game.result is None and len(game.notation) < 80:
            game.play(rng.choice(game.validMoves))
        games.append(game)

    request = [{"start": game.startFen, "moves": game.uciMoves()} for game in games]
    results = set()
    for game, found in zip(games, json.loads(node("web_rules.mjs", input=json.dumps(request)))):
        replay = Game(humans="wb", startFen=game.startFen)
        for move, position in zip([*game.uciMoves(), None], found["positions"]):
            gs = replay.gs
            assert position["fen"] == gs.getFen()
            assert position["check"] == gs.inCheck(), gs.getFen()
            assert position["moves"] == {m.uci(): san(gs, m, replay.validMoves) for m in replay.validMoves}, gs.getFen()
            if move:
                replay.playUci(move)
        assert found["notation"] == game.notation
        assert found["result"] == (game.result and {"winner": game.result[0], "reason": game.result[1]})
        assert found["captured"] == [game.capturedBy("w"), game.capturedBy("b")]
        assert found["lead"] == game.materialLead("w")
        assert found["pgn"] == pgn(game.notation, {"White": 'A "B" \\ C'}, game.pgnResult(), game.startFen)
        assert found["mainLine"] == game.notation
        assert found["loaded"] == game.uciMoves()
        assert found["white"] == 'A "B" \\ C'
        results.add(game.result and game.result[1])
    assert {"checkmate", "insufficient material", "the 50-move rule"} <= results  # so that they have been compared


@pytest.mark.parametrize("threads", [True, False], ids=["with threads", "without threads"])
def test_pages(threads):
    with makeServer(port=0, threads=threads) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            node("web_pages.mjs", f"http://localhost:{server.server_port}/")
        finally:
            server.shutdown()
