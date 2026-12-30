// The board: piece bitboards, side to move, castling and en passant state,
// plus making and undoing moves.
#pragma once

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

    Bitboard pieces(Color c) const { return byColor_[c]; }
    Bitboard pieces(Color c, PieceType p) const { return byColor_[c] & byType_[p]; }
    Bitboard occupied() const { return byColor_[WHITE] | byColor_[BLACK]; }
    PieceType pieceOn(Square s) const { return board_[s]; }
    Square kingSquare(Color c) const { return lsb(pieces(c, KING)); }

    bool isAttacked(Square s, Color by) const;
    bool inCheck() const { return isAttacked(kingSquare(side_), ~side_); }

    // Moves come from generateMoves(), which doesn't check for leaving the
    // king attacked. After makeMove(), lastMoveWasLegal() says whether it did;
    // if not, undo the move and skip it.
    void makeMove(Move m);
    void undoMove(Move m);
    bool lastMoveWasLegal() const { return !isAttacked(kingSquare(~side_), side_); }

    // Centipawns from White's point of view.
    int evaluate() const;

private:
    struct State {
        int castling = 0;
        Square enPassant = NO_SQUARE;
        int halfmoveClock = 0;
        PieceType captured = NO_PIECE;  // by the move that led here
    };

    void placePiece(Color c, PieceType p, Square s);
    void removePiece(Color c, PieceType p, Square s);
    void validate() const;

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
