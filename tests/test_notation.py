import pytest

from engine.board import GameState
from engine.notation import findSan, mainLine, pgn, readPgn, san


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


def find(fen, text):
    move = findSan(text, GameState(fen).getValidMoves())
    return move and move.uci()


@pytest.mark.parametrize("fen", [
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "r2q1rk1/pP1p2pp/Q4n2/bbp1p3/Np6/1B3NBn/pPPP1PPP/R3K2R b KQ - 0 1",
    "4k3/P6P/2N1N3/1Q3Q2/4Q3/2N1N3/8/4K3 w - - 0 1",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
])
def test_reading_moves_is_the_reverse_of_writing_them(fen):
    gs = GameState(fen)
    moves = gs.getValidMoves()
    for move in moves:
        assert findSan(san(gs, move, moves), moves) is move


@pytest.mark.parametrize("fen,text,uci", [
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "0-0", "e1g1"),
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "O-O-O!?", "e1c1"),
    ("8/P6k/8/8/8/8/8/K7 w - - 0 1", "a8Q", "a7a8q"),
    ("8/P6k/8/8/8/8/8/K7 w - - 0 1", "a8", "a7a8q"),
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "exd6e.p.", "e5d6"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "Ng1-f3", "g1f3"),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e4", "e2e4"),
    ("8/7k/8/8/8/8/K7/R5R1 w - - 0 1", "Rd1", None),  # which rook?
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e5", None),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e4=Q", None),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "hello", None),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "", None),
])
def test_reading_what_other_programs_write(fen, text, uci):
    assert find(fen, text) == uci


CHESS_COM = """[Event "Live Chess"]
[White "a"]
[Black "b \\"c\\""]
[Result "1-0"]

1. e4 {[%clk 0:02:59.9]} 1... e5 {[%clk 0:02:59]} 2. Qh5?! {a comment (with [Tag "x"] in it)} 2... Nc6
3. Bc4 $1 Nf6?? 4. Qxf7# 1-0
"""


@pytest.mark.parametrize("text", [CHESS_COM, CHESS_COM.replace("\n", "\r\n"), CHESS_COM.replace("\n", " "),
                                  "Here is my game:\n" + CHESS_COM])
def test_reading_a_pgn_file(text):
    (tags, moves), = readPgn(text)
    assert tags == {"Event": "Live Chess", "White": "a", "Black": 'b "c"', "Result": "1-0"}
    assert mainLine(moves) == ["e4", "e5", "Qh5?!", "Nc6", "Bc4", "Nf6??", "Qxf7#"]


def test_reading_several_games():
    games = readPgn(CHESS_COM + "\n" + pgn(["d4", "d5"], {"White": "x"}) + pgn(["c4"], {"White": "y"}, "1/2-1/2"))
    assert [tags["White"] for tags, _ in games] == ["a", "x", "y"]
    assert [len(mainLine(moves)) for _, moves in games] == [7, 2, 1]


@pytest.mark.parametrize("text,moves", [
    ("1.e4 (1.d4 d5 (1...Nf6 2.c4) 2.c4) 1...c5 2.Nf3 (2.Nc3) d6 ; not 3.Qh5\n3.d4 *", "e4 c5 Nf3 d6 d4"),
    ("e4 e5 Nf3", "e4 e5 Nf3"),
    ("1. O-O 0-0-0 2. exd6 e.p. +- N 1/2-1/2 3. e4", "O-O 0-0-0 exd6"),
    (")) 1. e4 ((", "e4"),
    ("{never closed 1. e4", ""),
    ("hello", ""),
])
def test_only_the_main_line_is_read(text, moves):
    assert mainLine(text) == moves.split()


@pytest.mark.parametrize("text", ["", " \n ", '[Event "x"]'])
def test_no_games(text):
    assert readPgn(text) == []


def test_pgn():
    text = pgn(["e4", "e5", "Nf3"], {"White": "Player", "Date": "2026.01.02"}, "1/2-1/2")
    assert text == """[Event "?"]
[Site "?"]
[Date "2026.01.02"]
[Round "?"]
[White "Player"]
[Black "?"]
[Result "1/2-1/2"]

1. e4 e5 2. Nf3 1/2-1/2
"""


def test_pgn_from_a_position_where_black_moves_first():
    fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    text = pgn(["e5", "Nf3", "Nc6"], {}, startFen=fen)
    assert f'[SetUp "1"]\n[FEN "{fen}"]\n\n1... e5 2. Nf3 Nc6 *\n' in text


def test_pgn_wraps_long_games_and_escapes_quotes():
    text = pgn(["Nf3", "Nf6", "Ng1", "Ng8"] * 50, {"White": 'a "b" \\'})
    assert all(len(line) <= 80 for line in text.splitlines())
    assert '[White "a \\"b\\" \\\\"]' in text
