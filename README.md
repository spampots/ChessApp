# Chess engine

A chess engine written from scratch, with a desktop game and a website that runs it in the visitor's
own browser. Both have an analysis board too. The engine exists in two versions with the same basic
evaluation:

- **C++ (`cpp/`)** is the one that plays. It uses bitboards and speaks UCI, the
  standard protocol for chess engines.
- **Python (`engine/`)** came first. It is now the reference the C++ engine is
  tested against, and the rules library for the game and the match tools.

## Layout

```
engine/
  board.py    GameState (board, FEN, make/undo, legal move generation) and Move
  search.py   iterative deepening, negamax with alpha-beta pruning, quiescence search
  evaluation.py  tapered PeSTO piece-square evaluation (centipawns)
  rules.py    checkmate, stalemate and the draw rules
  notation.py reads and writes moves the usual way (Nf3, exd5, O-O) and games as PGN
  perft.py    perft node counter, used to verify move generation
  bench.py    fixed-depth search benchmark (python -m engine.bench --depth 4)
cpp/src/
  bitboard    attack tables and magic bitboards
  position    the board, FEN, make/undo and the running evaluation
  movegen     move generation and perft
  search      iterative deepening alpha-beta, and the ways it skips work
  endgame     how to checkmate a bare king
  parallel_search  runs the search on several threads
  transposition  the table of earlier search results, shared by all threads
  level       the difficulty levels
  book        plays and names known openings
  uci         the UCI program and the benchmark
cpp/openings.txt  the opening book
cpp/web/      the engine and the rules for browsers, compiled to WebAssembly
gui/
  main.py     starts the desktop game; menus and the main loop
  board_view.py   the board: drawing, clicks, dragging and arrows
  game_screen.py, analysis_screen.py  the two screens built on it
  dialogs.py  the menus, the settings, and loading positions and games
  game.py     one game, or one line being analysed
  files.py    asks which file to open or save a game to
  uci_engine.py   runs the C++ engine in the background
  settings.py threads, memory and analysis limits, and the presets
  window.py, canvas.py, theme.py  the layout, sharp drawing at any size, colors and buttons
  images/     the pieces, as SVG
web/
  index.html, css/  the pages and how they look
  _headers    what the host has to send with every file
  js/
    site.js   puts the pages together
    play.js, analysis.js, lab.js  the three pages
    board.js, moves.js  the chessboard and the list of moves
    engine.js, engine-worker.js  run the C++ engine in the background
    game.js, rules.js, notation.js, format.js  games, the rules, and how moves and scores are written
    settings.js, load-dialog.js, files.js  the dialogs, and opening and saving games
    benchmark.js  what the engine lab measures
tools/
  build_gui.py  packages the desktop game as one program
  build_web.py  compiles the engine for browsers and completes web/
  serve_web.py  shows the website on this computer
  match.py    plays two engines against each other and reports Elo
  rating.py   combines matches against rated opponents into one rating
tests/        perft, rules and search tests, C++ against Python, and the website in a real browser
```

## Setup

```
pip install -e ".[dev]"
cmake -S cpp -B cpp/build
cmake --build cpp/build
```

The C++ engine needs CMake and a C++20 compiler such as GCC 11 or later.

## Desktop game

```
python -m gui.main
```

Play a friend, play the engine at one of six levels, watch the engine play itself,
or analyse. Click a piece and then a square, or drag it. Drag with the right mouse button
to draw an arrow, or right-click a square to circle it; a left click clears them. The engine
takes at least a second over each move, even when it knows its answer at once, so that games
keep a steady pace.

| Key | In a game | On the analysis board |
|---|---|---|
| Left arrow | Take back a move | Previous move |
| Right arrow, Home, End | | Next move, start, end |
| Space | | Start or stop the engine |
| R | Restart | |
| F | Flip the board | Flip the board |

Esc goes back in the menus. It never leaves a game or closes the program.

| Level | Rating | Positions per move | Plays worse moves on purpose |
|---|---|---|---|
| Beginner | about 1000 | 600 | often |
| Casual | about 1200 | 6,000 | sometimes |
| Intermediate | about 1500 | 15,000 | now and then |
| Advanced | about 1800 | 5,000 | no |
| Expert | about 2100 | 50,000 | no |
| Maximum | 2700 or more | all it can in a second | no |

