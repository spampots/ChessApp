#pragma once

#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <mutex>
#include <optional>
#include <random>
#include <string>
#include <thread>
#include <vector>

#include "book.h"
#include "level.h"
#include "position.h"
#include "parallel_search.h"

// Carries out UCI commands and answers on standard output.
//
// The search runs on its own thread so that "stop" and "isready" are still
// answered while the engine is thinking.
class Uci {
public:
    explicit Uci(int hashMb = DEFAULT_HASH_MB);
    ~Uci();

    // Reads commands from standard input until "quit" or the end of input.
    void run();
    // Carries out a single command. Returns false if it was "quit".
    bool handle(const std::string& line);

private:
    void handleOption(std::istringstream& args);
    void handlePosition(std::istringstream& args);
    void handleGo(std::istringstream& args);
    bool playFromBook();
    bool loadBook();
    void printOpening();
    void startSearch(const SearchLimits& limits, bool infinite, int carelessness);
    void stopSearch();
    void searchLoop();

    Position pos_;
    ParallelSearch searcher_;
    std::vector<std::uint64_t> keys_;  // of pos_ and the positions before it
    std::optional<Book> book_;         // loaded when it is first needed
    bool ownBook_ = false;
    int lines_ = 1;             // how many of the best moves to report
    int level_ = 0;             // 1 is the weakest, 0 plays at full strength
    std::mt19937 random_{std::random_device{}()};

    std::atomic<bool> stop_{false};
    std::thread thread_;  // for searching; it sleeps in between

    // Guards everything below.
    std::mutex mutex_;
    std::condition_variable wake_, done_;
    std::function<void()> search_;  // what the thread is doing, or about to do, if anything
    bool quit_ = false;
};

// Searches a fixed set of positions to a fixed depth and reports the speed.
void runBench(int depth, int threads = 1);
