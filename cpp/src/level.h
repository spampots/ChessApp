// Difficulty levels, for opponents weaker than the full engine.
//
// Each level searches a fixed number of positions rather than for a fixed time,
// so that it plays equally well on a phone and on a fast computer. The lower
// levels also choose at random among the best few moves. Seeing less far is not
// enough to play like a beginner: even a very short search never misses a
// simple capture. Those levels need more positions, because they are shared
// between all the moves to choose from.
//
// The ratings are in RESULTS.md. Measure them again after changing a level or
// the search.
#pragma once

#include <cstdint>
#include <random>
#include <vector>

#include "search.h"

struct Level {
    std::uint64_t nodes;
    // How much worse a move may be and still be likely to be chosen, in
    // centipawns. A move this much worse than the best is chosen about a third
    // as often. 0 always plays the best move.
    int carelessness;
};

constexpr Level LEVELS[] = {
    {600, 60},
    {6'000, 30},
    {15'000, 10},
    {5'000, 0},
    {50'000, 0},
};
constexpr int LEVEL_COUNT = static_cast<int>(std::size(LEVELS));
constexpr int LEVEL_CHOICES = 10;  // how many moves a careless level chooses from

// `lines` are the best moves with their scores, best first, and at least one.
Move chooseCarelessly(const std::vector<SearchInfo>& lines, int carelessness, std::mt19937& random);
