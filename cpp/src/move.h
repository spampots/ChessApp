// A move packed into 16 bits: from square, to square, and a 4-bit kind.
#pragma once

#include <cstdint>
#include <string>

#include "bitboard.h"

// Bit 2 (value 4) marks captures and bit 3 (value 8) marks promotions. The low
// two bits of a promotion pick the piece: knight, bishop, rook or queen.
enum MoveKind : int {
    QUIET = 0,
    DOUBLE_PUSH = 1,
    KING_CASTLE = 2,
    QUEEN_CASTLE = 3,
    CAPTURE = 4,
    EN_PASSANT = 5,
    PROMOTION = 8,
    PROMOTION_CAPTURE = PROMOTION | CAPTURE,
};

class Move {
public:
    constexpr Move() = default;
    constexpr Move(Square from, Square to, int kind)
        : data_(static_cast<std::uint16_t>(from | (to << 6) | (kind << 12))) {}

    constexpr Square from() const { return data_ & 63; }
    constexpr Square to() const { return (data_ >> 6) & 63; }
    constexpr int kind() const { return data_ >> 12; }

    constexpr bool isCapture() const { return kind() & CAPTURE; }
    constexpr bool isPromotion() const { return kind() & PROMOTION; }
    constexpr bool isEnPassant() const { return kind() == EN_PASSANT; }
    constexpr PieceType promotionPiece() const { return PieceType(KNIGHT + (kind() & 3)); }

    // False for a default-constructed move, which stands for "no move".
    constexpr explicit operator bool() const { return data_ != 0; }
    constexpr bool operator==(const Move&) const = default;

    // UCI notation, e.g. "e2e4" or "e7e8q".
    std::string uci() const {
        std::string text;
        for (Square s : {from(), to()}) {
            text += static_cast<char>('a' + fileOf(s));
            text += static_cast<char>('1' + rankOf(s));
        }
        if (isPromotion()) text += "nbrq"[kind() & 3];
        return text;
    }

private:
    std::uint16_t data_ = 0;
};

// A fixed-size list, so generating moves never allocates memory. No legal
// chess position has more than 218 moves.
class MoveList {
public:
    void add(Move m) { moves_[size_++] = m; }
    int size() const { return size_; }
    Move& operator[](int i) { return moves_[i]; }
    Move operator[](int i) const { return moves_[i]; }
    const Move* begin() const { return moves_; }
    const Move* end() const { return moves_ + size_; }

private:
    Move moves_[256];
    int size_ = 0;
};
