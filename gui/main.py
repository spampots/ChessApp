"""
Chess: play a friend, play the engine, or watch the engine play itself.

    python -m gui.main

Click a piece and then a square, or drag it. Keys: Left takes back a move,
F flips the board, R restarts, Esc returns to the menu.
"""
import os
import sys

import pygame as p

from gui import theme
from gui.game import Game
from gui.game_screen import GameScreen
from gui.theme import drawButton, drawText
from gui.uci_engine import EngineError, UciEngine
from gui.window import HEIGHT, MAX_FPS, WIDTH, events, openWindow, show

ENGINE_PATH = theme.resourcePath("cpp/build/chess-engine" + (".exe" if os.name == "nt" else ""))

LEVELS = {
    "Easy": "depth 1",
    "Medium": "depth 3",
    "Hard": "movetime 1000",
}


def quitGame():
    p.quit()
    sys.exit(0)


def showMenu(screen, title, choices, hint="Esc: back"):
    """Shows a title and a column of buttons. Returns the choice clicked, or None for Esc."""
    buttons = {choice: p.Rect(WIDTH // 2 - 190, 300 + i * 84, 380, 64) for i, choice in enumerate(choices)}
    clock = p.time.Clock()
    while True:
        for e in events():
            if e.type == p.QUIT:
                quitGame()
            elif e.type == p.KEYDOWN and e.key == p.K_ESCAPE:
                return None
            elif e.type == p.MOUSEBUTTONDOWN and e.button == 1:
                for choice, rect in buttons.items():
                    if rect.collidepoint(e.pos):
                        return choice

        screen.fill(theme.BACKGROUND)
        for i, piece in enumerate(("wK", "wQ", "wN")):
            image = theme.IMAGE[piece]
            screen.blit(image, image.get_rect(center=(WIDTH // 2 + (i - 1) * 90, 110)))
        drawText(screen, title, 54, theme.TEXT, bold=True, center=(WIDTH // 2, 215))
        for choice, rect in buttons.items():
            drawButton(screen, choice, rect, 26)
        drawText(screen, hint, 17, theme.MUTED_TEXT, center=(WIDTH // 2, HEIGHT - 40))
        show(screen)
        clock.tick(MAX_FPS)


def showMessage(screen, lines):
    """Shows a few lines of text until a key or click."""
    screen.fill(theme.BACKGROUND)
    for i, line in enumerate(lines + ["", "Press any key to go back to the menu."]):
        drawText(screen, line, 22, theme.TEXT, center=(WIDTH // 2, 280 + i * 36))
    show(screen)
    while True:
        e = p.event.wait()
        if e.type == p.QUIT:
            quitGame()
        if e.type in (p.KEYDOWN, p.MOUSEBUTTONDOWN):
            return


def chooseGame(screen):
    """Runs the menus. Returns (Game, flipped), or None if the player backed out."""
    mode = showMenu(screen, "Chess", ["Play a friend", "Play the engine", "Engine vs engine"], "Esc: quit")
    if mode is None:
        quitGame()
    if mode == "Play a friend":
        return Game(humans="wb"), False
    if mode == "Engine vs engine":
        return Game(humans=""), False

    level = showMenu(screen, "Difficulty", list(LEVELS))
    if level is None:
        return None
    color = showMenu(screen, "Your color", ["White", "Black"])
    if color is None:
        return None
    game = Game("b" if color == "Black" else "w", LEVELS[level], f"Engine ({level})")
    return game, color == "Black"


def playGame(screen, game, flipped):
    """Runs one game until the player goes back to the menu."""
    engine = None
    try:
        if game.humans != "wb":
            engine = UciEngine(ENGINE_PATH)
        view, clock = GameScreen(screen, game, engine, flipped), p.time.Clock()
        while not view.finished:
            for e in events():
                if e.type == p.QUIT:
                    quitGame()
                view.handleEvent(e)
            view.update()
            view.draw()
            show(screen)
            clock.tick(MAX_FPS)
    except EngineError as error:
        message = ["The chess engine isn't working.", str(error)]
        if not os.path.exists(ENGINE_PATH):
            message = ["The chess engine hasn't been built yet. Run:",
                       "cmake -S cpp -B cpp/build", "cmake --build cpp/build"]
        showMessage(screen, message)
    finally:
        if engine:
            engine.close()


def main():
    screen = openWindow()
    theme.load()
    p.display.set_icon(theme.IMAGE["wN"])
    while True:
        if choice := chooseGame(screen):
            playGame(screen, *choice)


if __name__ == "__main__":
    main()
