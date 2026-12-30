#include "bitboard.h"

#include <random>

Bitboard PAWN_ATTACKS[2][64];
Bitboard KNIGHT_ATTACKS[64];
Bitboard KING_ATTACKS[64];
Magic ROOK_MAGICS[64];
Magic BISHOP_MAGICS[64];

namespace {

// Every (square, blocker arrangement) pair, summed over the 64 squares.
Bitboard rookTable[102400];
Bitboard bishopTable[5248];

struct Step {
    int file, rank;
};

constexpr Step ROOK_STEPS[4] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
constexpr Step BISHOP_STEPS[4] = {{1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
constexpr Step KNIGHT_STEPS[8] = {{1, 2}, {2, 1}, {2, -1}, {1, -2}, {-1, -2}, {-2, -1}, {-2, 1}, {-1, 2}};
constexpr Step KING_STEPS[8] = {{1, 0}, {1, 1}, {0, 1}, {-1, 1}, {-1, 0}, {-1, -1}, {0, -1}, {1, -1}};

bool onBoard(int file, int rank) { return file >= 0 && file < 8 && rank >= 0 && rank < 8; }

// The square one step away, or an empty bitboard if that is off the board.
Bitboard stepFrom(Square s, Step step) {
    int file = fileOf(s) + step.file, rank = rankOf(s) + step.rank;
    return onBoard(file, rank) ? squareBB(rank * 8 + file) : 0;
}

// Walks each ray until it hits a piece. Slow, so only used to build the tables.
Bitboard slidingAttacks(Square s, Bitboard occupied, const Step (&steps)[4]) {
    Bitboard attacks = 0;
    for (Step step : steps) {
        int file = fileOf(s) + step.file, rank = rankOf(s) + step.rank;
        while (onBoard(file, rank)) {
            Bitboard square = squareBB(rank * 8 + file);
            attacks |= square;
            if (occupied & square) break;
            file += step.file;
            rank += step.rank;
        }
    }
    return attacks;
}

// Finds a magic for each square by trying random numbers until one maps every
// blocker arrangement to a slot without two different attack sets colliding.
void initMagics(const Step (&steps)[4], Magic (&magics)[64], Bitboard* table) {
    std::mt19937_64 rng(20261230);  // fixed seed: every run finds the same magics
    static Bitboard occupancy[4096], reference[4096];
    int lastUsed[4096] = {};  // which attempt last wrote each slot, so it needn't be cleared
    int attempt = 0;

    for (Square s = 0; s < 64; ++s) {
        // A piece on the edge of the board never blocks anything beyond it.
        Bitboard ownRank = RANK_1 << (8 * rankOf(s)), ownFile = FILE_A << fileOf(s);
        Bitboard edges = ((RANK_1 | RANK_8) & ~ownRank) | ((FILE_A | FILE_H) & ~ownFile);

        Magic& m = magics[s];
        m.mask = slidingAttacks(s, 0, steps) & ~edges;
        m.shift = 64 - std::popcount(m.mask);
        m.attacks = table;

        // Enumerate every subset of the mask (the carry-rippler trick).
        int size = 0;
        Bitboard subset = 0;
        do {
            occupancy[size] = subset;
            reference[size] = slidingAttacks(s, subset, steps);
            ++size;
            subset = (subset - m.mask) & m.mask;
        } while (subset);
        table += size;

        for (bool found = false; !found;) {
            // Magics with few bits set work far more often.
            m.magic = rng() & rng() & rng();
            if (std::popcount((m.magic * m.mask) >> 56) < 6) continue;

            ++attempt;
            found = true;
            for (int i = 0; i < size && found; ++i) {
                auto slot = (occupancy[i] * m.magic) >> m.shift;
                if (lastUsed[slot] < attempt) {
                    lastUsed[slot] = attempt;
                    m.attacks[slot] = reference[i];
                } else if (m.attacks[slot] != reference[i]) {
                    found = false;
                }
            }
        }
    }
}

}  // namespace

void initBitboards() {
    for (Square s = 0; s < 64; ++s) {
        PAWN_ATTACKS[WHITE][s] = stepFrom(s, {-1, 1}) | stepFrom(s, {1, 1});
        PAWN_ATTACKS[BLACK][s] = stepFrom(s, {-1, -1}) | stepFrom(s, {1, -1});
        KNIGHT_ATTACKS[s] = KING_ATTACKS[s] = 0;
        for (Step step : KNIGHT_STEPS) KNIGHT_ATTACKS[s] |= stepFrom(s, step);
        for (Step step : KING_STEPS) KING_ATTACKS[s] |= stepFrom(s, step);
    }
    initMagics(ROOK_STEPS, ROOK_MAGICS, rookTable);
    initMagics(BISHOP_STEPS, BISHOP_MAGICS, bishopTable);
}
