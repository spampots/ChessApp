"""How much of the computer the engine may use, and how long it analyses for."""
import dataclasses
import json
import os
import pathlib

MEMORY_SIZES = [16, 32, 64, 128, 256]  # MB; larger tables gave no clear gain (see RESULTS.md)
MAX_THREADS = 64
LIMITS = {"continuous": range(1, 61), "depth": range(5, 41), "time": range(1, 121)}


def cores():
    # Most processors run two threads per core, and the engine gains little from the second.
    return max(1, (os.cpu_count() or 1) // 2)


def presets():
    return {
        "Eco": {"threads": 1, "memory": 16, "pauseMinutes": 1},
        "Balanced": {"threads": max(1, cores() // 2), "memory": 64, "pauseMinutes": 5},
        # One core stays free for the window and the rest of the system.
        "Performance": {"threads": max(1, cores() - 1), "memory": 64, "pauseMinutes": 30},
    }


@dataclasses.dataclass
class Settings:
    threads: int = 1
    memory: int = 64            # MB, for the engine's transposition table
    analysis: str = "continuous"  # or "depth" or "time"
    depth: int = 20
    seconds: int = 10
    pauseMinutes: int = 5       # when continuous analysis stops by itself

    def usePreset(self, name):
        for key, value in presets()[name].items():
            setattr(self, key, value)

    def preset(self):
        """The preset these settings match, or "Custom"."""
        return next((name for name, values in presets().items()
                     if all(getattr(self, key) == value for key, value in values.items())), "Custom")

    def analysisLimit(self):
        """The limit as a UCI "go" argument."""
        if self.analysis == "depth":
            return f"depth {self.depth}"
        seconds = self.seconds if self.analysis == "time" else self.pauseMinutes * 60
        return f"movetime {seconds * 1000}"

    def makeValid(self):
        """Replaces values that make no sense, for example from a file edited by hand."""
        default = Settings()
        for field in dataclasses.fields(self):
            if type(getattr(self, field.name)) is not type(getattr(default, field.name)):
                setattr(self, field.name, getattr(default, field.name))
        self.threads = min(max(1, self.threads), os.cpu_count() or 1, MAX_THREADS)
        self.memory = min(MEMORY_SIZES, key=lambda size: abs(size - self.memory))
        if self.analysis not in LIMITS:
            self.analysis = default.analysis
        for name, key in (("continuous", "pauseMinutes"), ("depth", "depth"), ("time", "seconds")):
            allowed = LIMITS[name]
            setattr(self, key, min(max(allowed[0], getattr(self, key)), allowed[-1]))


def settingsPath():
    if os.name == "nt" and "APPDATA" in os.environ:
        folder = pathlib.Path(os.environ["APPDATA"])
    else:
        folder = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
    return folder / "ChessApp" / "settings.json"


def load():
    """The saved settings, or the Balanced preset if there are none."""
    settings = Settings()
    settings.usePreset("Balanced")
    try:
        saved = json.loads(settingsPath().read_text(encoding="utf-8"))
        names = {field.name for field in dataclasses.fields(Settings)}
        settings = dataclasses.replace(settings, **{key: value for key, value in saved.items() if key in names})
    except (OSError, ValueError, AttributeError):
        pass
    settings.makeValid()
    return settings


def save(settings):
    try:
        settingsPath().parent.mkdir(parents=True, exist_ok=True)
        settingsPath().write_text(json.dumps(dataclasses.asdict(settings), indent=2), encoding="utf-8")
    except OSError:
        pass  # the settings still apply until the game is closed
