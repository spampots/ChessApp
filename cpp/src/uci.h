#pragma once

#include <atomic>
#include <cstdint>
#include <optional>
#include <random>
#include <string>
#include <thread>
#include <vector>

#include "book.h"
#include "level.h"
#include "position.h"
#include "parallel_search.h"

// Reads UCI commands from standard input until "quit" or the end of input.
//
// The search runs on its own thread so that "stop" and "isready" are still
// answered while the engine is thinking.
class Uci {
public:
    ~Uci() { stopSearch(); }
    void run();

private:
    void handleOption(std::istringstream& args);
    void handlePosition(std::istringstream& args);
    void handleGo(std::istringstream& args);
    bool playFromBook();
    bool loadBook();
    void printOpening();
    void startSearch(const SearchLimits& limits, bool infinite, int carelessness);
    void stopSearch();

    Position pos_;
    ParallelSearch searcher_;
    std::vector<std::uint64_t> keys_;  // of pos_ and the positions before it
    std::optional<Book> book_;         // loaded when it is first needed
    bool ownBook_ = false;
    int lines_ = 1;             // how many of the best moves to report
    int level_ = 0;             // 1 is the weakest, 0 plays at full strength
    std::mt19937 random_{std::random_device{}()};
    std::thread thread_;
    std::atomic<bool> stop_{false};
};

// Searches a fixed set of positions to a fixed depth and reports the speed.
void runBench(int depth, int threads = 1);
