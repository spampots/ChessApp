#include "bitboard.h"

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

// The magic number of each square. Found by trying random ones until no two arrangements of
// blockers that leave different squares to attack ended up in the same slot of the table.
// That takes a second in a browser, so the engine doesn't repeat it whenever it starts.
constexpr Bitboard ROOK_NUMBERS[64] = {
    0x1080004002988060, 0x0200108042010020, 0x1080200010000880, 0x250008C500203000,
    0x0100030004080010, 0x8100010008040002, 0x0180028001000200, 0x4080082880004100,
    0x0080800020904000, 0x2203804006200080, 0x0002801000802000, 0x0400800800100080,
    0xA802000A00041020, 0x0400808002000400, 0x0415000481000200, 0x1004800841800700,
    0x0080014000402000, 0x100140C010002000, 0x0004410013002000, 0x0400828050000800,
    0x02C0808004000802, 0x0204008080020004, 0x0100040010014208, 0x0000020000804104,
    0x200A00C200230580, 0x2041020200408021, 0x0000200880100080, 0x0000104200220008,
    0x000200060008A010, 0x084E000200100804, 0x24A1004100840200, 0x8080010200008044,
    0x802240008180002B, 0x0884401004402000, 0x0104224182001200, 0x0A02801002800800,
    0x0080800800800400, 0x080A008002800400, 0x00C0304104000268, 0x0408800060800100,
    0x02C0204000908000, 0x0000500020004001, 0xA148200104410010, 0x0001029002A10008,
    0x0004000802028080, 0x5004040002008080, 0x004A810002008080, 0x8000040080420001,
    0x4105082052028200, 0x1011004000208900, 0x0088200010410100, 0x1201002010000900,
    0x0020080004008080, 0x0841204010040801, 0x9440182201901400, 0x8400044520840200,
    0x0008420110208302, 0x000221C000508105, 0x800020100A004082, 0x1800082010000501,
    0x8061000402100801, 0x012A005001048802, 0x0100011802300094, 0x1210042410428102,
};
constexpr Bitboard BISHOP_NUMBERS[64] = {
    0x4088220414420200, 0x08080A0806490802, 0x0048B18405800180, 0x0004041080100015,
    0x0101104084044000, 0x0440901008000080, 0x6160880402210000, 0x0000120801088800,
    0x01000808080CCC00, 0x0401B02E28D10600, 0x0006140B26020008, 0x0900082044421008,
    0x8846840420001010, 0x0082008820081020, 0x0402A05410145000, 0x0000004C00880884,
    0x0408100610044800, 0x0011200210021080, 0x0040860401061100, 0x8018020382084000,
    0x888A003412024002, 0x0001008200420201, 0x0000911042101009, 0xA8A0300082011040,
    0x0004100043100102, 0xCB48020460240112, 0x00A0822090040010, 0x0002008488008002,
    0x2018840008802000, 0x0108002406020100, 0x004400816C00A400, 0x018401C0128200C8,
    0x8601041180202082, 0x8004300400220440, 0x4002011002011040, 0x00805008200C0400,
    0x0404200220920080, 0x0220240902002082, 0x10120802004A4248, 0x28020640408A1201,
    0x2004042144108800, 0x0000440209082000, 0x0014620030001A00, 0x0900102124088800,
    0x2500010214000201, 0x4601020809421200, 0x0150018114002100, 0x009004008C200080,
    0x0200410410404000, 0x40002C0104900000, 0x104800210808041C, 0x2840032220982048,
    0x50C0010410540100, 0x0000122001010000, 0x824204042C004000, 0x02100A0224043080,
    0x0004402208024043, 0x0008020114010400, 0x180001002084100C, 0x0200002005040900,
    0x0201100111320202, 0x0808800882086200, 0x04124808A8080240, 0x0084100401062208,
};

// Fills in the attacks for every square and every arrangement of blockers.
void initMagics(const Step (&steps)[4], const Bitboard (&numbers)[64], Magic (&magics)[64], Bitboard* table) {
    for (Square s = 0; s < 64; ++s) {
        // A piece on the edge of the board never blocks anything beyond it.
        Bitboard ownRank = RANK_1 << (8 * rankOf(s)), ownFile = FILE_A << fileOf(s);
        Bitboard edges = ((RANK_1 | RANK_8) & ~ownRank) | ((FILE_A | FILE_H) & ~ownFile);

        Magic& m = magics[s];
        m.mask = slidingAttacks(s, 0, steps) & ~edges;
        m.magic = numbers[s];
        m.shift = 64 - std::popcount(m.mask);
        m.attacks = table;
        table += 1ULL << std::popcount(m.mask);

        // Goes through every subset of the mask (the carry-rippler trick).
        Bitboard subset = 0;
        do {
            m.attacks[(subset * m.magic) >> m.shift] = slidingAttacks(s, subset, steps);
            subset = (subset - m.mask) & m.mask;
        } while (subset);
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
    initMagics(ROOK_STEPS, ROOK_NUMBERS, ROOK_MAGICS, rookTable);
    initMagics(BISHOP_STEPS, BISHOP_NUMBERS, BISHOP_MAGICS, bishopTable);
}
