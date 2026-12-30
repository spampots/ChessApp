"""Tests for the desktop game, driving the real window code with simulated input."""
import os
import time

import pytest

p = pytest.importorskip("pygame")
os.environ["SDL_VIDEODRIVER"] = "dummy"  # draw to memory, without opening a window

from engine.board import GameState, Move  # noqa: E402
from gui import game_screen, main as gui, theme, window  # noqa: E402
from gui.game import Game  # noqa: E402
from gui.game_screen import GameScreen  # noqa: E402
from gui.uci_engine import EngineError, UciEngine  # noqa: E402

needsEngine = pytest.mark.skipif(not os.path.exists(gui.ENGINE_PATH), reason="C++ engine not built")


@pytest.fixture
def screen(monkeypatch):
    monkeypatch.setattr(game_screen, "ANIMATION_FRAMES", 1)
    surface = window.openWindow()
    p.display.set_mode((window.WIDTH, window.HEIGHT))  # one window pixel per canvas pixel
    theme.load()
    yield surface
    p.quit()


@pytest.fixture
def engine():
    process = UciEngine(gui.ENGINE_PATH)
    yield process
    process.close()


def center(view, square):
    """The middle of a square such as "e2", in window coordinates."""
    return view.squareRect(Move.ranksToRows[square[1]], Move.filesToCols[square[0]]).center


def clickAt(view, pos):
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=pos))
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=pos))


def click(view, square):
    clickAt(view, center(view, square))


def drag(view, start, end):
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=center(view, start)))
    view.handleEvent(p.event.Event(p.MOUSEMOTION, pos=center(view, end), rel=(0, 0), buttons=(1, 0, 0)))
    view.draw()
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=center(view, end)))


def pressButton(view, label):
    clickAt(view, next(rect.center for name, rect, _ in view.buttons if name == label))


def press(view, key):
    view.handleEvent(p.event.Event(p.KEYDOWN, key=key))


def waitForEngine(view, movesPlayed):
    """Runs the game loop until that many moves have been played in total."""
    deadline = time.time() + 10
    while len(view.game.gs.movelog) < movesPlayed:
        assert time.time() < deadline, "the engine did not move"
        view.update()
        view.draw()
        time.sleep(0.005)


def loadFen(game, fen):
    game.gs = GameState(fen)
    game._refresh()


@pytest.mark.parametrize("flipped", [False, True])
def test_clicking_moves_a_piece(screen, flipped):
    view = GameScreen(screen, Game("wb"), None, flipped)
    click(view, "e2")
    view.draw()
    click(view, "e4")
    click(view, "e7")
    click(view, "e5")
    assert view.game.uciMoves() == ["e2e4", "e7e5"]


def test_black_is_at_the_bottom_when_flipped(screen):
    view = GameScreen(screen, Game("b"), None, True)
    assert view.squareAt((10, window.HEIGHT - 10)) == (Move.ranksToRows["8"], Move.filesToCols["h"])


def test_illegal_clicks_do_nothing(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    click(view, "e7")  # not White's piece
    assert view.selected is None
    click(view, "e2")
    click(view, "e5")  # too far
    assert view.game.uciMoves() == [] and view.selected is None
    click(view, "e2")
    click(view, "g1")  # another own piece: switches the selection
    click(view, "f3")
    assert view.game.uciMoves() == ["g1f3"]


@pytest.mark.parametrize("flipped", [False, True])
def test_dragging_moves_a_piece(screen, flipped):
    view = GameScreen(screen, Game("wb"), None, flipped)
    drag(view, "g1", "f3")
    drag(view, "e7", "e5")
    assert view.game.notation == ["Nf3", "e5"]


def test_dropping_a_piece_somewhere_illegal_puts_it_back(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    drag(view, "e2", "e5")
    assert view.game.uciMoves() == [] and view.dragPos is None
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=center(view, "e2")))
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=(window.WIDTH - 5, 300)))  # off the board
    assert view.game.uciMoves() == [] and view.dragPos is None


