#include "book.h"

#include <algorithm>
#include <sstream>
#include <stdexcept>

#include "movegen.h"

namespace {

// The most specific name that covers both, or "" if they are unrelated. Names
// go from general to specific: "Sicilian Defense: Dragon, Classical".
std::string commonName(std::string a, const std::string& b) {
    while (!a.empty()) {
        if (b == a || b.starts_with(a + ':') || b.starts_with(a + ',')) return a;
        const std::size_t separator = a.find_last_of(":,");
        a.erase(separator == std::string::npos ? 0 : separator);
    }
    return a;
}

}  // namespace

Book::Book(const std::string& text) {
    std::istringstream lines(text);
    std::string line;
    while (std::getline(lines, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        const std::size_t separator = line.find(" = ");
        if (separator == std::string::npos) throw std::invalid_argument("no \" = \" in \"" + line + '"');
        const std::string name = line.substr(0, separator);

        Position pos;
        std::istringstream moves(line.substr(separator + 3));
        std::string token;
        while (true) {
            Entry& entry = entries_.try_emplace(pos.key(), Entry{{}, name}).first->second;
            entry.name = commonName(entry.name, name);
            if (!(moves >> token)) break;
            const bool playable = token.back() != '?';
            if (!playable) token.pop_back();

            const MoveList legal = legalMoves(pos);
            const Move* move = std::find_if(legal.begin(), legal.end(), [&](Move m) { return m.uci() == token; });
            if (move == legal.end()) throw std::invalid_argument("illegal move " + token + " in " + name);
            if (playable) entry.moves.push_back(*move);
            pos.makeMove(*move);
        }
    }
}

Move Book::pick(const Position& pos) {
    const auto found = entries_.find(pos.key());
    if (found == entries_.end() || found->second.moves.empty()) return Move();
    const std::vector<Move>& moves = found->second.moves;
    return moves[std::uniform_int_distribution<std::size_t>(0, moves.size() - 1)(random_)];
}

std::string Book::openingName(const Position& pos) const {
    const auto found = entries_.find(pos.key());
    return found == entries_.end() ? "" : found->second.name;
}
