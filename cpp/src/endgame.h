// How to finish a game once one side has only its king left.
//
// Checkmate with a rook can then be 16 moves away, much further than the search
// can see. The square tables think every position on the way is about as good as
// the last, so without a plan the winner just moves back and forth. The plan is
// the one that beginners learn: drive the king to the edge of the board, and
// bring your own king up to it.
#pragma once

#include <optional>

#include "position.h"

inline bool hasOnlyKing(const Position& pos, Color c) { return pos.pieces(c) == pos.pieces(c, KING); }

// The score for `winner` in centipawns, if the other side has only its king
// left. Empty when the usual evaluation knows better, because the way to win is
// to promote a pawn first.
std::optional<int> scoreAgainstBareKing(const Position& pos, Color winner);
