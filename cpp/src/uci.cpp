#include "uci.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <sstream>
#include <stdexcept>

#include "endgame.h"
#include "movegen.h"

namespace {

constexpr int MAX_LINES = 10;

// Both threads print, so whole lines are written under a lock, and flushed
// because the reader is usually another program waiting on a pipe.
void printLine(const std::string& line) {
    static std::mutex mutex;
    std::lock_guard lock(mutex);
    std::cout << line << std::endl;
}

// UCI gives mate scores in moves rather than plies, negative when being mated.
std::string formatScore(int score) {
    if (score >= MATE_THRESHOLD) return "mate " + std::to_string((CHECKMATE - score + 1) / 2);
    if (score <= -MATE_THRESHOLD) return "mate -" + std::to_string((CHECKMATE + score) / 2);
    return "cp " + std::to_string(score);
}

void printInfo(const SearchInfo& info, int lineCount) {
    std::ostringstream out;
    out << "info depth " << info.depth;
    if (lineCount > 1) out << " multipv " << info.line;
    out << " score " << formatScore(info.score) << " nodes " << info.nodes
        << " nps " << static_cast<std::uint64_t>(info.nodes / std::max(info.seconds, 1e-6)) << " time "
        << static_cast<std::int64_t>(info.seconds * 1000) << " pv";
    for (Move m : info.pv) out << ' ' << m.uci();
    printLine(out.str());
}

// How long to think when playing on a clock.
std::int64_t timeForMove(std::int64_t remaining, std::int64_t increment, std::int64_t movesToGo) {
    const std::int64_t moves = movesToGo > 0 ? std::min<std::int64_t>(movesToGo + 1, 25) : 25;
    const std::int64_t budget = remaining / moves + increment * 3 / 4;
    // Keep a little back for the time it takes to send the move.
    return std::max<std::int64_t>(1, std::min(budget, remaining - 50));
}

// Prints the leaf count under each root move, for tracking down a mismatch.
void printPerft(Position& pos, int depth) {
    const auto start = std::chrono::steady_clock::now();
    std::uint64_t total = 0;
    for (Move m : legalMoves(pos)) {
        pos.makeMove(m);
        const std::uint64_t nodes = perft(pos, depth - 1);
        pos.undoMove(m);
        total += nodes;
        printLine(m.uci() + ": " + std::to_string(nodes));
    }
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    printLine("Nodes searched: " + std::to_string(total));
    printLine("info string " + std::to_string(static_cast<std::int64_t>(seconds * 1000)) + " ms, " +
              std::to_string(static_cast<std::uint64_t>(total / std::max(seconds, 1e-6))) + " nodes/s");
}

}  // namespace

Uci::Uci(int hashMb) : searcher_(hashMb) {
    if constexpr (HAS_THREADS) thread_ = std::thread(&Uci::searchLoop, this);
}

Uci::~Uci() {
    stopSearch();
    {
        std::lock_guard lock(mutex_);
        quit_ = true;
    }
    wake_.notify_one();
    if (thread_.joinable()) thread_.join();
}

void Uci::run() {
    std::string line;
    while (std::getline(std::cin, line) && handle(line)) {
    }
}

bool Uci::handle(const std::string& line) {
    std::istringstream args(line);
    std::string command;
    args >> command;

    if (command == "uci") {
        // The book is off by default, so that matches and tests are repeatable.
        printLine("id name ChessApp C++\nid author spampots\n"
                  "option name Hash type spin default " + std::to_string(DEFAULT_HASH_MB) + " min 1 max 1024\n"
                  "option name Threads type spin default 1 min 1 max " + std::to_string(MAX_THREADS) + "\n"
                  "option name MultiPV type spin default 1 min 1 max " + std::to_string(MAX_LINES) + "\n"
                  "option name Level type spin default 0 min 0 max " + std::to_string(LEVEL_COUNT) + "\n"
                  "option name OwnBook type check default false\n"
                  "option name Plain type check default false\nuciok");
    } else if (command == "isready") {
        printLine("readyok");
    } else if (command == "setoption") {
        stopSearch();
        handleOption(args);
    } else if (command == "ucinewgame") {
        stopSearch();
        pos_ = Position();
        searcher_.newGame();
    } else if (command == "position") {
        stopSearch();
        handlePosition(args);
    } else if (command == "go") {
        stopSearch();
        handleGo(args);
    } else if (command == "stop") {
        stopSearch();
    } else if (command == "quit") {
        return false;
    } else if (command == "opening") {  // this and the ones below are extras, not part of UCI
        stopSearch();
        printOpening();
    } else if (command == "fen") {
        stopSearch();
        printLine(pos_.fen());
    } else if (command == "key") {
        stopSearch();
        printLine("key " + std::to_string(pos_.key()));
    } else if (command == "eval") {
        stopSearch();
        printLine("eval cp " + std::to_string(pos_.evaluate()) + " (White's side)");
    } else if (command == "bench") {  // bench [N] [T], as on the command line
        stopSearch();
        int depth = 5, threads = 1;
        args >> depth >> threads;
        runBench(depth, std::clamp(threads, 1, MAX_THREADS));
    }
    // UCI says to ignore anything unknown.
    return true;
}

