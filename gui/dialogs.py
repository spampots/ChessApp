"""The screens without a board: menus, settings, choosing an opponent, and loading positions and games."""
import os

import pygame as p

from engine.board import STARTING_FEN
from engine.notation import readPgn
from gui import clipboard, theme
from gui.files import openPgn
from gui.game import Analysis, playersText
from gui.settings import LIMITS, MAX_THREADS, MEMORY_SIZES, cores, presets, save
from gui.theme import CHOSEN_ONE, MAIN, PLAIN, drawButton
from gui.window import HEIGHT, MARGIN, MAX_FPS, WIDTH, events

COLUMN = p.Rect(WIDTH // 2 - 300, 0, 600, HEIGHT)  # where the settings and the like are shown
GAP = 12


def runDialog(dialog):
    """Shows a dialog until it is closed. Returns its result, or raises SystemExit if the window is closed."""
    clock = p.time.Clock()
    while not dialog.closed:
        for e in events():
            if e.type == p.QUIT:
                p.quit()
                raise SystemExit(0)
            dialog.handleEvent(e)
        dialog.draw()
        dialog.screen.show()
        clock.tick(MAX_FPS)
    return dialog.result


def across(actions, top, height=46):
    """Lays out buttons side by side in the column: (label, action, style) for each."""
    width = (COLUMN.width - GAP * (len(actions) - 1)) / len(actions)
    return [(label, p.Rect(round(COLUMN.x + i * (width + GAP)), top, round(width), height), action, style)
            for i, (label, action, style) in enumerate(actions)]


def choice(chosen):
    return CHOSEN_ONE if chosen else PLAIN


class Dialog:
    title = ""
    titleY = 88

    def __init__(self, screen):
        self.screen = screen
        self.closed = False
        self.result = None
        self.pressed = None  # the label of the button the mouse went down on

    def buttons(self):
        """(label, rect, action, style) for each button. Asked for again on every use, since they change."""
        return []

    def backButton(self):
        return "Back", p.Rect(MARGIN, MARGIN, 104, 38), self.close, PLAIN

    def close(self, result=None):
        self.closed, self.result = True, result

    def handleEvent(self, e):
        if e.type == p.KEYDOWN and e.key == p.K_ESCAPE:
            self.escape()
        elif e.type == p.MOUSEBUTTONDOWN and e.button == 1:
            self.pressed = self._buttonAt(e.pos)
        elif e.type == p.MOUSEBUTTONUP and e.button == 1:
            pressed, self.pressed = self.pressed, None
            if pressed and (button := self._buttonAt(e.pos)) and button[:2] == pressed[:2]:
                button[2]()

    def _buttonAt(self, pos):
        return next((button for button in self.buttons() if button[1].collidepoint(pos)), None)

    def escape(self):
        self.close()

    def heading(self, text, y):
        self.screen.text(text, 14, theme.MUTED_TEXT, midleft=(COLUMN.x, y))

    def draw(self):
        self.screen.clear()
        self.screen.text(self.title, 38, theme.TEXT, bold=True, center=(WIDTH // 2, self.titleY))
        for label, rect, _, style in self.buttons():
            self.drawButton(label, rect, style)

    def drawButton(self, label, rect, style):
        drawButton(self.screen, label, rect, 16, style)


class MainMenu(Dialog):
    """The result is the label of the button clicked."""
    title = "Chess"
    titleY = 262
    CHOICES = ["Play the engine", "Play a friend", "Engine vs engine", "Analysis board", "Settings"]

    def buttons(self):
        return [(name, p.Rect(WIDTH // 2 - 160, 338 + i * 60, 320, 48), lambda name=name: self.close(name),
                 MAIN if i == 0 else PLAIN)
                for i, name in enumerate(self.CHOICES)]

    def escape(self):
        pass  # closing the whole game with Esc would be a surprise

    def draw(self):
        super().draw()
        for i, piece in enumerate(("wK", "bQ", "wN")):
            square = p.Rect(WIDTH // 2 - 144 + i * 96, 118, 96, 96)
            self.screen.rect(theme.DARK_SQUARE if i % 2 == 0 else theme.LIGHT_SQUARE, square)
            self.screen.piece(piece, square.center, 92)


class OpponentDialog(Dialog):
    """Asks for a level and who plays which side. The result is (level name, side), or None."""

    def __init__(self, screen, levels, title="Play the engine", question="Your color", sides=("White", "Black"),
                 side="White"):
        """levels: name to a description, weakest first. sides: the answers to the question. side: the first choice."""
        super().__init__(screen)
        self.levels = levels
        self.level = list(levels)[1]
        self.title = title
        self.question = question
        self.sides = sides
        self.side = side

    def buttons(self):
        found = [self.backButton()]
        width = (COLUMN.width - 2 * GAP) // 3
        for i, name in enumerate(self.levels):
            rect = p.Rect(COLUMN.x + i % 3 * (width + GAP), 200 + i // 3 * (84 + GAP), width, 84)
            found.append((name, rect, lambda name=name: setattr(self, "level", name), choice(name == self.level)))
        found += across([(side, lambda side=side: setattr(self, "side", side), choice(side == self.side))
                         for side in self.sides], 446)
        found.append(("Start game", p.Rect(WIDTH // 2 - 130, 556, 260, 52),
                      lambda: self.close((self.level, self.side)), MAIN))
        return found

    def draw(self):
        super().draw()
        self.heading("Level", 178)
        self.heading(self.question, 424)

    def drawButton(self, label, rect, style):
        if label not in self.levels:
            super().drawButton(label, rect, style)
            return
        drawButton(self.screen, "", rect, style=style)
        self.screen.text(label, 17, style[2], bold=True, center=(rect.centerx, rect.centery - 11))
        self.screen.text(self.levels[label], 13, theme.MUTED_TEXT, center=(rect.centerx, rect.centery + 14))


class SettingsDialog(Dialog):
    title = "Settings"

    def __init__(self, screen, settings):
        super().__init__(screen)
        self.settings = settings

    def buttons(self):
        s = self.settings
        found = [self.backButton()]
        found += across([(name, lambda name=name: self.usePreset(name), choice(s.preset() == name))
                         for name in presets()], 190)
        found += self._stepper(306, lambda step: self.change("threads", s.threads + step, range(1, self.maxThreads() + 1)))
        found += self._stepper(362, lambda step: self.change("memory", self._nextMemory(step), MEMORY_SIZES))
        names = {"continuous": "Continuous", "depth": "Fixed depth", "time": "Fixed time"}
        found += across([(label, lambda key=key: self.change("analysis", key, names), choice(s.analysis == key))
                         for key, label in names.items()], 480)
        attribute, step = {"continuous": ("pauseMinutes", 1), "depth": ("depth", 1), "time": ("seconds", 5)}[s.analysis]
        found += self._stepper(552, lambda sign: self.change(
            attribute, self._nextLimit(getattr(s, attribute), sign * step), LIMITS[s.analysis]))
        return found

    def _stepper(self, y, action):
        return [("-", p.Rect(COLUMN.right - 184, y, 40, 40), lambda: action(-1), PLAIN),
                ("+", p.Rect(COLUMN.right - 40, y, 40, 40), lambda: action(1), PLAIN)]

    def maxThreads(self):
        return min(os.cpu_count() or 1, MAX_THREADS)

    def _nextMemory(self, step):
        i = MEMORY_SIZES.index(self.settings.memory) + step
        return MEMORY_SIZES[max(0, min(i, len(MEMORY_SIZES) - 1))]

    def _nextLimit(self, value, step):
        # 1, 5, 10, 15... rather than 1, 6, 11
        return value // step * step + step if abs(step) > 1 and value % step else value + step

    def usePreset(self, name):
        self.settings.usePreset(name)
        save(self.settings)

    def change(self, attribute, value, allowed):
        if attribute in ("seconds", "pauseMinutes", "depth"):
            value = max(allowed[0], min(value, allowed[-1]))
        if value in allowed:
            setattr(self.settings, attribute, value)
            save(self.settings)

    def draw(self):
        super().draw()
        s = self.settings
        self.heading("How much of the computer the engine may use", 168)
        about = {"Eco": "Quiet, and easy on the battery", "Balanced": "Strong, and leaves room for other programs",
                 "Performance": "The strongest: all processor cores but one"}.get(s.preset(), "Your own combination")
        self.screen.text(about, 15, theme.TEXT, center=(WIDTH // 2, 262))
        self._row(306, "Threads", f"of {cores()} cores" if s.threads <= cores() else "more than there are cores",
                  str(s.threads))
        self._row(362, "Memory", "for positions already searched", f"{s.memory} MB")
        self.heading("How long the analysis board thinks", 458)
        label, about, value = {
            "continuous": ("Pause after", "so that it doesn't run forever", f"{s.pauseMinutes} min"),
            "depth": ("Depth", "moves ahead, counting both sides", str(s.depth)),
            "time": ("Time", "for each position", f"{s.seconds} s")}[s.analysis]
        self._row(552, label, about, value)
        self.screen.text("Changes are saved right away.", 13, theme.MUTED_TEXT, center=(WIDTH // 2, 660))

    def _row(self, y, label, about, value):
        self.screen.text(label, 17, theme.TEXT, bold=True, midleft=(COLUMN.x, y + 20))
        self.screen.text(about, 14, theme.MUTED_TEXT, midleft=(COLUMN.x + 116, y + 21))
        self.screen.text(value, 17, theme.TEXT, bold=True, center=(COLUMN.right - 92, y + 20))


class PositionDialog(Dialog):
    """Asks for a FEN. The result is the checked FEN, or None."""
    title = "Set position"
    BOX = p.Rect(WIDTH // 2 - 400, 230, 800, 54)

    def __init__(self, screen, engine, fen):
        super().__init__(screen)
        self.engine = engine
        self.text = fen
        self.untouched = True  # typing replaces the text that was there
        self.error = ""

    def buttons(self):
        return [self.backButton()] + across(
            [("Paste", self.paste, PLAIN), ("Clear", lambda: self.edit(""), PLAIN),
             ("Starting position", self.useStart, PLAIN), ("Load", self.load, MAIN)], 350)

    def edit(self, text):
        self.text, self.error, self.untouched = text, "", False

    def paste(self):
        if text := " ".join(clipboard.paste().split()):
            self.edit(text[:200])
        else:
            self.error = "There is no text to paste"

    def useStart(self):
        self.edit(STARTING_FEN)

    def load(self):
        try:
            self.close(self.engine.checkFen(self.text))
        except ValueError as error:
            self.error = f"That isn't a valid position: {error}"

    def handleEvent(self, e):
        if e.type == p.KEYDOWN and e.key in (p.K_RETURN, p.K_KP_ENTER):
            self.load()
        elif e.type == p.KEYDOWN and e.key == p.K_v and e.mod & (p.KMOD_CTRL | p.KMOD_META):
            self.paste()
        elif e.type == p.KEYDOWN and e.key == p.K_BACKSPACE:
            self.edit("" if self.untouched else self.text[:-1])
        elif e.type == p.TEXTINPUT:
            self.edit((("" if self.untouched else self.text) + e.text)[:200])
        else:
            super().handleEvent(e)

    def draw(self):
        super().draw()
        self.screen.text("Paste or type a position in FEN, the notation chess programs share.", 16,
                         theme.MUTED_TEXT, center=(WIDTH // 2, 180))
        self.screen.rect(theme.SURFACE, self.BOX, radius=10)
        self.screen.rect(theme.ACCENT, self.BOX, radius=10, border=2)
        inside = self.BOX.inflate(-32, 0)
        width = self.screen.textWidth(self.text, 17)
        with self.screen.clip(inside):
            if self.untouched and self.text:
                self.screen.rect(theme.BUTTON_HOVER, (inside.x - 3, inside.y + 13, min(width, inside.width) + 6, 28), radius=4)
            place = {"midright": inside.midright} if width > inside.width else {"midleft": inside.midleft}
            self.screen.text(self.text, 17, theme.TEXT, **place)
        self.screen.text(self.error, 15, theme.ERROR, center=(WIDTH // 2, 316))


class GameDialog(Dialog):
    """Loads a game from a PGN file or the clipboard. The result is an Analysis, or None."""
    PER_PAGE = 9

    def __init__(self, screen, engine):
        super().__init__(screen)
        self.engine = engine
        self.games = []  # to choose from, if there are several: (tags, moves) from readPgn()
        self.page = 0
        self.error = ""

    @property
    def title(self):
        return "Choose a game" if self.games else "Load a game"

    def buttons(self):
        if not self.games:
            return [self.backButton()] + across([("Open a file", self.openFile, MAIN), ("Paste", self.paste, MAIN)], 270, 54)
        found = [self.backButton()]
        first = self.page * self.PER_PAGE
        for i, (tags, moves) in enumerate(self.games[first:first + self.PER_PAGE]):
            rect = p.Rect(COLUMN.x, 142 + i * 58, COLUMN.width, 50)
            found.append((f"{first + i + 1}", rect, lambda tags=tags, moves=moves: self.load(tags, moves), PLAIN))
        if self.pages() > 1:
            found += [("<", p.Rect(COLUMN.x, 712, 60, 40), lambda: self.turn(-1), PLAIN),
                      (">", p.Rect(COLUMN.right - 60, 712, 60, 40), lambda: self.turn(1), PLAIN)]
        return found

    def pages(self):
        return -(-len(self.games) // self.PER_PAGE)

    def turn(self, step):
        self.page = max(0, min(self.page + step, self.pages() - 1))

    def openFile(self):
        try:
            text = openPgn()
        except ValueError as error:
            self.error = str(error)
        else:
            if text is not None:
                self.read(text)

    def paste(self):
        self.read(clipboard.paste())

    def read(self, text):
        """Loads the only game in a PGN file, or offers a choice if it has several."""
        games = readPgn(text)
        self.error = "" if games else "There is no game in there"
        if len(games) == 1:
            self.load(*games[0])
        else:
            self.games, self.page = games, 0

    def load(self, tags, moves):
        try:
            startFen = self.engine.checkFen(tags["FEN"]) if "FEN" in tags else STARTING_FEN
            self.close(Analysis.fromPgn(tags, moves, startFen))
        except ValueError as error:
            self.error = f"This game can't be loaded: {error}"

    def escape(self):
        if self.games:  # back to where they came from
            self.games, self.error = [], ""
        else:
            super().escape()

    def backButton(self):
        label, rect, _, style = super().backButton()
        return label, rect, self.escape, style

    def handleEvent(self, e):
        if e.type == p.KEYDOWN and e.key == p.K_v and e.mod & (p.KMOD_CTRL | p.KMOD_META):
            self.paste()
        elif e.type == p.MOUSEWHEEL and self.games:
            self.turn((e.y < 0) - (e.y > 0))
        else:
            super().handleEvent(e)

    def draw(self):
        super().draw()
        if self.games:
            self.screen.text(self.error or f"Page {self.page + 1} of {self.pages()}", 15,
                             theme.ERROR if self.error else theme.MUTED_TEXT, center=(WIDTH // 2, 732))
        else:
            self.screen.text("Open a PGN file, or paste a game that you have copied from a chess website.", 16,
                             theme.MUTED_TEXT, center=(WIDTH // 2, 180))
            self.screen.text(self.error, 15, theme.ERROR, center=(WIDTH // 2, 370))

    def drawButton(self, label, rect, style):
        if not label.isdigit():
            super().drawButton(label, rect, style)
            return
        drawButton(self.screen, "", rect, style=style)
        tags, _ = self.games[int(label) - 1]
        self.screen.text(tags.get("Result", ""), 16, theme.TEXT, bold=True, midright=(rect.right - 16, rect.centery))
        width = rect.width - 110  # what the result leaves
        players = playersText({side: self.screen.shorten(tags.get(side, "?"), 16, width // 2 - 10)
                               for side in ("White", "Black")}) or "Unknown players"
        about = "  \u00b7  ".join(value for name in ("Event", "Date") if (value := tags.get(name, "").strip("?.")))
        self.screen.text(players, 16, theme.TEXT, midleft=(rect.x + 16, rect.centery - 11))
        self.screen.text(self.screen.shorten(about, 13, width), 13, theme.MUTED_TEXT,
                         midleft=(rect.x + 16, rect.centery + 11))


class MessageDialog(Dialog):
    titleY = 260

    def __init__(self, screen, title, lines):
        super().__init__(screen)
        self.title = title
        self.lines = lines

    def buttons(self):
        return [("OK", p.Rect(WIDTH // 2 - 80, 320 + 32 * len(self.lines) + 24, 160, 48), self.close, MAIN)]

    def draw(self):
        super().draw()
        for i, line in enumerate(self.lines):
            self.screen.text(line, 17, theme.MUTED_TEXT, center=(WIDTH // 2, 330 + 32 * i))


def askForPosition(screen, engine, fen):
    p.key.start_text_input()
    p.key.set_repeat(400, 30)  # so that Backspace can be held down
    try:
        return runDialog(PositionDialog(screen, engine, fen))
    finally:
        p.key.set_repeat()
        p.key.stop_text_input()
