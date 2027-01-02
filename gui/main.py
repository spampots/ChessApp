"""
Chess: play a friend, play the engine, watch the engine play itself, or
analyse a position with it and play on from there.

    python -m gui.main

Click a piece and then a square, or drag it. Drag with the right mouse button to
draw an arrow. Keys: F flips the board. In a game, Left takes back a move and R
restarts. While analysing, Left, Right, Home and End go through the moves, and
Space stops the engine.
"""
import os
import sys

import pygame as p

from engine.board import STARTING_FEN
from gui import settings as saved
from gui import theme
from gui.analysis_screen import AnalysisScreen
from gui.canvas import PIECES, Canvas, pieceImage
from gui.dialogs import (GameDialog, MainMenu, MessageDialog, OpponentDialog, SettingsDialog, askForPosition,
                         runDialog)
from gui.game import Analysis, Game, playersText
from gui.game_screen import GameScreen
from gui.uci_engine import EngineError, UciEngine
from gui.window import MAX_FPS, events, openWindow

ENGINE_PATH = theme.resourcePath("cpp/build/chess-engine" + (".exe" if os.name == "nt" else ""))
REDRAW_MS = 100  # how often to draw when nothing is moving and nobody touches anything

# Name to the engine's level (see cpp/src/level.h; 0 is full strength) and its
# rating (see RESULTS.md).
LEVELS = {
    "Beginner": (1, "about 1000"),
    "Casual": (2, "about 1200"),
    "Intermediate": (3, "about 1500"),
    "Advanced": (4, "about 1800"),
    "Expert": (5, "about 2100"),
    "Maximum": (0, "2700 or more"),
}


def quitGame():
    p.quit()
    sys.exit(0)


def chooseGame(screen, settings):
    """
    Runs the menus. Returns (Game or Analysis, flipped), or None if there is
    nothing to start: the player went back or only changed the settings.
    """
    choice = runDialog(MainMenu(screen))
    if choice == "Settings":
        runDialog(SettingsDialog(screen, settings))
        return None
    if choice == "Analysis board":
        return Analysis(), False
    if choice == "Play a friend":
        return Game(humans="wb"), False
    if choice == "Engine vs engine":
        return Game(humans=""), False

    game = chooseOpponent(screen, {"White": "w", "Black": "b"}, "White")
    return game and (game, game.humans == "b")


def chooseOpponent(screen, sides, side, startFen=STARTING_FEN, moves=(), **texts):
    """
    Asks for a level and a side, and returns the Game, or None if the player went back.
    sides: each answer and the sides people play in it. side: the answer to start with.
    """
    ratings = {name: rating for name, (_, rating) in LEVELS.items()}
    answer = runDialog(OpponentDialog(screen, ratings, sides=list(sides), side=side, **texts))
    if answer is None:
        return None
    name, side = answer
    return Game(sides[side], "movetime 1000", f"Engine ({name})", LEVELS[name][0], startFen, moves)


def startEngine(settings):
    return UciEngine(ENGINE_PATH, settings.threads, settings.memory)


def runView(view, onRequest):
    """Runs a board screen until the player leaves it. onRequest opens the other screens it asks for."""
    clock, lastDrawn = p.time.Clock(), -REDRAW_MS
    while not view.finished:
        new = events()
        for e in new:
            if e.type == p.QUIT:
                quitGame()
            view.handleEvent(e)
        if view.request:
            request, view.request = view.request, None
            onRequest(request)
        view.update()
        if new or view.animating() or p.time.get_ticks() - lastDrawn >= REDRAW_MS:
            lastDrawn = p.time.get_ticks()
            view.draw()
            view.screen.show()
        clock.tick(MAX_FPS)


def playGame(screen, game, engine, flipped, settings, leaveLabel):
    view = GameScreen(screen, game, engine, flipped, leaveLabel)

    def onRequest(_):  # to analyse the game so far, and then carry on
        analysis = Analysis(game.startFen, game.uciMoves(), game.pgnTags())
        if engine:
            analyse(screen, analysis, engine, view.flipped, settings, "Back to game")
            engine.forget()
        else:
            play(screen, analysis, view.flipped, settings, "Back to game")

    runView(view, onRequest)


def analyse(screen, analysis, engine, flipped, settings, leaveLabel):
    view = AnalysisScreen(screen, analysis, engine, flipped, settings, leaveLabel)

    def onRequest(request):
        engine.cancel()
        if request == "settings":
            runDialog(SettingsDialog(screen, settings))
            engine.useResources(settings.threads, settings.memory)
        elif request == "play":
            playFromHere()
        elif request == "game":
            if loaded := runDialog(GameDialog(screen, engine)):
                view.setPosition(loaded)
                view.notify(playersText(loaded.tags) or "Game loaded")
        elif fen := askForPosition(screen, engine, view.game.gs.getFen()):
            view.setPosition(Analysis(fen))
        view.searchAgain()

    def playFromHere():
        board = view.game
        game = chooseOpponent(screen, {"I play White": "w", "I play Black": "b", "Engine vs engine": ""},
                              "I play White" if board.gs.whiteToMove else "I play Black",
                              board.startFen, board.uciMoves(), title="Play from this position", question="Who plays")
        if game:
            engine.forget()  # what it found while analysing would help the weak levels
            fromBlack = game.humans == "b" or (not game.humans and view.flipped)
            playGame(screen, game, engine, fromBlack, settings, "Back to analysis")

    runView(view, onRequest)


def play(screen, game, flipped, settings, leaveLabel="Menu"):
    """Runs a game or an analysis until the player goes back."""
    engine = None
    try:
        if isinstance(game, Analysis):
            engine = startEngine(settings)
            analyse(screen, game, engine, flipped, settings, leaveLabel)
        else:
            if game.humans != "wb":
                engine = startEngine(settings)
            playGame(screen, game, engine, flipped, settings, leaveLabel)
    except EngineError as error:
        title, lines = "The chess engine isn't working", [str(error)]
        if not os.path.exists(ENGINE_PATH):
            title = "The chess engine hasn't been built yet"
            lines = ["Run:", "cmake -S cpp -B cpp/build", "cmake --build cpp/build"]
        runDialog(MessageDialog(screen, title, lines))
    finally:
        if engine:
            engine.close()


def main():
    openWindow()
    screen = Canvas()
    for piece in PIECES:
        pieceImage(piece)  # loads it now, rather than when a game starts
    p.display.set_icon(p.transform.smoothscale(pieceImage("wN"), (64, 64)))
    settings = saved.load()
    while True:
        if choice := chooseGame(screen, settings):
            play(screen, *choice, settings)


if __name__ == "__main__":
    main()
