#include "uci.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <mutex>
#include <sstream>
#include <stdexcept>

#include "movegen.h"

namespace {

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

void printInfo(const SearchInfo& info) {
    std::ostringstream out;
    out << "info depth " << info.depth << " score " << formatScore(info.score) << " nodes " << info.nodes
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

void Uci::run() {
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream args(line);
        std::string command;
        args >> command;

        if (command == "uci") {
            printLine("id name ChessApp C++\nid author spampots\nuciok");
        } else if (command == "isready") {
            printLine("readyok");
        } else if (command == "ucinewgame") {
            stopSearch();
            pos_ = Position();
        } else if (command == "position") {
            stopSearch();
            handlePosition(args);
        } else if (command == "go") {
            stopSearch();
            handleGo(args);
        } else if (command == "stop") {
            stopSearch();
        } else if (command == "quit") {
            return;
        } else if (command == "fen") {  // this and "eval" are extras, not part of UCI
            stopSearch();
            printLine(pos_.fen());
        } else if (command == "eval") {
            stopSearch();
            printLine("eval cp " + std::to_string(pos_.evaluate()) + " (White's side)");
        }
        // UCI says to ignore anything unknown.
    }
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

    while (args >> token) {
        const MoveList legal = legalMoves(pos_);
        const Move* move = std::find_if(legal.begin(), legal.end(), [&](Move m) { return m.uci() == token; });
        if (move == legal.end()) {
            printLine("info string illegal move: " + token);
            return;
        }
        pos_.makeMove(*move);
    }
}

// go [depth N] [movetime MS] [wtime MS btime MS winc MS binc MS movestogo N] [infinite] [perft N]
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
    }
    startSearch(limits, infinite);
}

void Uci::startSearch(const SearchLimits& limits, bool infinite) {
    stop_ = false;
    // The thread works on its own copy of the position.
    thread_ = std::thread([this, limits, infinite, pos = pos_]() mutable {
        const Move best = searcher_.findBestMove(pos, limits, stop_, printInfo);
        // "go infinite" must not answer before "stop", even if the search ends.
        if (infinite) stop_.wait(false);
        printLine("bestmove " + (best ? best.uci() : std::string("(none)")));
    });
}

void Uci::stopSearch() {
    stop_ = true;
    stop_.notify_all();
    if (thread_.joinable()) thread_.join();
}

void runBench(int depth) {
    const std::pair<const char*, const char*> positions[] = {
        {"start", Position::START_FEN},
        {"kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"},
        {"pos3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"},
        {"pos4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"},
        {"pos5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"},
        {"pos6", "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10"},
    };
    const std::atomic<bool> stop{false};
    Searcher searcher;
    std::uint64_t totalNodes = 0;
    double totalSeconds = 0;

    std::printf("%-10s%7s%14s%10s%14s\n", "position", "best", "nodes", "time", "nodes/s");
    for (auto [name, fen] : positions) {
        Position pos{std::string(fen)};
        const auto start = std::chrono::steady_clock::now();
        const Move best = searcher.findBestMove(pos, {depth, 0}, stop);
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        std::printf("%-10s%7s%14llu%9.3fs%14.0f\n", name, best.uci().c_str(),
                    static_cast<unsigned long long>(searcher.nodes()), seconds,
                    searcher.nodes() / std::max(seconds, 1e-6));
        totalNodes += searcher.nodes();
        totalSeconds += seconds;
    }
    std::printf("%-10s%7s%14llu%9.3fs%14.0f\n", "total", "", static_cast<unsigned long long>(totalNodes),
                totalSeconds, totalNodes / std::max(totalSeconds, 1e-6));
}
