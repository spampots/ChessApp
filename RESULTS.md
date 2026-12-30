# Results

Hardware for all numbers below: AMD Ryzen 7 6800HS, Windows 11, CPython 3.13.5. The C++ engine was
built with GCC 15.1. Sections describe the Python engine unless they say otherwise.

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
leaf nodes included. The next section fixes that.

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

### PeSTO evaluation + mate distance vs previous version

**Changes**
- **New evaluation.** The old one added `0.01 × square bonus` to material, with bonuses of about
  ±5, so the best square for any piece was worth 0.05 pawns. In practice it played on material
  alone. It now uses the PeSTO tables in centipawns, with separate middlegame and endgame values
  blended by how much material is left.
- **Mates scored by distance** (`CHECKMATE - ply`), so a closer mate scores higher. At depth 4 the
  old version played Kf7 instead of mate in one, Qf8#, in `7k/8/6K1/8/8/8/8/5Q2 w`.
- **This also fixed a crash.** When every move lost to a forced mate, the old search scored
  all of them exactly -CHECKMATE and returned no move. The pygame UI hid this by playing a
  random move. It happened 10 times to the old version in the match below.

**Match** (a quick check, not the SPRT test planned for later)
- **Setup:** both versions searched to depth 3. There were 16 opening lines, each played with
  both colors, for 32 games. A game was drawn on threefold repetition, the 50-move rule, or after 300 plies.
- **Script:** a scratch script that played both versions in the same process.

| Result | Value |
|---|---|
| New version: wins / losses / draws | 10 / 2 / 20 |
| Score | 62.5% |
| Elo difference | about +89 (95% interval +20 to +166) |

All 20 draws were by repetition. Neither version avoids repeating positions, so the side that is
ahead often shuffles pieces until the game is drawn. Bench at depth 3 after the change:
9,725 nodes in 0.37 s, about the same speed as before.

### Quiescence search + iterative deepening vs the PeSTO version

**Changes**
- **Quiescence search.** At depth 0 the search keeps playing captures and queen promotions
  until the position is quiet, instead of trusting the evaluation in the middle of an exchange.
  The side to move may stand pat on its current score. If it is in check, it searches every legal
  reply instead, which also brings back mate detection at the leaves. At depth 1 the previous
  version played Qxe5+?? in `4k3/8/3p4/4p3/8/8/4Q3/4K3 w`, missing dxe5. The new one does not.
- **Iterative deepening with a time limit.** It searches depth 1, 2, 3… and searches the previous
  best move first each time. When the time runs out, the unfinished depth is dropped, the board
  is restored, and the deepest finished result is used. It does not start a new depth after half
  the time is gone, because that depth would not finish.

**Cost per depth.** Every leaf now resolves its captures, so a fixed depth takes longer:

| Bench | Before | After |
|---|---|---|
| Depth 3 | 9,725 nodes, 0.37 s | 56,300 nodes, 3.02 s |
| Depth 4 | 42,857 nodes, 3.92 s | 224,576 nodes, 15.36 s |

**Matches**
- **Setup:** the same 32 games as above (16 openings, both colors), with the previous
  version always searching to depth 3.

| New version settings | W / L / D | Score | Elo difference (95% interval) | Avg time per move, new vs old |
|---|---|---|---|---|
| Depth 3 (same depth) | 30 / 0 / 2 | 96.9% | about +597 (+441 and up) | 0.61 s vs 0.10 s |
| 0.1 s per move (equal time) | 24 / 1 / 7 | 85.9% | about +314 (+210 to +506) | 0.10 s vs 0.08 s |

The equal-time result is the fair one: even with the same thinking time, the new version is far stronger.

### Rating estimate against Stockfish

- **Opponent:** Stockfish 19 with `UCI_LimitStrength` on, at `UCI_Elo` 1320 (its lowest setting) and 1500, on 1 thread.
  Its Elo setting is calibrated at 60 s + 0.6 s against the CCRL 40/4 rating list, so it
  played on that clock. Our engine had 1 s per move.
- **Games:** 20 openings, each played with both colors. 40 games at 1320 and 80 at 1500.

| Stockfish level | Games | W / L / D | Score | Rating from this match alone |
|---|---|---|---|---|
| 1320 | 40 | 30 / 8 / 2 | 77.5% | 1535 (1428 to 1701) |
| 1500 | 80 | 37 / 35 / 8 | 51.2% | 1509 (1436 to 1582) |
| **Both combined** | **120** | | | **1516 ± 65 (1451 to 1581)** |

The 1500 match used the same 20 openings, each played twice with each color. Stockfish's
limited-strength mode chooses moves with some randomness, so the repeated openings played out
differently. The combined figure is the maximum-likelihood rating across all 120 games under
the standard Elo model. That model predicts 75.5% against 1320 and 52.2% against 1500, close to
the actual 77.5% and 51.2%.

This rating is on the CCRL computer-engine scale that Stockfish's setting is tied to, not a human
rating, and it applies at about 1 s per move.

## C++ port

The C++ engine uses bitboards. This first version kept the Python engine's search and evaluation, so the
port could be checked against it exactly.