// setoption name Hash|Threads|MultiPV|Level|OwnBook|Plain value <value>
void Uci::handleOption(std::istringstream& args) {
    std::string token, name, value;
    args >> token >> name >> token >> value;
    // UCI option names are not case-sensitive.
    std::transform(name.begin(), name.end(), name.begin(), [](unsigned char c) { return std::tolower(c); });
    if (name == "hash") {
        searcher_.setHashSize(std::clamp(std::atoi(value.c_str()), 1, 1024));
    } else if (name == "threads") {
        searcher_.setThreads(std::clamp(std::atoi(value.c_str()), 1, MAX_THREADS));
    } else if (name == "multipv") {
        lines_ = std::clamp(std::atoi(value.c_str()), 1, MAX_LINES);
    } else if (name == "level") {  // see level.h
        level_ = std::clamp(std::atoi(value.c_str()), 0, LEVEL_COUNT);
    } else if (name == "plain") {  // for tests: see search.h
        searcher_.setPlain(value == "true");
    } else if (name == "ownbook") {
        ownBook_ = value == "true" && loadBook();
    }
}

// Returns whether there is a book to use.
bool Uci::loadBook() {
    if (book_) return true;
    try {
        book_.emplace(OPENINGS_TEXT);
    } catch (const std::invalid_argument& error) {
        printLine(std::string("info string invalid opening book: ") + error.what());
    }
    return book_.has_value();
}

// Names the opening of the game so far, by the last position that has a name.
// The name is empty if there is none.
void Uci::printOpening() {
    std::string name;
    if (loadBook())
        for (auto key = keys_.rbegin(); key != keys_.rend() && name.empty(); ++key) name = book_->openingName(*key);
    printLine("info string opening " + name);
}

// position startpos|fen <fen> [moves <move> ...]
void Uci::handlePosition(std::istringstream& args) {
    std::string token, fen;
    args >> token;
    if (token == "startpos") {
        fen = Position::START_FEN;
        args >> token;  // "moves", if there are any
    } else if (token == "fen") {
        while (args >> token && token != "moves") fen += token + ' ';
    } else {
        return;
    }

    try {
        pos_ = Position(fen);
    } catch (const std::invalid_argument& error) {
        printLine(std::string("info string invalid fen: ") + error.what());
        return;
    }

    keys_ = {pos_.key()};
    while (args >> token) {
        const MoveList legal = legalMoves(pos_);
        const Move* move = std::find_if(legal.begin(), legal.end(), [&](Move m) { return m.uci() == token; });
        if (move == legal.end()) {
            printLine("info string illegal move: " + token);
            return;
        }
        pos_.makeMove(*move);
        keys_.push_back(pos_.key());
    }
}

