# Chess engine

A chess engine written in Python. It is being rebuilt as a library that a web
app will serve over an API. The old pygame desktop UI has been removed. It is
still in the git history at tag `v2.0` if you need it.

## Layout

```
engine/
  board.py    GameState (board, FEN, make/undo, legal move generation) and Move
  search.py   negamax with alpha-beta pruning and the evaluation function
  perft.py    perft node counter, used to verify move generation
  bench.py    fixed-depth search benchmark (python -m engine.bench --depth 4)
tests/        perft against published counts, FEN and rules tests
```

## Setup

```
pip install -e ".[dev]"
```

## Usage

```python
from engine import GameState
from engine import search

gs = GameState()                       # or GameState("<fen>")
moves = gs.getValidMoves()
best = search.findBestMove(gs, moves)
gs.makeMove(best)
print(best.uci(), gs.getFen())
```

## Testing

```
pytest                          # perft to depth 3 (a few seconds)
PERFT_MAX_DEPTH=4 pytest        # what CI runs (about 2 minutes)
python -m engine.perft --fen "<fen>" --depth 4 --divide
```

`--divide` prints the node count under each root move, which helps narrow
down a mismatch against another engine.

Measured results are kept in [RESULTS.md](RESULTS.md).
