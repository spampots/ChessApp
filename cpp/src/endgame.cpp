#include "endgame.h"

#include <algorithm>
#include <bit>
#include <cstdlib>

namespace {

constexpr Bitboard DARK_SQUARES = 0xAA55AA55AA55AA55ULL;  // a1 is dark

constexpr int EDGE_BONUS = 10;  // for each step the bare king is away from the center
constexpr int CLOSE_BONUS = 6;  // for each step the kings are closer together

// Steps from the four squares in the middle, along files and ranks: up to 6.
int distanceFromCenter(Square s) {
    return std::max(3 - fileOf(s), fileOf(s) - 4) + std::max(3 - rankOf(s), rankOf(s) - 4);
}

// 7 in the two corners of one color, and less further away from them.
int nearnessToCorner(Square s, bool darkCorners) {
    return std::abs(darkCorners ? 7 - fileOf(s) - rankOf(s) : fileOf(s) - rankOf(s));
}

int distance(Square a, Square b) {
    return std::abs(fileOf(a) - fileOf(b)) + std::abs(rankOf(a) - rankOf(b));
}

}  // namespace

std::optional<int> scoreAgainstBareKing(const Position& pos, Color winner) {
    const Bitboard bishops = pos.pieces(winner, BISHOP);
    const bool rookOrQueen = pos.pieces(winner, ROOK) | pos.pieces(winner, QUEEN);
    const bool bothBishops = (bishops & DARK_SQUARES) && (bishops & ~DARK_SQUARES);
    const bool bishopAndKnight = bishops && pos.pieces(winner, KNIGHT);
    if (!rookOrQueen && pos.pieces(winner, PAWN)) return {};
    if (!rookOrQueen && !bothBishops && !bishopAndKnight) return 0;  // nothing else can force mate

    const Square king = pos.kingSquare(~winner);
    int score = CLOSE_BONUS * (14 - distance(king, pos.kingSquare(winner)));
    // Bishop and knight can only mate in a corner that the bishop can attack.
    if (rookOrQueen || bothBishops)
        score += EDGE_BONUS * distanceFromCenter(king);
    else
        score += EDGE_BONUS * nearnessToCorner(king, bishops & DARK_SQUARES);
    for (PieceType piece : {KNIGHT, BISHOP, ROOK, QUEEN})
        score += EG_VALUE[piece] * std::popcount(pos.pieces(winner, piece));
    // Pawns are worth more as they advance, as in the usual evaluation. If they
    // weren't, taking the last enemy pawn could look like a loss.
    for (Bitboard pawns = pos.pieces(winner, PAWN); pawns;)
        score += std::abs(PIECE_SQUARE[winner][PAWN][popLsb(pawns)].eg);
    return score;
}
