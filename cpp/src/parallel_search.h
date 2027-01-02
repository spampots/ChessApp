// Runs the search on several threads ("lazy SMP").
//
// Every thread searches the same position on its own. They cooperate only
// through the shared transposition table: whatever one has already searched,
// the others can skip. Splitting the moves between them instead would mean
// starting most of them without a good score to compare against, which is what
// lets the search skip so much.
//
// The first searcher runs on the caller's thread and is in charge: it watches
// the clock, reports progress and gives the answer. The helpers have a thread
// each, which sleeps between searches.
#pragma once

#include <condition_variable>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#include "search.h"

// Browsers only allow threads on pages that are cut off from other websites. The
// website has a second build of the engine, without threads, for everywhere else.
#if defined(__EMSCRIPTEN__) && !defined(__EMSCRIPTEN_PTHREADS__)
constexpr bool HAS_THREADS = false;
#else
constexpr bool HAS_THREADS = true;
#endif

constexpr int MAX_THREADS = HAS_THREADS ? 64 : 1;

class ParallelSearch {
public:
    explicit ParallelSearch(int hashMb = DEFAULT_HASH_MB) : table_(hashMb) { setThreads(1); }
    ~ParallelSearch() { stopHelpers(); }
    ParallelSearch(const ParallelSearch&) = delete;
    ParallelSearch& operator=(const ParallelSearch&) = delete;

    // Same as Searcher::findBestMove, but on all threads.
    Move findBestMove(Position& pos, const SearchLimits& limits, const std::atomic<bool>& stop,
                      const Searcher::InfoCallback& onInfo = {});
    const std::vector<SearchInfo>& lines() const { return searchers_[0]->lines(); }
    std::uint64_t nodes() const;  // of all threads together

    // None of these may be called during a search.
    void setThreads(int count);
    void setHashSize(int megabytes) { table_.resize(megabytes); }
    void setPlain(bool plain);
    void newGame() { table_.clear(); }

private:
    void helperLoop(int index);
    void startHelping(const Position& pos, const SearchLimits& limits);
    void finishHelping();
    void stopHelpers();

    TranspositionTable table_;
    std::vector<std::unique_ptr<Searcher>> searchers_;
    bool plain_ = false;

    std::vector<std::thread> helpers_;  // helpers_[i] runs searchers_[i + 1]
    std::atomic<bool> stopSearching_{false};

    // What to search, written while no helper is working.
    Position position_;
    SearchLimits limits_;

    // Guards everything below.
    std::mutex mutex_;
    std::condition_variable wake_, done_;
    int searchNumber_ = 0;  // goes up to start the helpers
    int working_ = 0;       // helpers that haven't finished yet
    bool quit_ = false;
};
