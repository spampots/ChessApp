# Results

Hardware for all numbers below: AMD Ryzen 7 6800HS, Windows 11, CPython 3.13.5.

## Move generation (perft)

Counts match the published values on all six standard positions from
[chessprogramming.org](https://www.chessprogramming.org/Perft_Results).
CI checks every position at depth 4.

| Position | Depth | Nodes | Matches | Time |
|---|---|---|---|---|
| Start | 4 | 197,281 | yes | 1.7 s |
| Kiwipete | 4 | 4,085,603 | yes | 35.5 s |
| Position 3 | 4 | 43,238 | yes | 0.6 s |
| Position 4 | 4 | 422,333 | yes | 3.9 s |
| Position 5 | 4 | 2,103,487 | yes | 19.1 s |
| Position 6 | 4 | 3,894,594 | yes | 30.9 s |
| Start | 5 | 4,865,609 | yes | 44 s |
| Position 3 | 5 | 674,624 | yes | 8 s |
| Position 4 | 5 | 15,833,292 | yes | 145 s |

### Bugs that perft found

1. **Promotions.** Only a queen promotion was generated, so under-promotion to a rook, bishop or knight
   was impossible. Positions 4 and 5 failed from depth 1 or 2.
2. **Pawn attacks on empty squares.** The engine detected attacks by generating the opponent's moves
   and looking for one that landed on the square. A pawn only "moves" diagonally onto an
   occupied square, so a pawn attacking an empty square was invisible. This allowed castling
   through a square attacked by a pawn (now covered by a test). It was replaced by a direct
   attack check that looks outward from the square, which also made move generation faster.

## Speed baseline

| Version | Perft, start position, depth 3 | Search, start position, depth 3 |
|---|---|---|
| Before (original code) | 17,800 nodes/s | 938 nodes/s |
| v1 (after fixes above) | 113,000 nodes/s | 3,900 nodes/s |

Perft counts the last ply with `len(moves)` instead of playing each move, so its
nodes per second are far higher than the search's.

The search is slow mainly because it generates the full legal move list at every node,
leaf nodes included. That is the target of the speed milestone.

## Speed changes

Measured with `python -m engine.bench`, which searches the six perft positions to a fixed depth.

### 1. No legal move list at leaf nodes

Leaf nodes only evaluate the board, but the search built their full legal move list
first, which meant playing and undoing every move to test for check. That was 2,341 of
the 2,475 move-list builds in a depth-3 Kiwipete search.

| Bench | Before | After | Speedup |
|---|---|---|---|
| Depth 3: total time | 2.99 s | 0.40 s | 7.5× |
| Depth 3: nodes | 9,326 | 9,326 | same tree |
| Depth 4: total time | 17.83 s | 4.41 s | 4.0× |
| Depth 4: nodes | 56,247 | 56,253 | +6 (position 3) |

Best moves are unchanged in all 12 searches. The 6 extra nodes come from two scoring
fixes made in the same change:

- **Stalemate counted as a win.** A node with no legal moves always returned a mate score,
  so the search treated stalemating the opponent as winning. It now returns 0 for
  stalemate and a mate score only when the side to move is in check.
- **Leaf nodes no longer read the checkmate and stalemate flags**, because those flags are
  only updated when a move list is built. Mates are now scored one level up, when a node
  has no legal moves. The cost is that a mate delivered by the very last move of the
  search is not recognized. Quiescence search will handle that later.

The speedup is smaller at depth 4 because more of the move-list builds happen at
interior nodes, which still check every move up front.

## Strength

v1 is the baseline that later versions play against. Elo results will go here.