def test_clicking_a_piece_twice_lets_go_of_it(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    click(view, "e2")
    assert view.selected
    click(view, "e2")
    assert view.selected is None


def test_side_panel_buttons(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    drag(view, "e2", "e4")
    drag(view, "e7", "e5")
    pressButton(view, "Take back")
    assert view.game.notation == ["e4"]
    pressButton(view, "Flip board")
    assert view.flipped
    pressButton(view, "Restart")
    assert view.game.notation == []
    pressButton(view, "Menu")
    assert view.finished


def test_captured_pieces_and_material(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    for uci in ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3", "a7a6", "c3d5"]:
        view.game.playUci(uci)
    assert view.game.capturedBy('w') == ["bQ", "bp"] and view.game.capturedBy('b') == ["wp"]
    assert view.game.materialLead('w') == 9 and view.game.materialLead('b') == -9
    view.draw()


def test_long_games_keep_the_latest_moves_in_view(screen):
    game = Game("wb")
    for uci in ["g1f3", "g8f6", "f3g1", "f6g8", "a2a3", "a7a6"] + ["b2b3", "b7b6"]:
        game.playUci(uci)
    game.notation = game.notation * 6  # far more than fits
    GameScreen(screen, game, None, False).draw()


def test_promotion_offers_a_choice(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    loadFen(view.game, "8/P6k/8/8/8/8/8/K7 w - - 0 1")
    click(view, "a7")
    click(view, "a8")
    assert view.game.uciMoves() == [] and len(view.promotion) == 4
    view.draw()
    press(view, p.K_ESCAPE)  # cancels the promotion, not the game
    assert view.promotion is None and not view.finished

    click(view, "a7")
    click(view, "a8")
    knight = [m.promotionChoice for m in view.promotion].index('N')
    clickAt(view, view.promotionRects()[knight].center)
    assert view.game.uciMoves() == ["a7a8n"]
    assert view.game.gs.board[0][0] == "wN"


def test_castling_and_en_passant(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    for uci in ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6", "a6a5", "g1f3", "a5a4", "f1e2", "a4a3", "e1g1"]:
        click(view, uci[:2])
        click(view, uci[2:4])
    assert view.game.uciMoves()[-1] == "e1g1"
    assert view.game.gs.board[7][5] == "wR" and view.game.gs.board[3][3] == "--"


def test_game_over_text_and_restart(screen):
    game = Game("wb")
    view = GameScreen(screen, game, None, False)
    for uci in ["f2f3", "e7e5", "g2g4", "d8h4"]:
        game.playUci(uci)
    assert game.statusText() == "Black wins by checkmate"
    assert game.notation == ["f3", "e5", "g4", "Qh4#"]
    view.draw()
    click(view, "e2")
    assert view.selected is None  # no moves after the game has ended
    press(view, p.K_r)
    assert game.result is None and game.uciMoves() == []


def test_undo_between_two_players_takes_back_one_move(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    view.game.playUci("e2e4")
    view.game.playUci("e7e5")
    press(view, p.K_LEFT)
    assert view.game.uciMoves() == ["e2e4"]


@needsEngine
def test_engine_replies_and_undo_returns_to_the_players_turn(screen, engine):
    view = GameScreen(screen, Game("w", "depth 1"), engine, False)
    click(view, "e2")
    click(view, "e4")
    waitForEngine(view, 2)
    press(view, p.K_LEFT)
    assert view.game.uciMoves() == [] and view.game.humanToMove()


@needsEngine
def test_engine_opens_when_the_player_is_black(screen, engine):
    view = GameScreen(screen, Game("b", "depth 1"), engine, True)
    click(view, "e7")  # ignored: it is the engine's turn
    assert view.selected is None
    waitForEngine(view, 1)
    assert view.game.humanToMove()


@needsEngine
def test_window_stays_responsive_and_old_answers_are_dropped(screen, engine):
    # Take back a move while the engine is still thinking about it.
    view = GameScreen(screen, Game("w", "movetime 3000"), engine, False)
    click(view, "e2")
    click(view, "e4")
    start = time.perf_counter()
    view.update()
    view.draw()
    assert engine.thinking and time.perf_counter() - start < 0.5
    press(view, p.K_LEFT)
    assert view.game.uciMoves() == []

    # The answer to e2e4 must not be played as the answer to d2d4.
    view.game.engineLimit = "depth 1"
    click(view, "d2")
    click(view, "d4")
    waitForEngine(view, 2)
    assert engine.cancelled == 0
    assert view.game.uciMoves()[0] == "d2d4"


@needsEngine
def test_engine_plays_itself_to_the_end(screen, engine, monkeypatch):
    monkeypatch.setattr(GameScreen, "animateMove", lambda self, move: None)
    view = GameScreen(screen, Game("", "depth 1"), engine, False)
    deadline = time.time() + 60
    while view.game.result is None:
        assert time.time() < deadline
        view.update()
    view.draw()
    assert len(view.game.notation) == len(view.game.gs.movelog)


def test_missing_engine_is_an_error_the_window_can_show():
    with pytest.raises(EngineError):
        UciEngine("no-such-engine")


@needsEngine
def test_engine_crash_is_reported(engine):
    engine.process.kill()
    engine.process.wait()
    with pytest.raises(EngineError):
        for _ in range(200):
            engine.poll()
            time.sleep(0.01)


def test_menu_returns_the_clicked_button(screen):
    p.event.clear()
    p.event.post(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=(window.WIDTH // 2, 300 + 84 + 30)))
    assert gui.showMenu(screen, "Difficulty", ["Easy", "Medium", "Hard"]) == "Medium"
    p.event.post(p.event.Event(p.KEYDOWN, key=p.K_ESCAPE))
    assert gui.showMenu(screen, "Difficulty", ["Easy", "Medium", "Hard"]) is None


@pytest.mark.parametrize("size,pos", [
    ((528, 384), (264, 207)),     # half size
    ((2112, 1536), (1056, 828)),  # double size
    ((2000, 768), (1000, 414)),   # too wide: the canvas is centered
])
def test_clicks_land_correctly_when_the_window_is_resized(screen, size, pos):
    p.display.set_mode(size)
    p.event.clear()
    p.event.post(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=pos))
    assert gui.showMenu(screen, "Difficulty", ["Easy", "Medium", "Hard"]) == "Medium"


@pytest.mark.parametrize("desktop", [(1280, 720), (1366, 768), (1536, 864), (1920, 1080), (800, 600)])
def test_window_fits_on_small_screens(desktop):
    width, height = window.windowSize(desktop)
    assert width <= desktop[0] and height <= desktop[1] - 90
    assert abs(width / height - window.WIDTH / window.HEIGHT) < 0.01


def test_window_is_full_size_when_there_is_room():
    assert window.windowSize((1707, 960)) == (window.WIDTH, window.HEIGHT)


@needsEngine
def test_opening_name_appears_and_goes_away_with_undo(screen, engine):
    view = GameScreen(screen, Game("w", "depth 1"), engine, False)
    for uci in ["e2e4", "c7c5"]:
        view.game.playUci(uci)
    assert view.game.openingName() == ""
    drag(view, "g1", "f3")
    waitForEngine(view, 4)
    assert view.game.openingName().startswith("Sicilian Defense")
    drag(view, "a2", "a3")  # leaves the book: the name stays
    waitForEngine(view, 6)
    assert view.game.openingName().startswith("Sicilian Defense")
    view.draw()
    press(view, p.K_LEFT)
    press(view, p.K_LEFT)
    assert view.game.uciMoves() == ["e2e4", "c7c5"] and view.game.openingName() == ""
    press(view, p.K_r)
    assert view.game.openingName() == ""


@needsEngine
def test_opening_names_fit_in_the_side_panel(screen):
    if not p.font.match_font("segoeui"):
        pytest.skip("widths are only known for the font the Windows game uses")
    names = [line.split(" = ")[0] for line in open(theme.resourcePath("cpp/openings.txt"), encoding="utf-8")
             if " = " in line]
    for name in names:
        family, _, variation = name.partition(": ")
        assert theme.font(17, True).size(family)[0] <= game_screen.PANEL.width - 28, name
        assert theme.font(15).size(variation)[0] <= game_screen.PANEL.width - 28, name
