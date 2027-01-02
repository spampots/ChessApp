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

## Several threads and a larger table

Every thread searches the same position, and all of them share one transposition table without locks
("lazy SMP"). With one thread the engine searches exactly the same positions as before.

These numbers come from a test version made to decide whether this was worth building in. The engine's own
version is as fast; what differs is under "In the engine" below.

**Setup.** Ryzen 7 6800HS (8 cores, 16 threads, 16 MB L3 cache), plugged in and otherwise idle.

**Threads.** The six bench positions, 1 s each, 64 MB table, median of 3 runs:

| Threads | Positions/s | Compared with 1 thread | Average depth |
|---|---|---|---|
| 1 | 2.84 million | 1.00× | 15.5 |
| 2 | 5.64 million | 1.98× | 16.3 |
| 4 | 11.37 million | 4.00× | 16.9 |
| 6 | 17.35 million | 6.10× | 17.3 |
| 7 | 20.05 million | 7.05× | 17.4 |
| **8** | **22.63 million** | **7.96×** | **17.6** |
| 12 | 28.15 million | 9.90× | 17.2 |
| 16 | 32.95 million | 11.59× | 17.2 |

Speed grows almost perfectly up to 8 threads, one per core. Beyond that, threads share cores: more
positions are searched, but the search gets no deeper.

**Table size, during a game.** 30 moves of one game, 1 s each, keeping the table between moves. One run:

| Table | 1 thread: positions/move | Depth | 8 threads: positions/move | Depth |
|---|---|---|---|---|
| 16 MB | 3.18 million | 15.3 | 20.8 million | 17.0 |
| **64 MB (default)** | 2.84 million | 15.1 | 22.2 million | 17.6 |
| 128 MB | 2.74 million | 15.3 | 21.8 million | 17.5 |
| 256 MB | 2.70 million | 15.4 | 21.5 million | 17.6 |
| 512 MB | 2.57 million | 15.4 | 20.9 million | 17.9 |
| 1024 MB | 2.50 million | 15.2 | 20.3 million | 17.9 |

**Table size, time to reach depth 17.** The six bench positions, starting from an empty table. Mean of 2
runs with 1 thread and of 4 runs with 8 threads (range in brackets):

| Table | 1 thread | 8 threads |
|---|---|---|
| 16 MB | 18.7 s | 6.7 s (6.4 to 7.1) |
| **64 MB (default)** | **15.8 s** | 6.8 s (6.5 to 7.1) |
| 128 MB | 16.2 s | 7.0 s (6.7 to 7.5) |
| 256 MB | 17.4 s | 6.3 s (6.2 to 6.5) |
| 512 MB | 19.0 s | 7.0 s (6.7 to 7.7) |
| 1024 MB | 19.1 s | 6.4 s (6.0 to 7.1) |

- **A larger table does not raise positions per second.** From 64 MB to 1 GB they fall by 12% with one
  thread and 8% with eight, probably because less of the table fits in the CPU's cache.
- **With 1 thread, 64 MB is the best size tried.**
- **With 8 threads, a larger table may help a little:** about 7% less time at 256 MB, or 0.3 more depth at
  512 MB and up. The sizes do not improve in order, so this could be chance.
- **8 threads reach depth 17 about 2.3 times sooner than 1**, much less than the 8× in positions per
  second, because threads often search the same position before either has stored it.

**Strength.** 7 threads against the engine with 1 thread, 0.1 s per move, 64 MB each, one game at a time:
142 wins, 9 losses and 49 draws, or **+279 Elo (+234 to +332)**. Matches of an engine against itself usually
exaggerate gains, so this should not be added to the rating against Stockfish.

**In the engine.**

- **The threads stay alive between moves.** The test version started new ones for every move. Answering
  `go depth 1` with 8 threads now takes 0.16 ms instead of 0.52 ms.
- **Time limits hold.** In 900 searches of 0.1 s, none took more than 3 ms too long.
- **A shorter match agrees.** 7 threads against 1, as above: 36 wins, 4 losses and 20 draws, or +207 Elo
  (+138 to +294). Other programs were running during part of it.
