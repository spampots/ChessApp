// Search: iterative deepening over negamax with alpha-beta pruning, and a
// quiescence search at the leaves. The same algorithm as engine/search.py, so
// both must report the same score for the same position and depth.
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <functional>
#include <vector>

#include "position.h"

// Mate scores are CHECKMATE minus the distance in plies, which keeps them far
// above any normal evaluation and makes a closer mate score higher.
constexpr int CHECKMATE = 100000;
constexpr int MATE_THRESHOLD = CHECKMATE - 1000;
constexpr int INFINITE_SCORE = CHECKMATE + 1;
constexpr int STALEMATE = 0;

constexpr int MAX_DEPTH = 64;
constexpr int MAX_PLY = 100;  // hard stop for very long quiescence lines

struct SearchLimits {
    int depth = MAX_DEPTH;
    std::int64_t timeMs = 0;  // 0 means no time limit
};

// Reported after each finished depth.
struct SearchInfo {
    int depth = 0;
    int score = 0;  // centipawns from the side to move's point of view
    std::uint64_t nodes = 0;
    double seconds = 0;
    std::vector<Move> pv;  // the line the engine expects
};

class Searcher {
public:
    using InfoCallback = std::function<void(const SearchInfo&)>;

    // Searches depth 1, 2, 3, ... and returns the best move from the deepest
    // search that finished, or an empty move if there are no legal moves.
    // Setting `stop` from another thread ends the search early.
    Move findBestMove(Position& pos, const SearchLimits& limits, const std::atomic<bool>& stop,
                      const InfoCallback& onInfo = {});

    std::uint64_t nodes() const { return nodes_; }

private:
    int searchRoot(std::vector<Move>& moves, int depth, Move& best);
    int negamax(int depth, int ply, int alpha, int beta);
    int quiesce(int ply, int alpha, int beta);

    void countNode();
    double elapsedSeconds() const;
    void updatePv(int ply, Move m);

    Position* pos_ = nullptr;
    const std::atomic<bool>* stop_ = nullptr;
    bool stopped_ = false;  // once set, every search function returns at once
    std::uint64_t nodes_ = 0;
    std::chrono::steady_clock::time_point start_;
    double timeLimit_ = 0;

    // pv_[ply] is the best line found from that ply onward.
    Move pv_[MAX_DEPTH + 2][MAX_DEPTH + 2];
    int pvLength_[MAX_DEPTH + 2] = {};
};
