#include "movegen.h"

namespace {

// Kind bits for each promotion piece, queen first since it is nearly always best.
constexpr int QUEEN_BITS = QUEEN - KNIGHT;
constexpr int UNDERPROMOTION_BITS[3] = {ROOK - KNIGHT, BISHOP - KNIGHT, KNIGHT - KNIGHT};

void generatePawnMoves(const Position& pos, MoveList& moves, GenerateMode mode) {
    const Color us = pos.sideToMove();
    const int up = us == WHITE ? 8 : -8;
    const Bitboard startRank = us == WHITE ? RANK_2 : RANK_7;
    const Bitboard lastRank = us == WHITE ? RANK_8 : RANK_1;
    const Bitboard empty = ~pos.occupied(), enemies = pos.pieces(~us);

    Bitboard pawns = pos.pieces(us, PAWN);
    while (pawns) {
        const Square from = popLsb(pawns);
        const Bitboard fromBB = squareBB(from);

        const Square push = from + up;
        if (empty & squareBB(push)) {
            if (lastRank & squareBB(push)) {
                moves.add(Move(from, push, PROMOTION | QUEEN_BITS));
                if (mode == ALL_MOVES)
                    for (int bits : UNDERPROMOTION_BITS) moves.add(Move(from, push, PROMOTION | bits));
            } else if (mode == ALL_MOVES) {
                moves.add(Move(from, push, QUIET));
                if ((fromBB & startRank) && (empty & squareBB(push + up)))
                    moves.add(Move(from, push + up, DOUBLE_PUSH));
            }
        }

        Bitboard captures = PAWN_ATTACKS[us][from] & enemies;
        while (captures) {
            const Square to = popLsb(captures);
            if (lastRank & squareBB(to)) {
                moves.add(Move(from, to, PROMOTION_CAPTURE | QUEEN_BITS));
                for (int bits : UNDERPROMOTION_BITS) moves.add(Move(from, to, PROMOTION_CAPTURE | bits));
            } else {
                moves.add(Move(from, to, CAPTURE));
            }
        }

        const Square ep = pos.enPassantSquare();
        if (ep != NO_SQUARE && (PAWN_ATTACKS[us][from] & squareBB(ep))) moves.add(Move(from, ep, EN_PASSANT));
    }
}

void generateCastling(const Position& pos, MoveList& moves) {
    const Color us = pos.sideToMove(), them = ~us;
    const int kingside = us == WHITE ? WHITE_KINGSIDE : BLACK_KINGSIDE;
    const int queenside = us == WHITE ? WHITE_QUEENSIDE : BLACK_QUEENSIDE;
    if (!(pos.castlingRights() & (kingside | queenside)) || pos.inCheck()) return;

    // A right guarantees the king and rook are still on their home squares.
    // The king may not pass over an attacked square; its destination is
    // covered by the usual legality check after the move is made.
    const Square king = pos.kingSquare(us);
    const Bitboard occupied = pos.occupied();
    if (pos.castlingRights() & kingside) {
        const Bitboard between = squareBB(king + 1) | squareBB(king + 2);
        if (!(occupied & between) && !pos.isAttacked(king + 1, them))
            moves.add(Move(king, king + 2, KING_CASTLE));
    }
    if (pos.castlingRights() & queenside) {
        const Bitboard between = squareBB(king - 1) | squareBB(king - 2) | squareBB(king - 3);
        if (!(occupied & between) && !pos.isAttacked(king - 1, them))
            moves.add(Move(king, king - 2, QUEEN_CASTLE));
    }
}

Bitboard pieceAttacks(PieceType piece, Square s, Bitboard occupied) {
    switch (piece) {
        case KNIGHT: return KNIGHT_ATTACKS[s];
        case BISHOP: return bishopAttacks(s, occupied);
        case ROOK: return rookAttacks(s, occupied);
        case QUEEN: return queenAttacks(s, occupied);
        default: return KING_ATTACKS[s];
    }
}

}  // namespace

void generateMoves(const Position& pos, MoveList& moves, GenerateMode mode) {
    const Color us = pos.sideToMove();
    const Bitboard occupied = pos.occupied(), enemies = pos.pieces(~us);
    const Bitboard targets = mode == ALL_MOVES ? ~pos.pieces(us) : enemies;

    generatePawnMoves(pos, moves, mode);
    for (PieceType piece : {KNIGHT, BISHOP, ROOK, QUEEN, KING}) {
        Bitboard movers = pos.pieces(us, piece);
        while (movers) {
            const Square from = popLsb(movers);
            Bitboard destinations = pieceAttacks(piece, from, occupied) & targets;
            while (destinations) {
                const Square to = popLsb(destinations);
                moves.add(Move(from, to, enemies & squareBB(to) ? CAPTURE : QUIET));
            }
        }
    }
    if (mode == ALL_MOVES) generateCastling(pos, moves);
}

MoveList legalMoves(Position& pos) {
    MoveList all, legal;
    generateMoves(pos, all, ALL_MOVES);
    for (Move m : all) {
        pos.makeMove(m);
        if (pos.lastMoveWasLegal()) legal.add(m);
        pos.undoMove(m);
    }
    return legal;
}

std::uint64_t perft(Position& pos, int depth) {
    if (depth == 0) return 1;
    MoveList moves;
    generateMoves(pos, moves, ALL_MOVES);
    std::uint64_t nodes = 0;
    for (Move m : moves) {
        pos.makeMove(m);
        if (pos.lastMoveWasLegal()) nodes += perft(pos, depth - 1);
        pos.undoMove(m);
    }
    return nodes;
}