- **The gain depends on the computer being free.** With a web browser open, 8 threads searched 6.3 times as
  many positions per second as 1, not 8 times.

## Difficulty levels

Every level but Maximum searches a fixed number of positions per move, instead of for a fixed time, so it
plays equally well on any computer. The three weakest also find their ten best moves and choose one at
random, the better ones more often. "Carelessness" is how much worse a move has to be, in hundredths of a
pawn, to be chosen about a third as often as the best one. Because these levels share their positions
between ten moves, Intermediate needs more of them than Advanced.

Each level played Stockfish 19 at a set strength near its own, on the clock that its setting is calibrated
for (60 s + 0.6 s), with both colors in every opening:

| Level | Positions per move | Carelessness | Stockfish level | Games | W / L / D | Rating |
|---|---|---|---|---|---|---|
| Beginner | 600 | 60 | 1320 | 60 | 9 / 51 / 0 | 1019 ± 123 |
| Casual | 6,000 | 30 | 1320 | 40 | 14 / 26 / 0 | 1212 ± 113 |
| Intermediate | 15,000 | 10 | 1500 | 80 | 35 / 44 / 1 | 1461 ± 77 |
| Advanced | 5,000 | 0 | 1700 | 40 | 23 / 14 / 3 | 1780 ± 111 |
| Expert | 50,000 | 0 | 2100 | 40 | 21 / 19 / 0 | 2117 ± 108 |
| Maximum | all it can in 1 s | 0 | 2700 | 100 | 42 / 41 / 17 | 2703 ± 68 |

- **These are not human ratings.** They are on the computer-engine scale that Stockfish's setting is tied to.
- **Beginner's is the least certain,** because 1320 is the weakest that Stockfish can be set to.
- **Intermediate was adjusted once.** With a carelessness of 30 it was rated 1311 ± 111 (14 / 24 / 2 against
  1400), too close to Casual.
- **Maximum's rating is from the section above,** with one thread. It depends on the computer, and with more
  threads it is stronger.

## Finishing won games

In a game between two copies of the engine, the winner had a king and rook against a bare king, nine moves
from checkmate, and needed 37. The search sees about 16 half-moves ahead, and such a mate can be 31 away. Until
it is in sight, the usual evaluation thinks that one position is about as good as the next, so the engine
moved back and forth.

Against a bare king, the engine now follows a plan (`cpp/src/endgame.cpp`): drive that king to the edge of
the board, and bring its own king closer. From the same position it now needs nine moves, the fewest possible.

**A rook or a queen.** 60 random positions each, at least 10 moves from mate with a rook and 6 with a queen.
The bare king always plays the reply that holds out longest, which was calculated exactly. Games won within
50 moves, and their average length:

| Engine | Rook, before | Rook, after | Queen, before | Queen, after |
|---|---|---|---|---|
| 300,000 positions per move | 60 won, 15.6 moves | 60 won, 13.3 moves | 60 won, 8.6 moves | 60 won, 7.6 moves |
| Expert | 57 won, 20.4 moves | 60 won, 13.7 moves | 60 won, 12.8 moves | 60 won, 8.0 moves |
| Advanced | 13 won, 27.1 moves | 60 won, 13.8 moves | 35 won, 22.4 moves | 60 won, 8.8 moves |
| Intermediate | 0 won | 60 won, 13.4 moves | 22 won, 37.0 moves | 60 won, 8.3 moves |
| Casual | 0 won | 60 won, 13.8 moves | 16 won, 29.2 moves | 60 won, 8.5 moves |
| Beginner | 0 won | 59 won, 22.7 moves | 3 won, 22.3 moves | 60 won, 11.3 moves |
| Fewest possible | | 12.3 moves | | 6.8 moves |

**Two pieces.** 32 positions each, at 300,000 positions per move, with Stockfish defending:

| | Before | After |
|---|---|---|
| Rook and bishop | 32 won, 8.4 moves | 32 won, 7.2 moves |
| Rook and knight | 32 won, 10.6 moves | 32 won, 8.4 moves |
| Two bishops | 32 won, 16.3 moves | 32 won, 12.0 moves |
| Bishop and knight | 4 won | 32 won, 24.0 moves |

