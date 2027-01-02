"""Runs a UCI engine as a separate process without blocking the caller."""
import dataclasses
import os
import queue
import subprocess
import threading
import time


class EngineError(Exception):
    """The engine couldn't be started, or stopped working."""


@dataclasses.dataclass
class Line:
    """One of the best moves the engine has found, with what it expects to follow."""
    depth: int
    cp: int      # the score in centipawns for the side to move, or None if it is mate
    mate: int    # moves until mate, negative if the side to move is being mated, or None
    nodes: int   # positions searched so far, for all lines together
    nps: int     # and per second
    ms: int
    pv: list     # moves in UCI notation


def parseLine(text):
    """Reads an "info depth ..." message. Returns (line number, Line)."""
    words = text.split()
    after = lambda word: words[words.index(word) + 1]  # noqa: E731
    kind, value = words[words.index("score") + 1:words.index("score") + 3]
    number = int(after("multipv")) if "multipv" in words else 1
    return number, Line(int(after("depth")), int(value) if kind == "cp" else None,
                        int(value) if kind == "mate" else None, int(after("nodes")), int(after("nps")),
                        int(after("time")), words[words.index("pv") + 1:])


class UciEngine:
    """
    startThinking() and startAnalysis() return at once. After that, poll() reads
    what the engine has said so far, so a window can keep drawing while it works.
    """

    def __init__(self, path, threads=1, memory=64):
        # Without this flag, Windows opens a console window for the engine.
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            self.process = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            text=True, bufsize=1, creationflags=flags)
        except OSError as error:
            raise EngineError(f"Could not start {path}: {error}") from error
        self.messages = queue.Queue()
        self.thinking = False
        self.cancelled = 0  # answers still to come from searches we gave up on
        self.opening = ""   # the opening's name, "" if there is none, or None if the answer is still to come
        self.lines = {}     # line number to Line, from the current or last search
        self.options = {}   # what has been set so far
        threading.Thread(target=self._read, daemon=True).start()
        self._send("uci")
        self.useResources(threads, memory)

    def _read(self):
        for line in self.process.stdout:
            self.messages.put(line.strip())
        self.messages.put(None)  # the engine exited

    def _send(self, command):
        try:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()
        except OSError as error:
            raise EngineError("The engine stopped working") from error

    def _setOptions(self, **options):
        for name, value in options.items():
            if self.options.get(name) != value:
                self._send(f"setoption name {name} value {value}")
                self.options[name] = value

    def useResources(self, threads, memory):
        """memory: in MB, for the engine's transposition table."""
        self.cancel()
        self._setOptions(Threads=threads, Hash=memory)

    def forget(self):
        """
        Clears what earlier searches found. Without this, a weak level would
        play better after the same engine has analysed the game.
        """
        self.cancel()
        self._send("ucinewgame")

    def _sendPosition(self, startFen, moves):
        self.cancel()
        self._send(f"position fen {startFen}" + (" moves " + " ".join(moves) if moves else ""))
        self._send("opening")
        self.opening = None
        self.lines = {}

    def _go(self, limit):
        self._send("go " + limit)
        self.thinking = True

    def startThinking(self, startFen, moves, limit, level=0):
        """
        Looks for a move to play. moves: the game so far in UCI notation.
        limit: e.g. "depth 3" or "movetime 1000". level: 0 for full strength.
        """
        self._sendPosition(startFen, moves)
        self._setOptions(OwnBook="true", MultiPV=1, Level=level)
        self._go(limit)

    def setPosition(self, startFen, moves):
        """Sets up a position to analyse. Its opening's name appears in self.opening."""
        self._sendPosition(startFen, moves)

    def startAnalysis(self, limit, lineCount):
        """
        Looks for the best few moves in the position from setPosition(). They
        appear in self.lines, and improve until the limit.
        """
        self.cancel()
        self._setOptions(OwnBook="false", MultiPV=lineCount, Level=0)
        self._go(limit)

    def poll(self):
        """Returns the chosen move once it is ready, otherwise None."""
        while True:
            try:
                message = self.messages.get_nowait()
            except queue.Empty:
                return None
            if move := self._handle(message):
                return move

    def _handle(self, message):
        if message is None:
            self.thinking = False
            raise EngineError("The engine stopped working")
        if message.startswith("bestmove"):
            if self.cancelled:
                self.cancelled -= 1
                return None
            self.thinking = False
            return message.split()[1]
        if not self.cancelled and message.startswith("info string opening"):
            self.opening = message.removeprefix("info string opening").strip()
        elif not self.cancelled and message.startswith("info depth "):
            number, line = parseLine(message)
            self.lines[number] = line
        return None

    def cancel(self):
        """Gives up on the current search. Its answer is thrown away when it arrives."""
        if self.thinking:
            self.thinking = False
            self.cancelled += 1
            self._send("stop")

    def _waitFor(self, ending):
        """Reads messages until one that is exactly `ending`, and returns those before it."""
        messages, deadline = [], time.monotonic() + 5
        while True:
            try:
                message = self.messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise EngineError("The engine isn't answering") from None
            if message == ending:
                return messages
            self._handle(message)
            messages.append(message)

    def checkFen(self, text):
        """Returns the FEN in its normal form. Raises ValueError saying what is wrong with it."""
        self.cancel()
        self._send("isready")
        self._waitFor("readyok")
        self._send("position fen " + " ".join(text.split()))
        self._send("fen")
        self._send("isready")
        answers = self._waitFor("readyok")
        for answer in answers:
            if answer.startswith("info string invalid fen: "):
                raise ValueError(answer.removeprefix("info string invalid fen: "))
        return answers[-1]

    def close(self):
        try:
            self._send("quit")
            self.process.wait(timeout=2)
        except (EngineError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait()
        try:
            self.process.stdin.close()
        except OSError:
            pass  # a crashed engine leaves unsent text behind
