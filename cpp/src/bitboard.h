// Bitboards: a 64-bit integer with one bit per square, so a whole set of
// squares can be combined or tested with a single instruction.
//
// Squares are numbered a1 = 0, b1 = 1, ... h1 = 7, a2 = 8, ... h8 = 63.
#pragma once

#include <bit>
#include <cstdint>

using Bitboard = std::uint64_t;
using Square = int;

constexpr Square NO_SQUARE = -1;

enum Color : int { WHITE, BLACK };
constexpr Color operator~(Color c) { return Color(c ^ 1); }

enum PieceType : int { PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, NO_PIECE };

constexpr Bitboard FILE_A = 0x0101010101010101ULL;
constexpr Bitboard FILE_H = FILE_A << 7;
constexpr Bitboard RANK_1 = 0xFFULL;
constexpr Bitboard RANK_2 = RANK_1 << 8;
constexpr Bitboard RANK_7 = RANK_1 << 48;
constexpr Bitboard RANK_8 = RANK_1 << 56;

constexpr Bitboard squareBB(Square s) { return 1ULL << s; }
constexpr int fileOf(Square s) { return s & 7; }
constexpr int rankOf(Square s) { return s >> 3; }

inline Square lsb(Bitboard b) { return std::countr_zero(b); }
inline Square popLsb(Bitboard& b) {
    Square s = lsb(b);
    b &= b - 1;
    return s;
}

// Fills the attack tables. Must run once before anything else in the engine.
void initBitboards();

extern Bitboard PAWN_ATTACKS[2][64];
extern Bitboard KNIGHT_ATTACKS[64];
extern Bitboard KING_ATTACKS[64];

// Magic bitboards. A rook or bishop's attacks depend only on which of the
// squares it could pass through (mask) are occupied. Multiplying those bits by
// a suitable "magic" number packs them into the top bits of the product, and
// that is used as an index into a table of precomputed attacks.
struct Magic {
    Bitboard mask = 0;
    Bitboard magic = 0;
    Bitboard* attacks = nullptr;
    int shift = 0;

    Bitboard lookup(Bitboard occupied) const {
        return attacks[((occupied & mask) * magic) >> shift];
    }
};

extern Magic ROOK_MAGICS[64];
extern Magic BISHOP_MAGICS[64];

inline Bitboard rookAttacks(Square s, Bitboard occupied) { return ROOK_MAGICS[s].lookup(occupied); }
inline Bitboard bishopAttacks(Square s, Bitboard occupied) { return BISHOP_MAGICS[s].lookup(occupied); }
inline Bitboard queenAttacks(Square s, Bitboard occupied) {
    return rookAttacks(s, occupied) | bishopAttacks(s, occupied);
}