// go [depth N] [nodes N] [movetime MS] [wtime MS btime MS winc MS binc MS movestogo N] [infinite] [perft N]
void Uci::handleGo(std::istringstream& args) {
    SearchLimits limits;
    std::int64_t remaining[2] = {0, 0}, increment[2] = {0, 0}, movesToGo = 0;
    bool infinite = false, onClock = false;

    std::string token;
    while (args >> token) {
        if (token == "infinite") {
            infinite = true;
        } else if (token == "depth") {
            args >> limits.depth;
        } else if (token == "nodes") {
            args >> limits.nodes;
        } else if (token == "movetime") {
            args >> limits.timeMs;
            limits.timeMs = std::max<std::int64_t>(1, limits.timeMs);
        } else if (token == "wtime" || token == "btime") {
            args >> remaining[token == "wtime" ? WHITE : BLACK];
            onClock = true;
        } else if (token == "winc" || token == "binc") {
            args >> increment[token == "winc" ? WHITE : BLACK];
        } else if (token == "movestogo") {
            args >> movesToGo;
        } else if (token == "perft") {
            int depth = 1;
            args >> depth;
            printPerft(pos_, std::max(1, depth));
            return;
        }
    }
    if (onClock && !limits.timeMs && !infinite) {
        const Color us = pos_.sideToMove();
        limits.timeMs = timeForMove(remaining[us], increment[us], movesToGo);
        limits.softTimeMs = std::max<std::int64_t>(1, limits.timeMs / 2);  // save time that would likely be wasted
    }
    // "infinite" asks for analysis, so it always searches.
    if (!infinite && ownBook_ && playFromBook()) return;
    limits.lines = lines_;
    int carelessness = 0;
    if (level_ > 0 && !infinite) {
        const Level& level = LEVELS[level_ - 1];
        limits.nodes = level.nodes;
        // Against a bare king most moves score about the same. Choosing among
        // them at random would never get to checkmate.
        if (!hasOnlyKing(pos_, ~pos_.sideToMove())) carelessness = level.carelessness;
        if (carelessness > 0) limits.lines = LEVEL_CHOICES;
    }
    startSearch(limits, infinite, carelessness);
}

// Answers with a book move if there is one. Returns whether it did.
bool Uci::playFromBook() {
    const Move move = book_->pick(pos_);
    if (!move) return false;
    // Name the opening this move leads to, or failing that, the one so far.
    Position next = pos_;
    next.makeMove(move);
    std::string name = book_->openingName(next.key());
    if (name.empty()) name = book_->openingName(pos_.key());
    if (!name.empty()) printLine("info string opening " + name);
    printLine("bestmove " + move.uci());
    return true;
}

void Uci::startSearch(const SearchLimits& limits, bool infinite, int carelessness) {
    stop_ = false;
    // It works on its own copy of the position.
    auto search = [this, limits, infinite, carelessness, pos = pos_]() mutable {
        Move best = searcher_.findBestMove(pos, limits, stop_,
                                           [&](const SearchInfo& info) { printInfo(info, limits.lines); });
        if (carelessness > 0 && !searcher_.lines().empty())
            best = chooseCarelessly(searcher_.lines(), carelessness, random_);
        // "go infinite" must not answer before "stop", even if the search ends.
        if (infinite && HAS_THREADS) stop_.wait(false);
        printLine("bestmove " + (best ? best.uci() : std::string("(none)")));
    };
    if constexpr (!HAS_THREADS) {
        search();  // nothing can stop it from here, so the website gives up on the whole engine instead
        return;
    }
    {
        std::lock_guard lock(mutex_);
        search_ = std::move(search);
    }
    wake_.notify_one();
}

void Uci::stopSearch() {
    stop_ = true;
    stop_.notify_all();
    std::unique_lock lock(mutex_);
    done_.wait(lock, [&] { return !search_; });
}

void Uci::searchLoop() {
    std::unique_lock lock(mutex_);
    while (true) {
        wake_.wait(lock, [&] { return quit_ || search_; });
        if (quit_) return;
        lock.unlock();
        search_();
        lock.lock();
        search_ = nullptr;
        done_.notify_one();
    }
}

void runBench(int depth, int threads) {
    const std::pair<const char*, const char*> positions[] = {
        {"start", Position::START_FEN},
        {"kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"},
        {"pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"},
        {"pos4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"},
        {"pos5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"},
        {"pos6", "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10"},
    };
    const std::atomic<bool> stop{false};
    std::uint64_t totalNodes = 0;
    double totalSeconds = 0;

    std::printf("%-10s%7s%14s%10s%14s\n", "position", "best", "nodes", "time", "nodes/s");
    for (auto [name, fen] : positions) {
        Position pos{std::string(fen)};
        ParallelSearch searcher;  // a fresh one each time, so the results don't affect each other
        searcher.setThreads(threads);
        const auto start = std::chrono::steady_clock::now();
        const Move best = searcher.findBestMove(pos, {.depth = depth}, stop);
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        std::printf("%-10s%7s%14llu%9.3fs%14.0f\n", name, best.uci().c_str(),
                    static_cast<unsigned long long>(searcher.nodes()), seconds,
                    searcher.nodes() / std::max(seconds, 1e-6));
        totalNodes += searcher.nodes();
        totalSeconds += seconds;
    }
    std::printf("%-10s%7s%14llu%9.3fs%14.0f\n", "total", "", static_cast<unsigned long long>(totalNodes),
                totalSeconds, totalNodes / std::max(totalSeconds, 1e-6));
    std::fflush(stdout);
}
