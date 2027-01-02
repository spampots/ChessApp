#include "parallel_search.h"

void ParallelSearch::setThreads(int count) {
    stopHelpers();
    searchers_.clear();
    for (int i = 0; i < count; ++i) searchers_.push_back(std::make_unique<Searcher>(table_));
    setPlain(plain_);
    searchNumber_ = 0;
    for (int i = 1; i < count; ++i) helpers_.emplace_back(&ParallelSearch::helperLoop, this, i);
}

void ParallelSearch::setPlain(bool plain) {
    plain_ = plain;
    for (auto& searcher : searchers_) searcher->setPlain(plain);
}

std::uint64_t ParallelSearch::nodes() const {
    std::uint64_t total = 0;
    for (const auto& searcher : searchers_) total += searcher->nodes();
    return total;
}

Move ParallelSearch::findBestMove(Position& pos, const SearchLimits& limits, const std::atomic<bool>& stop,
                                  const Searcher::InfoCallback& onInfo) {
    table_.newSearch();
    for (auto& searcher : searchers_) searcher->resetNodes();

    // Plain mode doesn't use the table, so helpers would have no way to help. A
    // node limit is for searching equally well on every machine, so only one
    // thread works then.
    const bool useHelpers = !plain_ && limits.nodes == 0 && !helpers_.empty();
    if (useHelpers) startHelping(pos, limits);
    const Move best = searchers_[0]->findBestMove(pos, limits, stop, [&](SearchInfo info) {
        info.nodes = nodes();
        if (onInfo) onInfo(info);
    });
    if (useHelpers) finishHelping();
    return best;
}

void ParallelSearch::startHelping(const Position& pos, const SearchLimits& limits) {
    position_ = pos;
    limits_ = {.depth = limits.depth, .lines = limits.lines};  // the first searcher watches the clock
    stopSearching_ = false;
    {
        std::lock_guard lock(mutex_);
        working_ = static_cast<int>(helpers_.size());
        ++searchNumber_;
    }
    wake_.notify_all();
}

void ParallelSearch::finishHelping() {
    stopSearching_ = true;
    std::unique_lock lock(mutex_);
    done_.wait(lock, [&] { return working_ == 0; });
}

void ParallelSearch::helperLoop(int index) {
    int lastSearch = 0;
    while (true) {
        {
            std::unique_lock lock(mutex_);
            wake_.wait(lock, [&] { return quit_ || searchNumber_ != lastSearch; });
            if (quit_) return;
            lastSearch = searchNumber_;
        }
        Position pos = position_;
        SearchLimits limits = limits_;
        limits.firstDepth = 1 + index % 2;  // so that they don't all do the same work
        searchers_[index]->findBestMove(pos, limits, stopSearching_);
        {
            std::lock_guard lock(mutex_);
            if (--working_ == 0) done_.notify_one();
        }
    }
}

void ParallelSearch::stopHelpers() {
    {
        std::lock_guard lock(mutex_);
        quit_ = true;
    }
    wake_.notify_all();
    for (std::thread& helper : helpers_) helper.join();
    helpers_.clear();
    quit_ = false;
}
