// The opening book: which moves to play in well-known opening positions.
#pragma once

#include <cstdint>
#include <random>
#include <string>
#include <unordered_map>
#include <vector>

#include "position.h"

// The contents of openings.txt, built in by CMake (see openings.cpp.in).
extern const char* const OPENINGS_TEXT;

class Book {
public:
    // Each line of the text is "name = move move ...". A move ending in "?" is
    // one to know the replies to, but never to play. Throws
    // std::invalid_argument if a line is malformed or has an illegal move.
    explicit Book(const std::string& text);

    // A random book move, or no move if the position isn't in the book.
    // Openings with more lines are more likely to be picked.
    Move pick(const Position& pos);

    // The opening the position with this key belongs to, or "" if it's unknown or could
    // still become several different ones.
    std::string openingName(std::uint64_t key) const;

private:
    struct Entry {
        std::vector<Move> moves;  // one for each line that continues from here
        std::string name;
    };

    // Positions rather than move orders, so transpositions are found too.
    std::unordered_map<std::uint64_t, Entry> entries_;
    std::mt19937 random_{std::random_device{}()};
};
