// The transposition table: results of earlier searches, looked up by position.
//
// The same position is reached through many different move orders. Remembering
// what a search found saves repeating it, and even a result that is too shallow
// to reuse still says which move to try first.
#pragma once

#include <bit>
#include <cstdint>
#include <vector>

#include "move.h"

// Alpha-beta often only proves a limit on the score rather than the score itself.
enum Bound : std::uint8_t {
    NO_BOUND,     // an unused entry
    EXACT,
    LOWER_BOUND,  // the real score is at least this
    UPPER_BOUND,  // the real score is at most this
};

struct TableEntry {
    std::uint64_t key = 0;
    std::int32_t score = 0;
    Move move;  // the best move found, if any
    std::int8_t depth = 0;
    Bound bound = NO_BOUND;
};
static_assert(sizeof(TableEntry) == 16);

class TranspositionTable {
public:
    explicit TranspositionTable(std::size_t megabytes) { resize(megabytes); }

    // Also empties the table.
    void resize(std::size_t megabytes) {
        // A power of two, so that the low bits of the key can be the index.
        entries_.assign(std::bit_floor(megabytes * 1024 * 1024 / sizeof(TableEntry)), TableEntry{});
    }
    void clear() { entries_.assign(entries_.size(), TableEntry{}); }

    // Returns nullptr if the position isn't stored.
    const TableEntry* find(std::uint64_t key) const {
        const TableEntry& entry = entries_[key & (entries_.size() - 1)];
        return entry.bound != NO_BOUND && entry.key == key ? &entry : nullptr;
    }

    // Replaces whatever was in the slot: the newest result is the most likely to be needed.
    void store(std::uint64_t key, int score, Move move, int depth, Bound bound) {
        TableEntry& entry = entries_[key & (entries_.size() - 1)];
        if (!move && entry.key == key) move = entry.move;  // an old best move beats none
        entry = {key, score, move, static_cast<std::int8_t>(depth), bound};
    }

private:
    std::vector<TableEntry> entries_;
};
