"""Tests for the desktop game, driving the real window code with simulated input."""
import os
import time

import pytest

p = pytest.importorskip("pygame")
os.environ["SDL_VIDEODRIVER"] = "dummy"  # draw to memory, without opening a window

from engine.board import GameState, Move  # noqa: E402
from gui import board_view, canvas, clipboard, files, game_screen, main as gui, settings as saved, theme, window  # noqa: E402
from gui.analysis_screen import EVALUATION_BAR, AnalysisScreen  # noqa: E402
from gui.dialogs import GameDialog, MainMenu, OpponentDialog, PositionDialog, SettingsDialog, runDialog  # noqa: E402
from gui.game import Analysis, Game, playersText  # noqa: E402
from gui.game_screen import GameScreen  # noqa: E402
from gui.uci_engine import EngineError, UciEngine, parseLine  # noqa: E402

needsEngine = pytest.mark.skipif(not os.path.exists(gui.ENGINE_PATH), reason="C++ engine not built")


@pytest.fixture(autouse=True)
def folders(monkeypatch, tmp_path):
    """Keeps the tests away from the real settings and saved games."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(files, "askForFile", lambda saveAs: tmp_path / saveAs)
    return tmp_path


@pytest.fixture
def screen(monkeypatch):
    monkeypatch.setattr(board_view, "ANIMATION_FRAMES", 1)
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 0)
    window.openWindow()
    p.display.set_mode((window.WIDTH, window.HEIGHT))  # one pixel per unit of the layout
    yield canvas.Canvas()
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


def drawWithRightButton(view, start, end):
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=3, pos=center(view, start)))
    view.handleEvent(p.event.Event(p.MOUSEMOTION, pos=center(view, end), rel=(0, 0), buttons=(0, 0, 1)))
    view.draw()
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=3, pos=center(view, end)))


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
    assert view.squareAt((window.BOARD.x + 5, window.BOARD.bottom - 5)) == (Move.ranksToRows["8"], Move.filesToCols["h"])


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


@pytest.mark.parametrize("flipped", [False, True])
def test_drawing_arrows(screen, flipped):
    view = GameScreen(screen, Game("wb"), None, flipped)
    e2, e4, d7 = (6, 4), (4, 4), (1, 3)
    drawWithRightButton(view, "e2", "e4")
    drawWithRightButton(view, "d7", "d7")  # a circle
    assert view.arrows == [(e2, e4), (d7, d7)]
    view.draw()
    drawWithRightButton(view, "e2", "e4")  # the same again removes it
    assert view.arrows == [(d7, d7)]
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=3, pos=center(view, "a1")))
    view.handleEvent(p.event.Event(p.MOUSEMOTION, pos=window.PANEL.center, rel=(0, 0), buttons=(0, 0, 1)))
    view.draw()
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=3, pos=window.PANEL.center))  # outside the board
    assert view.arrows == [(d7, d7)] and view.drawing is None
    click(view, "e5")
    assert view.arrows == [] and not view.game.gs.movelog


def test_arrows_go_away_when_the_position_changes(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    drawWithRightButton(view, "e2", "e4")
    drag(view, "e2", "e4")
    assert view.arrows == []
    drawWithRightButton(view, "e7", "e5")
    press(view, p.K_LEFT)
    assert view.arrows == [] and not view.game.gs.movelog


@needsEngine
def test_arrows_can_be_drawn_while_the_engine_thinks(screen, engine):
    view = GameScreen(screen, Game("b", "depth 1"), engine, False)
    drawWithRightButton(view, "e7", "e5")
    assert view.arrows
    waitForEngine(view, 1)
    assert view.arrows == []  # they were about the position before its move


def test_right_click_puts_back_a_dragged_piece(screen):
    view = GameScreen(screen, Game("wb"), None, False)
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=center(view, "e2")))
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=3, pos=center(view, "e4")))
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=3, pos=center(view, "e4")))
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=center(view, "e4")))
    assert not view.game.gs.movelog and view.selected is None and view.arrows == []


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
    press(view, p.K_ESCAPE)  # cancels the promotion, and never leaves the game
    press(view, p.K_ESCAPE)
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
def test_every_engine_move_takes_a_minimum_time(screen, engine, monkeypatch):
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 0.2)
    view = GameScreen(screen, Game("", "depth 1"), engine, False)
    for played in range(1, 9):
        start = time.monotonic()
        waitForEngine(view, played)
        assert time.monotonic() - start >= 0.2


@needsEngine
def test_a_longer_search_is_not_cut_short_or_delayed(screen, engine, monkeypatch):
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 0.1)
    view = GameScreen(screen, Game("b", "movetime 600"), engine, False)
    for uci in ["a2a3", "h7h6", "h2h3", "a7a6"]:  # out of the book
        view.game.playUci(uci)
    start = time.monotonic()
    waitForEngine(view, 5)
    assert 0.55 <= time.monotonic() - start < 2


@needsEngine
@pytest.mark.parametrize("key", [p.K_LEFT, p.K_r])
def test_a_waiting_answer_is_dropped_when_the_game_changes(screen, engine, monkeypatch, key):
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 60)
    view = GameScreen(screen, Game("w", "depth 1"), engine, False)
    drag(view, "e2", "e4")
    runUntil(view, lambda: view.reply)
    assert view.game.uciMoves() == ["e2e4"] and view.game.statusText() == "Engine is thinking..."
    press(view, key)
    assert view.reply is None and view.game.uciMoves() == []
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 0)
    drag(view, "d2", "d4")
    waitForEngine(view, 2)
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


def postClick(pos):
    for kind in (p.MOUSEBUTTONDOWN, p.MOUSEBUTTONUP):
        p.event.post(p.event.Event(kind, button=1, pos=pos))


def place(dialog, label):
    return next(rect.center for name, rect, _, _ in dialog.buttons() if name == label)


def test_main_menu(screen):
    p.event.clear()
    menu = MainMenu(screen)
    press(menu, p.K_ESCAPE)
    assert not menu.closed  # Esc doesn't quit
    postClick(place(menu, "Analysis board"))
    assert runDialog(menu) == "Analysis board"


def test_choosing_an_opponent(screen):
    levels = {name: rating for name, (_, rating) in gui.LEVELS.items()}
    dialog = OpponentDialog(screen, levels)
    dialog.draw()
    for label in ("Expert", "Black", "Start game"):
        clickAt(dialog, place(dialog, label))
        dialog.draw()
    assert dialog.closed and dialog.result == ("Expert", "Black")
    dialog = OpponentDialog(screen, levels)
    clickAt(dialog, place(dialog, "Back"))
    assert dialog.closed and dialog.result is None


def test_a_button_needs_a_whole_click(screen):
    dialog = OpponentDialog(screen, {"Easy": "", "Hard": ""})
    dialog.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=place(dialog, "Start game")))
    assert not dialog.closed
    dialog.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=(5, 5)))  # the player changed their mind
    assert not dialog.closed
    view = GameScreen(screen, Game("wb"), None, False)
    menu = next(rect.center for name, rect, _ in view.buttons if name == "Menu")
    view.handleEvent(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=menu))
    assert not view.finished
    view.handleEvent(p.event.Event(p.MOUSEBUTTONUP, button=1, pos=center(view, "e4")))
    assert not view.finished


@pytest.mark.parametrize("size", [
    (window.WIDTH // 2, window.HEIGHT // 2),
    (window.WIDTH * 2, window.HEIGHT * 2),
    (window.WIDTH + 500, window.HEIGHT),  # too wide: the game is centered
])
def test_clicks_land_correctly_when_the_window_is_resized(screen, size):
    p.display.set_mode(size)
    p.event.clear()
    menu = MainMenu(screen)
    scale = min(size[0] / window.WIDTH, size[1] / window.HEIGHT)
    left = (size[0] - window.WIDTH * scale) / 2
    x, y = place(menu, "Play a friend")
    postClick((round(left + x * scale), round(y * scale)))
    assert runDialog(menu) == "Play a friend"
    assert screen.surface.get_size() == (window.WIDTH * scale, window.HEIGHT * scale)  # drawn at the real size


@pytest.mark.parametrize("desktop", [(1280, 720), (1366, 768), (1536, 864), (1920, 1080), (2560, 1440), (800, 600)])
def test_window_fits_on_the_screen(desktop):
    width, height = window.windowSize(desktop)
    assert width <= desktop[0] and height <= desktop[1] - 90
    assert abs(width / height - window.WIDTH / window.HEIGHT) < 0.01


@needsEngine
def test_window_is_only_redrawn_when_needed(screen, engine):
    # Nothing moves and nobody touches anything for a second: about ten pictures, not sixty.
    view, drawn = GameScreen(screen, Game("wb"), None, False), []
    draw = view.draw
    view.draw = lambda: (drawn.append(p.time.get_ticks()), draw())
    start = p.time.get_ticks()
    view.update = lambda: view.leave() if p.time.get_ticks() - start > 1000 else None
    p.event.clear()
    gui.runView(view, None)
    assert 3 <= len(drawn) <= 20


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


@pytest.mark.skipif(os.name != "nt", reason="other systems have other fonts, and the packaged game is for Windows")
def test_opening_names_fit_in_the_side_panel(screen):
    names = [line.split(" = ")[0] for line in open(theme.resourcePath("cpp/openings.txt"), encoding="utf-8")
             if " = " in line]
    for name in names:
        family, _, variation = name.partition(": ")
        assert screen.textWidth(family, 17, bold=True) <= window.PANEL.width - 32, name
        assert screen.textWidth(variation, 14) <= window.PANEL.width - 32, name


# ---- Analysis ----

SICILIAN = ["e2e4", "c7c5", "g1f3", "d7d6"]


@pytest.fixture
def analysis(screen, engine):
    settings = saved.Settings(threads=1, memory=16, analysis="depth", depth=5)
    return AnalysisScreen(screen, Analysis(moves=SICILIAN), engine, False, settings)


def runUntil(view, condition):
    deadline = time.time() + 10
    while not condition():
        assert time.time() < deadline, "it never happened"
        view.update()
        view.draw()
        time.sleep(0.005)


def finishAnalysis(view):
    view.update()
    runUntil(view, lambda: not view.engine.thinking)


def test_going_through_the_moves_of_a_line():
    line = Analysis(moves=SICILIAN)
    end = line.gs.getFen()
    line.goTo(1)
    assert line.uciMoves() == ["e2e4"] and line.gs.getFen().split()[1] == "b"
    line.play(line.findMove("c7c5"))  # the next move of the line: the rest stays
    assert line.notation == ["e4", "c5", "Nf3", "d6"]
    line.goTo(99)
    assert line.cursor == 4 and line.gs.getFen() == end
    line.goTo(-5)
    assert line.cursor == 0 and line.gs.getFen() == GameState().getFen()
    line.goTo(1)
    line.play(line.findMove("e7e5"))  # another move: it replaces the rest
    assert line.notation == ["e4", "e5"] and line.cursor == 2


def test_a_line_can_go_on_after_a_draw_but_not_after_mate():
    assert Analysis("8/8/4k3/8/8/4K3/8/8 w - - 0 1").humanToMove()
    assert not Analysis(moves=["f2f3", "e7e5", "g2g4", "d8h4"]).humanToMove()


@needsEngine
def test_analysis_shows_the_best_lines(analysis):
    finishAnalysis(analysis)
    assert len(analysis.shown) == 3 and analysis.stats.depth == 5
    assert analysis.shown[0][2].startswith("3. ")  # White's third move
    assert len({moves.split()[1] for _, _, moves in analysis.shown}) == 3
    assert analysis.statusText() == "White to move, reached depth 5"


@needsEngine
def test_analysis_follows_the_board(analysis):
    finishAnalysis(analysis)
    press(analysis, p.K_LEFT)
    analysis.update()
    assert analysis.shown == [] and analysis.engine.thinking  # nothing left over from the old position
    finishAnalysis(analysis)
    assert analysis.shown[0][2].startswith("2... ")
    drag(analysis, "b8", "c6")
    finishAnalysis(analysis)
    assert analysis.game.notation == ["e4", "c5", "Nf3", "Nc6"]
    press(analysis, p.K_HOME)
    assert analysis.game.cursor == 0
    press(analysis, p.K_END)
    assert analysis.game.cursor == 4
    pressButton(analysis, "|<")
    analysis.draw()
    clickAt(analysis, next(rect.center for rect, index in analysis.moveList.places if index == 2))
    assert analysis.game.uciMoves() == ["e2e4", "c7c5", "g1f3"]


@needsEngine
def test_scores_are_from_whites_side(screen, engine, monkeypatch):
    settings = saved.Settings(analysis="depth", depth=4)
    for side in "wb":  # White is a queen up, whoever is to move
        view = AnalysisScreen(screen, Analysis(f"4k3/pppp4/8/8/8/8/PPPP4/3QK3 {side} - - 0 1"), engine, False, settings)
        finishAnalysis(view)
        assert view.shown[0][0].startswith(("+", "M"))
    view = AnalysisScreen(screen, Analysis("6k1/5ppp/8/8/8/8/5PPP/r5K1 w - - 0 1"), engine, False, settings)
    assert view.game.result == ("b", "checkmate")
    texts, show = [], screen.text
    monkeypatch.setattr(screen, "text", lambda text, *args, **kwargs: (texts.append(text), show(text, *args, **kwargs)))
    view.update()
    view.draw()
    assert not engine.thinking and view.statusText() == "Black wins by checkmate"
    assert "0-1" in texts and "Start" not in texts  # there is nothing left to analyse
    view = AnalysisScreen(screen, Analysis("r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"), engine, False, settings)
    finishAnalysis(view)
    assert view.shown[0][0] == "-M1" and view.statusText() == "Black to move, found mate"


@needsEngine
def test_an_only_move_is_analysed_properly(screen, engine):
    # From a real game. With one legal move, the analysis stopped at depth 1 and kept showing -5.38.
    view = AnalysisScreen(screen, Analysis("8/8/K7/1r6/1k6/8/8/8 w - - 66 111"), engine, False, saved.Settings())
    assert len(view.game.validMoves) == 1
    finishAnalysis(view)
    assert view.shown[0][0] == "-M4" and view.statusText() == "White to move, found mate"


@needsEngine
def test_arrows_show_the_best_moves(screen, engine, monkeypatch):
    def arrows(fen):
        view = AnalysisScreen(screen, Analysis(fen), engine, False, saved.Settings(analysis="depth", depth=6))
        finishAnalysis(view)
        drawn = []
        monkeypatch.setattr(view, "drawArrow", lambda start, end, color, width: drawn.append((start, end, color, width)))
        view.draw()
        return view, drawn

    view, drawn = arrows(GameState().getFen())
    assert len(drawn) == 3 and [color for *_, color, _ in drawn] == [theme.GOOD_MOVE] * 2 + [theme.BEST_MOVE]
    assert drawn[2][3] > max(drawn[0][3], drawn[1][3])  # the best move has the thickest arrow
    view.selected = (6, 4)
    drawn.clear()
    view.draw()
    assert not drawn  # only where the chosen piece can go
    _, drawn = arrows("r3k3/pp6/8/3q4/4P3/8/PP6/R3K3 w - - 0 1")  # only taking the queen is any good
    assert drawn == [((4, 4), (3, 3), theme.BEST_MOVE, 13)]


@needsEngine
def test_analysis_names_the_opening(analysis):
    finishAnalysis(analysis)
    assert analysis.opening == "Sicilian Defense"
    press(analysis, p.K_SPACE)  # also while the engine is off
    press(analysis, p.K_SPACE)
    analysis.goTo(0)
    runUntil(analysis, lambda: analysis.opening == "")
    for start, end in (("d2", "d4"), ("d7", "d5"), ("c2", "c4"), ("e7", "e6")):
        drag(analysis, start, end)
    runUntil(analysis, lambda: analysis.opening == "Queen's Gambit Declined")
    analysis.setPosition(Analysis("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"))
    runUntil(analysis, lambda: analysis.opening == "")


@needsEngine
def test_evaluation_bar_moves_to_the_side_that_is_ahead(screen, engine):
    settings = saved.Settings(analysis="depth", depth=4)
    view = AnalysisScreen(screen, Analysis("4k3/8/8/8/8/8/8/3QK3 w - - 0 1"), engine, True, settings)
    finishAnalysis(view)
    assert view.animating()
    runUntil(view, lambda: not view.animating())
    assert view.whiteShare > 0.9


@needsEngine
def test_analysis_can_be_stopped_and_started(analysis):
    analysis.settings.analysis = "continuous"
    runUntil(analysis, lambda: analysis.shown)
    press(analysis, p.K_SPACE)
    assert not analysis.engine.thinking and analysis.shown
    press(analysis, p.K_LEFT)
    analysis.update()
    analysis.draw()
    assert not analysis.engine.thinking  # stays off on the next position
    bar = {tuple(analysis.screen.surface.get_at((EVALUATION_BAR.centerx, y))) for y in (100, 600)}
    assert bar == {(*theme.SURFACE, 255)}  # rather than what the last position was worth
    clickAt(analysis, analysis.stopButton.center)
    analysis.update()
    assert analysis.engine.thinking


@needsEngine
def test_analysis_pauses_while_the_window_is_minimized(analysis):
    analysis.settings.analysis = "continuous"
    analysis.update()
    assert analysis.engine.thinking
    analysis.handleEvent(p.event.Event(p.WINDOWMINIMIZED))
    analysis.update()
    assert not analysis.engine.thinking
    analysis.handleEvent(p.event.Event(p.WINDOWRESTORED))
    analysis.update()
    assert analysis.engine.thinking


@needsEngine
def test_changing_everything_quickly_leaves_nothing_behind(analysis):
    # Positions and settings change much faster than the engine can answer.
    analysis.settings.analysis = "continuous"
    for i in range(60):
        analysis.goTo(i % 5)
        if i % 7 == 0:
            analysis.engine.useResources(1 + i % 3, 16)
            analysis.searchAgain()
        if i % 11 == 0:
            analysis.setPosition(Analysis(moves=SICILIAN))
        analysis.update()
        analysis.draw()
    analysis.goTo(4)
    analysis.settings.analysis = "depth"
    analysis.searchAgain()
    finishAnalysis(analysis)
    assert analysis.engine.cancelled == 0 and analysis.shown[0][2].startswith("3. ")


@needsEngine
def test_a_weak_level_stays_weak_after_analysis(screen, engine, monkeypatch):
    commands, send = [], engine._send
    monkeypatch.setattr(engine, "_send", lambda command: (commands.append(command), send(command)))
    monkeypatch.setattr(gui, "analyse", lambda *args: None)
    monkeypatch.setattr(gui, "runView", lambda view, onRequest: onRequest("analysis"))
    gui.playGame(screen, Game("w", level=1), engine, False, saved.Settings(), "Menu")
    assert commands == ["ucinewgame"]


@needsEngine
def test_a_game_can_go_on_after_analysing_it(screen, engine):
    view = GameScreen(screen, Game("w", "depth 1"), engine, False)
    drag(view, "e2", "e4")
    waitForEngine(view, 2)
    pressButton(view, "Analyse")
    assert view.request == "analysis"
    board = AnalysisScreen(screen, Analysis(moves=view.game.uciMoves()), engine, False,
                           saved.Settings(analysis="depth", depth=3))
    finishAnalysis(board)
    engine.forget()
    drag(view, "a2", "a3")
    waitForEngine(view, 4)
    assert engine.options["MultiPV"] == 1 and engine.options["OwnBook"] == "true"


def test_reading_engine_messages():
    number, line = parseLine("info depth 12 multipv 2 score cp -31 nodes 4000 nps 2000000 time 2 pv e2e4 e7e5")
    assert number == 2 and (line.depth, line.cp, line.mate) == (12, -31, None) and line.pv == ["e2e4", "e7e5"]
    number, line = parseLine("info depth 3 score mate -2 nodes 40 nps 2000 time 20 pv e2e4")
    assert number == 1 and (line.cp, line.mate) == (None, -2)


# ---- Playing on from an analysed position ----

ENDGAME = "4k3/8/8/8/8/8/4P3/4K3 b - - 0 40"


def test_a_game_from_a_position_goes_back_only_that_far():
    game = Game("w", moves=SICILIAN)
    assert game.notation == ["e4", "c5", "Nf3", "d6"] and game.humanToMove()
    game.undo()
    assert game.uciMoves() == SICILIAN
    game.playUci("d2d4")
    game.playUci("c5d4")
    game.undo()
    assert game.uciMoves() == SICILIAN
    game.playUci("d2d4")
    game.restart()
    assert game.uciMoves() == SICILIAN and len(game.openings) == 4


@needsEngine
@pytest.mark.parametrize("answer,humans,flipped", [
    ("I play White", "w", False), ("I play Black", "b", True), ("Engine vs engine", "", False)])
def test_playing_from_an_analysed_position(screen, engine, monkeypatch, answer, humans, flipped):
    offered, played = [], []

    def answerDialog(dialog):
        offered.append((dialog.sides, dialog.side))
        dialog.draw()
        return "Casual", answer
    monkeypatch.setattr(gui, "runDialog", answerDialog)
    monkeypatch.setattr(gui, "playGame", lambda screen, *args: played.append(args))
    monkeypatch.setattr(gui, "runView", lambda view, onRequest: onRequest(view.request))
    monkeypatch.setattr(AnalysisScreen, "__init__", lambda self, *args, init=AnalysisScreen.__init__: (
        init(self, *args), pressButton(self, "Play from here"))[0])
    line = Analysis(ENDGAME, ["e8e7", "e2e4"])
    line.goTo(1)
    gui.analyse(screen, line, engine, False, saved.Settings(), "Menu")
    assert offered == [(["I play White", "I play Black", "Engine vs engine"], "I play White")]
    game, _, playedFlipped, _, leaveLabel = played[0]
    assert (game.humans, playedFlipped, leaveLabel) == (humans, flipped, "Back to analysis")
    assert game.startFen == ENDGAME and game.uciMoves() == ["e8e7"] and game.level == gui.LEVELS["Casual"][0]
    assert line.uciMoves() == ["e8e7"]  # the analysis is still where it was


@needsEngine
def test_engine_plays_itself_from_a_position_at_a_steady_pace(screen, engine, monkeypatch):
    monkeypatch.setattr(game_screen, "MIN_MOVE_SECONDS", 0.2)
    view = GameScreen(screen, Game("", "depth 1", startFen=ENDGAME, moves=["e8e7"]), engine, False)
    for played in range(2, 6):
        start = time.monotonic()
        waitForEngine(view, played)
        assert time.monotonic() - start >= 0.2
    assert view.game.uciMoves()[0] == "e8e7" and view.game.gs.fullmoveNumber == 43


@needsEngine
def test_a_finished_position_cannot_be_played(screen, engine):
    view = AnalysisScreen(screen, Analysis("8/8/4k3/8/8/4K3/8/8 w - - 0 1"), engine, False, saved.Settings())
    pressButton(view, "Play from here")
    assert view.request is None and "already over" in view.noticeText()


# ---- Positions and saved games ----

@needsEngine
def test_setting_up_a_position(screen, engine):
    dialog = PositionDialog(screen, engine, "old text")
    for text in "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1":
        dialog.handleEvent(p.event.Event(p.TEXTINPUT, text=text))  # the first letter replaces the old text
    dialog.draw()
    press(dialog, p.K_RETURN)
    assert dialog.closed and dialog.result == "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


@needsEngine
@pytest.mark.parametrize("fen", ["", "hello", "8/8/8/8/8/8/8/8 w - - 0 1", "4k3/8/8/8/8/8/4P3/4K3 x - - 0 1",
                                 "4k3/9/8/8/8/8/4P3/4K3 w - - 0 1", "4k3/4R3/8/8/8/8/8/4K3 w - - 0 1"])
def test_invalid_positions_are_explained(screen, engine, fen):
    dialog = PositionDialog(screen, engine, fen)
    dialog.load()
    dialog.draw()
    assert not dialog.closed and dialog.error.startswith("That isn't a valid position: ")


@needsEngine
def test_position_can_be_checked_during_a_search(engine):
    engine.setPosition("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", [])
    engine.startAnalysis("movetime 60000", 3)
    assert engine.checkFen(" 4k3/8/8/8/8/8/8/4KR2  b - - 0 1\n") == "4k3/8/8/8/8/8/8/4KR2 b - - 0 1"
    assert engine.cancelled == 0


def test_pasting(screen, monkeypatch):
    dialog = PositionDialog(screen, None, "")
    monkeypatch.setattr(clipboard, "paste", lambda: "  4k3/8/8/8/8/8/4P3/4K3 w\n- - 0 1 ")
    dialog.paste()
    assert dialog.text == "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
    monkeypatch.setattr(clipboard, "paste", lambda: "")
    dialog.paste()
    assert dialog.error and dialog.text


def test_saving_a_game(screen, folders):
    view = GameScreen(screen, Game("w", engineName="Engine (Casual)"), None, False)
    pressButton(view, "Save PGN")
    assert view.noticeText() == "There are no moves to save yet" and not list(folders.glob("*.pgn"))
    for uci in ["f2f3", "e7e5", "g2g4", "d8h4"]:
        view.game.playUci(uci)
    pressButton(view, "Save PGN")
    view.draw()
    text = next(folders.glob("*.pgn")).read_text(encoding="utf-8")
    assert '[White "Player"]' in text and '[Black "Engine (Casual)"]' in text and '[Result "0-1"]' in text
    assert text.endswith("\n1. f3 e5 2. g4 Qh4# 0-1\n") and "FEN" not in text


def test_cancelling_or_failing_to_save(screen, folders, monkeypatch):
    view = GameScreen(screen, Game("wb"), None, False)
    view.game.playUci("e2e4")
    monkeypatch.setattr(files, "askForFile", lambda saveAs: None)
    pressButton(view, "Save PGN")
    assert view.noticeText() == "" and not list(folders.glob("*.pgn"))
    monkeypatch.setattr(files, "askForFile", lambda saveAs: folders / "no such folder" / saveAs)
    pressButton(view, "Save PGN")
    assert view.noticeText().startswith("Could not save the game: ")


def test_saving_an_analysis_from_a_position(folders):
    line = Analysis("4k3/8/8/8/8/8/4P3/4K3 b - - 0 7", ["e8e7", "e2e4"])
    line.goTo(1)
    files.savePgn(line, line.tags)
    text = next(folders.glob("*.pgn")).read_text(encoding="utf-8")
    assert '[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 b - - 0 7"]' in text
    assert text.endswith("\n7... Ke7 8. e4 *\n")
    assert line.cursor == 1  # saving doesn't move the board


RESIGNED = """[Event "Club match"]
[Date "2020.05.01"]
[White "Anna"]
[Black "Ben"]
[Result "1-0"]