**Move generation.** Perft matches the published counts on all six positions at every depth tried, about
1.45 billion positions at the deepest levels, at 17 to 26 million nodes/s:

| Position | Deepest level checked | Nodes |
|---|---|---|
| Start | 6 | 119,060,324 |
| Kiwipete | 5 | 193,690,690 |
| Position 3 | 7 | 178,633,661 |
| Position 4 | 6 | 706,045,033 |
| Position 5 | 5 | 89,941,194 |
| Position 6 | 5 | 164,075,551 |

**Same chess.** On 400 random positions searched to depth 3, all 1,165 scores matched the Python engine's.

**Speed.** Same six bench positions, both engines run in the same session:

| Bench | Python | C++ | Speedup |
|---|---|---|---|
| Depth 3 | 4.12 s | 0.011 s | 375× |
| Depth 4 | 23.81 s | 0.050 s | 476× |
| Depth 5 | not run | 0.317 s | |
| Depth 6 | not run | 1.250 s | |

Python was slower in this session than when the table above was measured (15.36 s at depth 4). Against
that earlier time, the depth-4 speedup is about 310×. Compare times rather than nodes per second, because
the Python engine counts each position where quiescence search starts twice.

**Strength.** At 0.1 s per move, C++ beat Python with 39 wins, 0 losses and 1 draw. That is too one-sided
to give an Elo difference, so it was rated against Stockfish with the same setup as above:

| Stockfish level | Games | W / L / D | Score | Rating |
|---|---|---|---|---|
| 2000 | 40 | 17 / 13 / 10 | 55.0% | **2035 ± 108 (1927 to 2143)** |

That is about 520 Elo above the Python engine at the same 1 s per move. Other work was running on the
machine during this match, which may have cost both engines some speed. This version could not see
repetitions, so some of the draws may be games it could have won.

## Search improvements in the C++ engine

Five changes, added one at a time. Each version played the one before it.

- **Settings:** 0.1 s per move, 262 openings from the opening book cut to 8 plies, each played with both
  colors, 7 games at a time.
- **Bench:** `chess-engine bench 9`, all six positions searched 9 plies deep.

| Version | W / L / D | Elo gain (95% interval) | Bench nodes | Bench time |
|---|---|---|---|---|
| C++ port | | | 1,010,632,077 | 189.1 s |
| + Transposition table, repetition detection | 106 / 21 / 73 | +158 (+120 to +199) | 177,009,943 | 31.0 s |
| + Killer moves and history | 170 / 79 / 151 | +80 (+54 to +108) | 94,357,294 | 16.4 s |
| + Principal variation search, late move reductions | 126 / 20 / 54 | +205 (+163 to +254) | 4,967,074 | 1.02 s |
| + Null-move pruning | 95 / 44 / 61 | +91 (+51 to +133) | 2,592,512 | 0.51 s |
| + Aspiration windows | 141 / 119 / 140 | +19 (-8 to +47) | 2,488,731 | 0.50 s |

The aspiration window result is not conclusive, since its interval includes zero.

Late move reductions and null-move pruning look at some moves less deeply, so the last three versions
see slightly less at the same depth. The matches are what show that the trade is worth it. After 1. e4,
the engine now reaches depth 14 in one second, where the port reached depth 6.

**Correctness.** With the `Plain` option on, everything that can change a score is off. In that mode the
engine gave exactly the port's scores on 400 random positions searched to depth 6 (2,358 scores, 13
positions with a mate). The test suite makes the same comparison with the Python engine.

**Rating.** Against Stockfish 19 as before, at 1 s per move, with openings from the same 262:

| Stockfish level | Games | W / L / D | Score | This rating predicts |
|---|---|---|---|---|
| 2400 | 40 | 26 / 11 / 3 | 68.8% | 76.2% |
| 2550 | 80 | 46 / 28 / 6 | 61.3% | 57.5% |
| **Both combined** | **120** | | | **2603 ± 66 (2537 to 2668)** |

That is about 570 above the port. As before, it is on the CCRL computer-engine scale that Stockfish's
setting is tied to, not a human rating.

## More pruning and better use of time

Five smaller changes, rated together against Stockfish. They were not played against each other, so what
each one gains is not known.

| Version | Bench 9 nodes | Bench 9 time |
|---|---|---|
| Before | 2,488,731 | 0.47 s |
| + Reverse futility pruning | 1,151,869 | 0.21 s |
| + Futility and late move pruning | 857,944 | 0.22 s |
| + Uses the whole move time, keeps the best move of an unfinished depth | 857,944 | 0.21 s |
| + Check extensions | 934,012 | 0.26 s |
| + Transposition table in quiescence search | 570,191 | 0.22 s |

The first change gives nearly all of the time saved. Using the table in quiescence search cuts nodes by
39%, but each node costs more.

**Rating.** Same setup as the 2603 rating above, at up to 1 s per move:

| Stockfish level | Games | W / L / D | Score | Rating |
|---|---|---|---|---|
| 2700 | 100 | 42 / 41 / 17 | 50.5% | **2703 ± 68 (2635 to 2772)** |

That is 100 above the previous version, with a margin of about ±95 on the difference. Part of the gain
comes from thinking longer: the engine now uses 0.90 s per move on average, where it used 0.64 s before.
