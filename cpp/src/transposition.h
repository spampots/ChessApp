// The transposition table: results of earlier searches, looked up by position.
//
// The same position is reached through many different move orders. Remembering
// what a search found saves repeating it, and even a result that is too shallow
// to reuse still says which move to try first.
//
// All search threads share one table, without locks. That is how they help each
// other: what one has worked out, the others don't have to.
#pragma once

#include <atomic>
#include <bit>
#include <cstdint>
#include <optional>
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
    std::int32_t score = 0;
    Move move;  // the best move found, if any
    std::int8_t depth = 0;  // 0 for results of the quiescence search
    Bound bound : 2 = NO_BOUND;
    std::uint8_t age : 6 = 0;  // which search stored it
};
static_assert(sizeof(TableEntry) == 8);  // so that it can be read and written in one step

class TranspositionTable {
public:
    explicit TranspositionTable(std::size_t megabytes) { resize(megabytes); }

    // Also empties the table.
    void resize(std::size_t megabytes) {
        // A power of two, so that the low bits of the key can be the index.
        slots_ = std::vector<Slot>();  // free the old table before making the new one
        slots_ = std::vector<Slot>(std::bit_floor(megabytes * 1024 * 1024 / sizeof(Slot)));
    }
    void clear() {
        for (Slot& slot : slots_) {
            slot.check.store(0, std::memory_order_relaxed);
            slot.data.store(0, std::memory_order_relaxed);
        }
    }
    // Call before the threads start.
    void newSearch() { age_ = (age_ + 1) % 64; }

    // Returns nothing if the position isn't stored.
    std::optional<TableEntry> find(std::uint64_t key) const {
        const Slot& slot = slots_[key & (slots_.size() - 1)];
        const std::uint64_t data = slot.data.load(std::memory_order_relaxed);
        const TableEntry entry = std::bit_cast<TableEntry>(data);
        if (entry.bound == NO_BOUND || (slot.check.load(std::memory_order_relaxed) ^ data) != key) return {};
        return entry;
    }

    // Usually replaces whatever was in the slot, because new results are the most
    // likely to be needed. But a much deeper result from this search took far
    // more work, so it stays.
    void store(std::uint64_t key, int score, Move move, int depth, Bound bound) {
        Slot& slot = slots_[key & (slots_.size() - 1)];
        const std::uint64_t oldData = slot.data.load(std::memory_order_relaxed);
        const TableEntry old = std::bit_cast<TableEntry>(oldData);
        if (old.bound != NO_BOUND && old.age == age_ && depth + 3 < old.depth) return;
        // An old best move beats none.
        if (!move && (slot.check.load(std::memory_order_relaxed) ^ oldData) == key) move = old.move;

        const auto data =
            std::bit_cast<std::uint64_t>(TableEntry{score, move, static_cast<std::int8_t>(depth), bound, age_});
        slot.data.store(data, std::memory_order_relaxed);
        slot.check.store(key ^ data, std::memory_order_relaxed);
    }

private:
    // Two threads can write the same slot at once and leave halves of different
    // entries. The key is stored mixed with the data, so that it only comes out
    // right if both halves belong together.
    struct Slot {
        std::atomic<std::uint64_t> check{0};  // key ^ data
        std::atomic<std::uint64_t> data{0};   // a TableEntry
    };
    std::vector<Slot> slots_;
    std::uint8_t age_ = 0;
};
