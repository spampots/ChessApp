"""Runs a UCI engine as a separate process without blocking the caller."""
import os
import queue
import subprocess
import threading


class EngineError(Exception):
    """The engine couldn't be started, or stopped working."""


class UciEngine:
    """
    startThinking() returns at once, and poll() returns the move when it is
    ready, so a window can keep drawing while the engine works.
    """

    def __init__(self, path):
        # Without this flag, Windows opens a console window for the engine.
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            self.process = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            text=True, bufsize=1, creationflags=flags)
        except OSError as error:
            raise EngineError(f"Could not start {path}: {error}") from error
        self.lines = queue.Queue()
        self.thinking = False
        self.cancelled = 0  # answers still to come from searches we gave up on
        self.opening = ""   # the opening's name, if the last answer came from the book
        threading.Thread(target=self._read, daemon=True).start()
        self._send("uci")
        self._send("setoption name OwnBook value true")

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)  # the engine exited

    def _send(self, command):
        try:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()
        except OSError as error:
            raise EngineError("The engine stopped working") from error

    def startThinking(self, moves, limit):
        """moves: the game so far in UCI notation. limit: e.g. "depth 3" or "movetime 1000"."""
        self.cancel()
        self._send("position startpos" + (" moves " + " ".join(moves) if moves else ""))
        self._send("go " + limit)
        self.thinking = True
        self.opening = ""

    def poll(self):
        """Returns the chosen move once it is ready, otherwise None."""
        while True:
            try:
                line = self.lines.get_nowait()
            except queue.Empty:
                return None
            if line is None:
                self.thinking = False
                raise EngineError("The engine stopped working")
            if line.startswith("info string opening ") and not self.cancelled:
                self.opening = line.removeprefix("info string opening ")
            if line.startswith("bestmove"):
                if self.cancelled:
                    self.cancelled -= 1
                    continue
                self.thinking = False
                return line.split()[1]

    def cancel(self):
        """Gives up on the current search. Its answer is thrown away when it arrives."""
        if self.thinking:
            self.thinking = False
            self.cancelled += 1
            self._send("stop")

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
