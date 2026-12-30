// The board: piece bitboards, side to move, castling and en passant state,
// plus making and undoing moves.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "bitboard.h"
#include "evaluation.h"
#include "move.h"

enum CastlingRight : int {
    WHITE_KINGSIDE = 1,
    WHITE_QUEENSIDE = 2,
    BLACK_KINGSIDE = 4,
    BLACK_QUEENSIDE = 8,
};

class Position {
public:
    static constexpr const char* START_FEN =
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

    // Throws std::invalid_argument if the FEN is malformed or the position is
    // one the engine can't search safely (e.g. a missing king).
    explicit Position(const std::string& fen = START_FEN);
    std::string fen() const;

    Color sideToMove() const { return side_; }
    int castlingRights() const { return state_.castling; }
    Square enPassantSquare() const { return state_.enPassant; }
    int halfmoveClock() const { return state_.halfmoveClock; }

    // A 64-bit fingerprint of everything that counts as "the same position" for
    // repetition: pieces, side to move, castling rights and possible en passant.
    std::uint64_t key() const { return state_.key; }

    // Whether to score this position as a draw by repetition, `ply` moves into a search.
    bool isRepetition(int ply) const;

    Bitboard pieces(Color c) const { return byColor_[c]; }
    Bitboard pieces(Color c, PieceType p) const { return byColor_[c] & byType_[p]; }
    Bitboard occupied() const { return byColor_[WHITE] | byColor_[BLACK]; }
    PieceType pieceOn(Square s) const { return board_[s]; }
    bool hasPieces(Color c) const { return pieces(c) & ~(byType_[PAWN] | byType_[KING]); }
    Square kingSquare(Color c) const { return lsb(pieces(c, KING)); }

    bool isAttacked(Square s, Color by) const;
    bool inCheck() const { return isAttacked(kingSquare(side_), ~side_); }

    // Moves come from generateMoves(), which doesn't check for leaving the
    // king attacked. After makeMove(), lastMoveWasLegal() says whether it did;
    // if not, undo the move and skip it.
    void makeMove(Move m);
    void undoMove(Move m);
    bool lastMoveWasLegal() const { return !isAttacked(kingSquare(~side_), side_); }

    // Passes the turn without moving. Not legal in chess, but useful in search.
    void makeNullMove();
    void undoNullMove();

    // Centipawns from White's point of view.
    int evaluate() const;

private:
    struct State {
        int castling = 0;
        Square enPassant = NO_SQUARE;
        int halfmoveClock = 0;
        PieceType captured = NO_PIECE;  // by the move that led here
        std::uint64_t key = 0;
    };

    void placePiece(Color c, PieceType p, Square s);
    void removePiece(Color c, PieceType p, Square s);
    void validate() const;
    std::uint64_t enPassantKey() const;

    Bitboard byType_[6] = {};
    Bitboard byColor_[2] = {};
    PieceType board_[64];
    Color side_ = WHITE;
    State state_;
    int fullmoveNumber_ = 1;
    std::vector<State> history_;

    // Running evaluation totals, updated whenever a piece moves.
    Score score_;
    int phase_ = 0;
};
