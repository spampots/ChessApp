#pragma once

#include <atomic>
#include <optional>
#include <string>
#include <thread>

#include "book.h"
#include "position.h"
#include "search.h"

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
    void startSearch(const SearchLimits& limits, bool infinite);
    void stopSearch();

    Position pos_;
    Searcher searcher_;
    std::optional<Book> book_;  // empty unless the OwnBook option is on
    std::thread thread_;
    std::atomic<bool> stop_{false};
};

// Searches a fixed set of positions to a fixed depth and reports the speed.
void runBench(int depth);
