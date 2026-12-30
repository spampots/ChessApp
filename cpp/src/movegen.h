#pragma once

#include <cstdint>

#include "position.h"

enum GenerateMode {
    ALL_MOVES,
    TACTICAL_MOVES,  // captures and queen promotions, for quiescence search
};

// Adds every move that follows the movement rules, without checking whether it
// leaves the king attacked (see Position::lastMoveWasLegal). Checking only the
// moves that get played is cheaper, since alpha-beta skips most of them.
void generateMoves(const Position& pos, MoveList& moves, GenerateMode mode);

// Only the fully legal moves. Slower: for the root, UCI input and tests.
MoveList legalMoves(Position& pos);

// Counts leaf positions to a fixed depth, to compare with published values.
std::uint64_t perft(Position& pos, int depth);
