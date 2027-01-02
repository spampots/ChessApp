// Search: iterative deepening over negamax with alpha-beta pruning, and a
// quiescence search at the leaves.
//
// This is the algorithm of engine/search.py plus ways to skip work, and a plan
// for won endings (endgame.h). Whatever can change the score is turned off by
// setPlain(true); both engines must then report the same score for the same
// position and depth, which the tests check.
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <functional>
#include <vector>

#include "position.h"
#include "transposition.h"

// Mate scores are CHECKMATE minus the distance in plies, which keeps them far
// above any normal evaluation and makes a closer mate score higher.
constexpr int CHECKMATE = 100000;
constexpr int MATE_THRESHOLD = CHECKMATE - 1000;
constexpr int INFINITE_SCORE = CHECKMATE + 1;
constexpr int DRAW = 0;

constexpr int MAX_DEPTH = 64;
constexpr int MAX_PLY = 100;  // hard stop for very long quiescence lines
constexpr int DEFAULT_HASH_MB = 64;

struct SearchLimits {
    int depth = MAX_DEPTH;
    std::int64_t timeMs = 0;      // 0 means no time limit
    std::int64_t softTimeMs = 0;  // for playing on a clock: start no new depth after this long
    int firstDepth = 1;           // more than 1 skips the shallowest searches
    std::uint64_t nodes = 0;      // 0 means no limit; the first depth is finished in any case
    int lines = 1;                // how many of the best moves to find
};

// What the search has learned about quiet moves, to order the ones that say
// nothing by themselves. A move that refuted one position often refutes others.
struct MoveHistory {
    // The last two quiet moves that caused a cutoff at each ply ("killers").
    Move killers[MAX_DEPTH + 2][2];
    // How often a quiet move has caused cutoffs anywhere, by side, from and to.
    int score[2][64][64] = {};

    void addCutoff(Color side, int ply, int depth, Move cutoff, const MoveList& triedBefore);
    void newSearch();
};

// Reported after each finished depth, once for each line asked for.
struct SearchInfo {
    int depth = 0;
    int line = 1;  // 1 for the best move, 2 for the second best, ...
    int score = 0;  // centipawns from the side to move's point of view
    std::uint64_t nodes = 0;
    double seconds = 0;
    std::vector<Move> pv;  // the line the engine expects
};

// Searches on one thread. See parallel_search.h for using several.
class Searcher {
public:
    using InfoCallback = std::function<void(const SearchInfo&)>;

    explicit Searcher(TranspositionTable& table) : table_(table) {}

    // Searches depth 1, 2, 3, ... and returns the best move from the deepest
    // search that finished, or an empty move if there are no legal moves.
    // Setting `stop` from another thread ends the search early.
    Move findBestMove(Position& pos, const SearchLimits& limits, const std::atomic<bool>& stop,
                      const InfoCallback& onInfo = {});

    // The best moves from the deepest search that finished, best first.
    const std::vector<SearchInfo>& lines() const { return lines_; }
    std::uint64_t nodes() const { return nodes_.load(std::memory_order_relaxed); }
    void resetNodes() { nodes_ = 0; }

    void setPlain(bool plain) { plain_ = plain; }

private:
    int searchAroundGuess(std::vector<Move>& moves, std::size_t first, int depth, int guess);
    int searchRoot(std::vector<Move>& moves, std::size_t first, int depth, int alpha, int beta);
    int searchMove(int depth, int reduction, int ply, int alpha, int beta, bool firstMove);
    int negamax(int depth, int ply, int alpha, int beta, bool afterNullMove = false);
    int quiesce(int ply, int alpha, int beta);

    bool scoreFromEarlierSearch(int depth, int ply, int alpha, int beta, int& score, Move& tableMove) const;
    void storeResult(int depth, int ply, int best, Move bestMove, int alpha, int beta);
    int evaluate() const;  // from the side to move's point of view
    void countNode();
    double elapsedSeconds() const;
    void updatePv(int ply, Move m);

    Position* pos_ = nullptr;
    const std::atomic<bool>* stop_ = nullptr;
    bool stopped_ = false;  // once set, every search function returns at once
    std::atomic<std::uint64_t> nodes_{0};  // only this thread changes it, but others read it
    std::chrono::steady_clock::time_point start_;
    double timeLimit_ = 0;  // in seconds
    std::uint64_t nodeLimit_ = 0;
    std::vector<SearchInfo> lines_;
    bool plain_ = false;
    TranspositionTable& table_;  // shared with the other threads
    MoveHistory history_;

    // pv_[ply] is the best line found from that ply onward.
    Move pv_[MAX_DEPTH + 2][MAX_DEPTH + 2];
    int pvLength_[MAX_DEPTH + 2] = {};
};