All levels but Maximum play equally well on any computer. The ratings come from games against
Stockfish at set strengths. They are on the scale used for chess engines, not a human rating,
and may be off by about 100 ([details](RESULTS.md#difficulty-levels)).

**Analysis board.** Move the pieces freely while the engine shows its three best lines,
the evaluation from White's side, the depth, and how many positions it searches. A green
arrow shows its best move, and paler ones show other moves that are nearly as good. The
opening is named too, whatever order its moves were played in.

- **Start** from the current game, from any position in FEN, or with **Load PGN** from a PGN
  file or a game copied from a chess website. If there are several games, it asks which one.
  Comments and side lines are left out.
- **Play from here** turns the position into a game: you against any level, or a level against
  itself. The analysis is still there when you come back.
- **Save** the moves as a PGN file, which other chess programs can open, or copy the position
  as FEN. It asks where to save the file.

**Settings.** How much of the computer the engine may use:

| Preset | Threads | Memory | Continuous analysis pauses after |
|---|---|---|---|
| Eco | 1 | 16 MB | 1 minute |
| Balanced (default) | half the cores | 64 MB | 5 minutes |
| Performance | all cores but one | 64 MB | 30 minutes |

Each value can also be set by hand, and analysis can stop at a fixed depth or time
instead. It also pauses while the window is minimized.

To package it as a single program that runs without Python:

```
pip install -e ".[package]"
python tools/build_gui.py
```

This creates `dist/Chess.exe` on Windows or `dist/Chess` elsewhere. It only runs
on the kind of system it was built on, and has only been tested on Windows.

## Website

The same C++ engine, compiled to WebAssembly, runs in the visitor's own browser. To try it here:

```
python tools/build_web.py
python tools/serve_web.py
```

The first needs CMake and [Emscripten](https://emscripten.org/docs/getting_started/downloads.html)
(7.0.5 is the version used here). The second shows the site at http://localhost:8000.

- **Play** the engine at the same six levels as in the desktop game, or watch it play itself.
- **Analysis** works like the desktop game's analysis board.
- **Engine lab** explains what makes the engine fast and strong. It can also test the visitor's own
  device: how fast the engine is with more and more threads, whether the page stays responsive, and
  whether the engine searches exactly the same positions as the native one.

Games and settings are kept in the browser, so they are still there on the next visit.

**Hosting.** The site is only files, without a server program. Any host for static sites will do, and it gets
the folder `web/` after the first command above. So that the engine can use several threads, the host has to
send the headers in `web/_headers`. Cloudflare Pages and Netlify read that file by themselves. Without the
headers everything still works, but on one thread. `python tools/serve_web.py --no-threads` shows that.

**How it stays responsive.** The page never waits for the engine. It sends UCI commands to a background
worker, which passes on the engine's answers. The pieces on the board follow the rules of the C++ code as
well, so the site can't disagree with the engine about a legal move. While the tab is hidden, the engine stops.

**Presets.** The browser doesn't say how many cores a processor has, only how many threads it runs at once.
That is often two per core:

| Preset | Threads | Memory | Continuous analysis pauses after |
|---|---|---|---|
| Eco | 1 | 16 MB | 1 minute |
| Balanced (default) | a quarter of what the processor runs at once | 64 MB | 5 minutes |
| Performance | half of it | 64 MB | 30 minutes |

Every page has been tested in Chrome and Edge. Firefox and Safari should work too, because the site only uses
what they have supported since 2023, but it hasn't been tried in them.

## Engine

The C++ engine reads UCI commands on standard input:

```
$ cpp/build/chess-engine
position startpos moves e2e4 e7e5
go movetime 1000
```

It prints an `info` line with the depth, score and best line after each depth,
then `bestmove`. `opening` names the opening of the current game, `go perft 5`, `fen` and
`eval` are there for debugging, and
`chess-engine bench 6` measures speed (`bench 6 8` uses 8 threads; it is a command too). Any UCI chess
program can run it.

### How it searches

Iterative deepening over alpha-beta (principal variation search with aspiration
windows), then a quiescence search that plays out captures. To look deeper in the
same time it uses:

- a **transposition table**, so positions reached by different move orders are
  searched once
- **move ordering** by the table's move, captures, killer moves and history
- **late move reductions**: moves unlikely to matter get a shallower look first
- **null-move pruning**: if passing the turn is already good enough, stop there
- **futility and late move pruning**: near the end of the search, skip positions
  that are already decided and quiet moves that are unlikely to matter
- **check extensions**: look one move deeper when in check

It can also use **several threads**. They don't divide the moves between them,
because the search skips so much only by comparing each move with the best one so
far. Instead, all of them search the same position and share the transposition
table, so whatever one has worked out, the others can skip. The table has no locks:
each entry's key is stored mixed with its data, so an entry garbled by two threads
writing at once no longer matches and is ignored.

Once one side has only its king left, checkmate can be further away than the search
can see. The engine then follows a plan: drive that king to the edge of the board (to a
corner its bishop can attack, if it has bishop and knight) and bring its own king closer.

[RESULTS.md](RESULTS.md) has what these gained. UCI options: `Threads` (1 by default),
`Hash` (table size in MB, shared by all threads), `MultiPV` (how many of the best lines
to show), `Level` (1 to 5, or 0 for full strength), `OwnBook`, and `Plain`, which turns
off everything that can change a score so the tests can compare it exactly with the
Python engine.

### Opening book

The engine can play its first moves from `cpp/openings.txt`, choosing at random so
that games differ. The desktop game and the website turn this on. Elsewhere it is off until you
send `setoption name OwnBook value true`, so benchmarks and matches stay
repeatable. To add an opening, add a line to the file and rebuild the engine:

```
Sicilian Defense: Najdorf = e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6
```

A `?` after a move means the engine knows how to answer it but never plays it.

From Python:

```python
from engine import GameState
from engine import search

gs = GameState()                       # or GameState("<fen>")
moves = gs.getValidMoves()
best = search.findBestMove(gs, moves)                    # fixed depth (search.DEPTH)
best = search.findBestMove(gs, moves, timeLimit=1.0)     # think for up to 1 second
gs.makeMove(best)
print(best.uci(), gs.getFen())
```

## Testing

```
pytest                          # Python perft to depth 3, C++ to 20 million positions
PERFT_MAX_DEPTH=4 CPP_PERFT_MAX_NODES=200000000 pytest      # what CI runs
python -m engine.perft --fen "<fen>" --depth 4 --divide
```

`--divide` prints the node count under each root move, which helps narrow
down a mismatch against another engine.

The tests of the website run if it has been built and there is [Node](https://nodejs.org), and Chrome or
Edge. They compare its rules and notation with the Python version, and use every page in a browser without
a window, once with threads and once without.

Measured results are kept in [RESULTS.md](RESULTS.md).
