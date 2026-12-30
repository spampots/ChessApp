# Chess engine

A chess engine with a desktop game. A web version is planned. The engine exists
in two versions with the same evaluation:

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
  notation.py writes moves the usual way (Nf3, exd5, O-O)
  perft.py    perft node counter, used to verify move generation
  bench.py    fixed-depth search benchmark (python -m engine.bench --depth 4)
cpp/src/
  bitboard    attack tables and magic bitboards
  position    the board, FEN, make/undo and the running evaluation
  movegen     move generation and perft
  search      iterative deepening alpha-beta, and the ways it skips work
  transposition  the table of earlier search results
  book        plays and names known openings
  uci         the UCI program and the benchmark
cpp/openings.txt  the opening book
gui/
  main.py     starts the desktop game; menus and the main loop
  game_screen.py  the board, side panel, clicks and dragging
  game.py     one game: players, moves, undo and result
  uci_engine.py   runs the C++ engine in the background
  window.py, theme.py  scaling to the window, colors and images
tools/
  build_gui.py  packages the desktop game as one program
  match.py    plays two engines against each other and reports Elo
  rating.py   combines matches against rated opponents into one rating
tests/        perft, rules and search tests, and C++ against Python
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

Play a friend, play the engine (Easy, Medium or Hard, as either color), or watch
the engine play itself. Click a piece and then a square, or drag it.

| Key | Action |
|---|---|
| Left arrow | Take back a move |
| F | Flip the board |
| R | Restart |
| Esc | Back to the menu |

To package it as a single program that runs without Python:

```
pip install -e ".[package]"
python tools/build_gui.py
```

This creates `dist/Chess.exe` on Windows or `dist/Chess` elsewhere. It only runs
on the kind of system it was built on, and has only been tested on Windows.

## Engine

The C++ engine reads UCI commands on standard input:

```
$ cpp/build/chess-engine
position startpos moves e2e4 e7e5
go movetime 1000
```

It prints an `info` line with the depth, score and best line after each depth,
then `bestmove`. `go perft 5`, `fen` and `eval` are there for debugging, and
`chess-engine bench 6` measures speed. Any UCI chess program can run it too.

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

[RESULTS.md](RESULTS.md) has what these gained. UCI options: `Hash` (table size in
MB), `OwnBook`, and `Plain`, which turns off everything that can change a score so
the tests can compare it exactly with the Python engine.

### Opening book

The engine can play its first moves from `cpp/openings.txt`, choosing at random so
that games differ. The desktop game turns this on. Elsewhere it is off until you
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

Measured results are kept in [RESULTS.md](RESULTS.md).