**The rest of the game is unchanged.** At 50,000 positions per move, the new version won 265, lost 260 and
drew 275 games against the old one: +2 Elo (-17 to +22).

**Announced mates are real.** In 60 games, the engine announced a mate in 367 positions, and Stockfish
confirmed every one. In 26 of them it had to search deeper to see it.

## The desktop game's window

The engine runs as a separate program, so that a long search can't freeze the window. Each preset was
measured for about 20 s on the analysis board, in a window of 1823 × 1224 pixels, going back and forth in a
game of 200 moves (100 each). Seven rating games kept the processor busy at the same time:

| Preset | Threads | Usual frame | Longest frame | Stop, longest | Engine memory | Window memory |
|---|---|---|---|---|---|---|
| Eco | 1 | 9.8 ms | 29.6 ms | 1.9 ms | 22 MB (16 MB table) | 102 MB |
| Balanced | 4 | 10.7 ms | 29.4 ms | 2.5 ms | 72 MB (64 MB table) | 111 MB |
| Performance | 7 | 13.4 ms | 44.0 ms | 4.3 ms | 73 MB (64 MB table) | 116 MB |

The targets were 50 ms for a frame, 100 ms for Stop, and for the engine at most 50 MB on top of its table.
"Stop" is the time until the engine is ready for the next command, over 20 searches. All of this was
measured without showing the window on the screen.

## The website

The same C++ code runs in the visitor's browser, compiled to WebAssembly with Emscripten 7.0.5. Measured in
Chrome without a window, on the same computer.

**Speed.** About 80% of the native engine's. Both searched the same four positions, 0.4 s each, taking turns.
Median of 5 rounds:

| Threads | Native | In the browser | Compared with native |
|---|---|---|---|
| 1 | 1.95 million/s | 1.60 million/s | 82% |
| 2 | 3.29 million/s | 2.63 million/s | 79% |
| 4 | 6.23 million/s | 5.03 million/s | 81% |
| 8 | 12.34 million/s | 10.14 million/s | 83% |
| 16 | 22.78 million/s | 18.24 million/s | 80% |

The laptop was running slower than for the tables further up (the native engine reached 1.95 instead of 2.84
million positions per second with one thread), so only the last column says something about the browser.

**The same search.** On the bench positions to depth 9, with one thread, it searches 570,191 positions, exactly
as many as the native engine. The engine lab checks this on the visitor's own device.

**Staying responsive.** Each preset was measured on the analysis board, loading a game of 200 moves (100 each)
and then going back and forth through it with the engine running. "Busy" is the longest time that the page
worked on one thing, so that a key press could have had to wait for it. Four runs with 400 steps each:

| Preset | Threads | Busy, loading | Busy, stepping | Stop, longest | Memory |
|---|---|---|---|---|---|
| Eco | 1 | 33 ms | 15 ms | 2.2 ms | 28 MB (16 MB table) |
| Balanced | 4 | 31 ms | 20 ms | 4.3 ms | 80 MB (64 MB table) |
| Performance | 8 | 32 ms | 14 ms | 4.5 ms | 86 MB (64 MB table) |

- **The targets were** 50 ms, 100 ms for Stop, and at most 50 MB on top of the table. "Memory" is the page and
  the engine together.
- **Large files don't block it either.** Opening a file with 14,568 games (19 MB) keeps the page busy for at most
  41 ms at a time. At first it was 1,216 ms.
- **On a processor slowed down four times,** loading the game took up to 68 ms at a time and a step up to 46 ms.
- **A brand-new browser is slower once,** so its first page is not in the table. In the first second and a half
  it sets up its graphics, which held the page up for up to 0.2 s, and the picture for up to 0.7 s. The page's
  own work still took less than 40 ms at a time, and Stop at most 12 ms.

**Starting.** The engine used to search for its "magic numbers", which it needs to look up where rooks and
bishops can go, each time it started. Now they are stored in the program. It starts in 40 ms instead of 350,
and in the browser in 60 ms instead of 1,000.
