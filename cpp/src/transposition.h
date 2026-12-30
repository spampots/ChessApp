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
    std::int8_t depth = 0;  // 0 for results of the quiescence search
    Bound bound : 2 = NO_BOUND;
    std::uint8_t age : 6 = 0;  // which search stored it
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
    void newSearch() { age_ = (age_ + 1) % 64; }

    // Returns nullptr if the position isn't stored.
    const TableEntry* find(std::uint64_t key) const {
        const TableEntry& entry = entries_[key & (entries_.size() - 1)];
        return entry.bound != NO_BOUND && entry.key == key ? &entry : nullptr;
    }

    // Usually replaces whatever was in the slot, because new results are the most
    // likely to be needed. But a much deeper result from this search took far
    // more work, so it stays.
    void store(std::uint64_t key, int score, Move move, int depth, Bound bound) {
        TableEntry& entry = entries_[key & (entries_.size() - 1)];
        if (entry.bound != NO_BOUND && entry.age == age_ && depth + 3 < entry.depth) return;
        if (!move && entry.key == key) move = entry.move;  // an old best move beats none
        entry = {key, score, move, static_cast<std::int8_t>(depth), bound, age_};
    }

private:
    std::vector<TableEntry> entries_;
    std::uint8_t age_ = 0;
};