1. e4 e5 {hm} 2. Nf3 (2. f4) 2... f6 1-0
"""


def test_loading_a_game_and_saving_it_again(screen, folders, monkeypatch):
    monkeypatch.setattr(clipboard, "paste", lambda: RESIGNED)
    dialog = GameDialog(screen, None)
    dialog.draw()
    clickAt(dialog, place(dialog, "Paste"))
    game = dialog.result
    assert dialog.closed and game.notation == ["e4", "e5", "Nf3", "f6"] and game.cursor == 0
    files.savePgn(game, game.tags)
    text = next(folders.glob("*.pgn")).read_text(encoding="utf-8")
    for tag in RESIGNED.split("\n\n")[0].splitlines():
        assert tag in text  # also the date, and the result, which the moves alone don't show
    assert text.endswith("\n1. e4 e5 2. Nf3 f6 1-0\n")
    game.goTo(2)
    game.play(game.findMove("d2d4"))  # now it is another game, which nobody has won yet
    assert game.pgnResult() == "*" and game.tags["White"] == "Anna"


@needsEngine
def test_choosing_one_of_several_games(screen, engine, monkeypatch):
    fen = "4k3/8/8/8/8/8/4P3/4K3 w - -"  # without the move counters, as some programs write it
    games = [RESIGNED.replace("Anna", f"Player {i}") for i in range(1, 12)]
    games.append(f'[White "Last"]\n[FEN "{fen}"]\n\n1. e4 Kd7 *\n')
    monkeypatch.setattr(clipboard, "paste", lambda: "\n".join(games))
    dialog = GameDialog(screen, engine)
    dialog.handleEvent(p.event.Event(p.KEYDOWN, key=p.K_v, mod=p.KMOD_CTRL))
    dialog.draw()
    assert not dialog.closed and [label for label, *_ in dialog.buttons()][1:] == [*"123456789", "<", ">"]
    press(dialog, p.K_ESCAPE)  # back to the first question, without leaving
    assert not dialog.closed and place(dialog, "Paste")
    dialog.paste()
    clickAt(dialog, place(dialog, ">"))
    dialog.handleEvent(p.event.Event(p.MOUSEWHEEL, y=0))  # as touchpads send
    dialog.handleEvent(p.event.Event(p.MOUSEWHEEL, y=-1))  # there is no third page
    dialog.draw()
    assert [label for label, *_ in dialog.buttons()][1:] == ["10", "11", "12", "<", ">"]
    clickAt(dialog, place(dialog, "12"))
    assert dialog.result.startFen == fen + " 0 1" and dialog.result.notation == ["e4", "Kd7"]


@needsEngine
@pytest.mark.parametrize("text,problem", [
    ("", "There is no game in there"),
    ("hello", "This game can't be loaded: there are no moves in it"),
    ("1. e4 e5 2. Ke3", "This game can't be loaded: 2. Ke3 isn't a possible move"),
    ("1. e4 Nf3", "This game can't be loaded: 1... Nf3 isn't a possible move"),
    ('[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n\n1. e4', "This game can't be loaded: "),
])
def test_games_that_cannot_be_loaded(screen, engine, monkeypatch, text, problem):
    monkeypatch.setattr(clipboard, "paste", lambda: text)
    dialog = GameDialog(screen, engine)
    dialog.paste()
    dialog.draw()
    assert not dialog.closed and dialog.error.startswith(problem)


def test_opening_a_file(screen, folders, monkeypatch):
    path = folders / "game.pgn"
    monkeypatch.setattr(files, "askForFile", lambda: path)
    dialog = GameDialog(screen, None)
    clickAt(dialog, place(dialog, "Open a file"))
    assert dialog.error.startswith("Could not open the file: ")
    path.write_bytes(b"\0" * (files.MAX_SIZE + 1))
    dialog.openFile()
    assert dialog.error == "That file is too large"
    monkeypatch.setattr(files, "askForFile", lambda: None)
    dialog.openFile()  # cancelled
    assert not dialog.closed
    monkeypatch.setattr(files, "askForFile", lambda: path)
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        path.write_text(RESIGNED.replace("Anna", "Ren\u00e9e"), encoding=encoding)
        dialog.openFile()
        assert dialog.result.tags["White"] == "Ren\u00e9e"


def test_players_are_named_if_known():
    assert playersText({"White": "Anna", "Black": "Ben"}) == "Anna \u2013 Ben"
    assert playersText({"White": "Anna"}) == "Anna \u2013 ?"
    assert playersText({"White": "?", "Black": ""}) == playersText({}) == ""


@needsEngine
def test_loading_a_game_on_the_analysis_board(screen, engine, monkeypatch):
    monkeypatch.setattr(clipboard, "paste", lambda: RESIGNED)
    monkeypatch.setattr(gui, "runDialog", lambda dialog: (dialog.paste(), dialog.result)[1])
    monkeypatch.setattr(gui, "runView", lambda view, onRequest: views.append((view, onRequest)))
    views = []
    gui.analyse(screen, Analysis(), engine, False, saved.Settings(analysis="depth", depth=3), "Menu")
    (view, onRequest), = views
    pressButton(view, "Load PGN")
    onRequest(view.request)
    assert view.noticeText() == "Anna \u2013 Ben"
    press(view, p.K_RIGHT)
    finishAnalysis(view)
    assert view.game.uciMoves() == ["e2e4"] and view.shown[0][2].startswith("1... ")


# ---- Settings ----

@pytest.mark.parametrize("logical,balanced,performance", [(16, 4, 7), (8, 2, 3), (4, 1, 1), (1, 1, 1), (None, 1, 1)])
def test_presets_fit_the_computer(monkeypatch, logical, balanced, performance):
    monkeypatch.setattr(os, "cpu_count", lambda: logical)
    threads = {name: values["threads"] for name, values in saved.presets().items()}
    assert threads == {"Eco": 1, "Balanced": balanced, "Performance": performance}


def test_settings_are_remembered(screen):
    settings = saved.load()
    assert settings.preset() == "Balanced"
    dialog = SettingsDialog(screen, settings)

    def clickButton(label, which=0):
        clickAt(dialog, [rect.center for name, rect, _, _ in dialog.buttons() if name == label][which])

    clickButton("Eco")
    clickButton("Fixed depth")
    dialog.draw()
    clickButton("+", which=2)
    again = saved.load()
    assert again.preset() == "Eco" and again.analysisLimit() == "depth 21"
    clickButton("+", which=1)
    dialog.draw()
    assert saved.load().memory == 32 and saved.load().preset() == "Custom"
    for _ in range(10):
        clickButton("+", which=1)
        clickButton("-", which=0)
    assert (settings.memory, settings.threads) == (256, 1)  # stops at the ends
    clickButton("Back")
    assert dialog.closed


@pytest.mark.parametrize("text", ["", "not json", "[1, 2]", '{"threads": "many"}', '{"unknown": 1}',
                                  '{"threads": 100000, "memory": 9999999, "analysis": "forever", "depth": -3}'])
def test_damaged_settings_are_repaired(text):
    saved.settingsPath().parent.mkdir(parents=True)
    saved.settingsPath().write_text(text, encoding="utf-8")
    settings = saved.load()
    assert 1 <= settings.threads <= (os.cpu_count() or 1) and settings.memory in saved.MEMORY_SIZES
    assert settings.analysis in saved.LIMITS and settings.depth >= 5


@needsEngine
@pytest.mark.parametrize("name", list(gui.LEVELS))
def test_every_level_plays(screen, engine, name):
    view = GameScreen(screen, Game("w", "movetime 200", level=gui.LEVELS[name][0]), engine, False)
    drag(view, "a2", "a4")
    waitForEngine(view, 2)
