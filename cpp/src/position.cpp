#include "position.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <sstream>
#include <stdexcept>

namespace {

constexpr const char* PIECE_LETTERS = "pnbrqk";

enum : Square { A1 = 0, C1 = 2, D1 = 3, E1 = 4, F1 = 5, G1 = 6, H1 = 7, A8 = 56, E8 = 60, H8 = 63 };

// Castling rights that survive a move touching each square: moving the king or
// a rook, or capturing a rook on its home square, clears the matching rights.
constexpr auto RIGHTS_KEPT = [] {
    std::array<int, 64> kept{};
    kept.fill(15);
    kept[E1] = 15 & ~(WHITE_KINGSIDE | WHITE_QUEENSIDE);
    kept[E8] = 15 & ~(BLACK_KINGSIDE | BLACK_QUEENSIDE);
    kept[H1] = 15 & ~WHITE_KINGSIDE;
    kept[A1] = 15 & ~WHITE_QUEENSIDE;
    kept[H8] = 15 & ~BLACK_KINGSIDE;
    kept[A8] = 15 & ~BLACK_QUEENSIDE;
    return kept;
}();

// Zobrist hashing: a random number for each piece on each square and for each
// other detail. A position's key is all of its numbers combined with XOR, so a
// move only has to XOR in the few that changed.
struct ZobristKeys {
    std::uint64_t piece[2][6][64], castling[16], enPassantFile[8], blackToMove;
};
constexpr ZobristKeys KEYS = [] {
    std::uint64_t seed = 2026;
    auto next = [&seed] {  // the SplitMix64 generator
        std::uint64_t z = (seed += 0x9E3779B97F4A7C15ULL);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        return z ^ (z >> 31);
    };
    ZobristKeys keys{};
    for (auto& color : keys.piece)
        for (auto& piece : color)
            for (auto& key : piece) key = next();
    for (auto& key : keys.castling) key = next();
    for (auto& key : keys.enPassantFile) key = next();
    keys.blackToMove = next();
    return keys;
}();

[[noreturn]] void badFen(const std::string& why) { throw std::invalid_argument(why); }

// The rook's move when the king castles, given the king's destination.
struct RookMove {
    Square from, to;
};
RookMove castlingRook(Move m) {
    return m.kind() == KING_CASTLE ? RookMove{m.to() + 1, m.to() - 1} : RookMove{m.to() - 2, m.to() + 1};
}

}  // namespace

void Position::placePiece(Color c, PieceType p, Square s) {
    byColor_[c] |= squareBB(s);
    byType_[p] |= squareBB(s);
    board_[s] = p;
    score_.mg += PIECE_SQUARE[c][p][s].mg;
    score_.eg += PIECE_SQUARE[c][p][s].eg;
    phase_ += PHASE_WEIGHT[p];
    state_.key ^= KEYS.piece[c][p][s];
}

void Position::removePiece(Color c, PieceType p, Square s) {
    byColor_[c] ^= squareBB(s);
    byType_[p] ^= squareBB(s);
    board_[s] = NO_PIECE;
    score_.mg -= PIECE_SQUARE[c][p][s].mg;
    score_.eg -= PIECE_SQUARE[c][p][s].eg;
    phase_ -= PHASE_WEIGHT[p];
    state_.key ^= KEYS.piece[c][p][s];
}

// The en passant square only makes a position different if a pawn could capture there.
std::uint64_t Position::enPassantKey() const {
    const Square s = state_.enPassant;
    if (s == NO_SQUARE || !(PAWN_ATTACKS[~side_][s] & pieces(side_, PAWN))) return 0;
    return KEYS.enPassantFile[fileOf(s)];
}

Position::Position(const std::string& fen) {
    std::fill(std::begin(board_), std::end(board_), NO_PIECE);
    history_.reserve(512);

    std::istringstream in(fen);
    std::string placement, side, castling = "-", enPassant = "-";
    if (!(in >> placement >> side)) badFen("expected at least a board and a side to move");
    in >> castling >> enPassant;
    if (!(in >> state_.halfmoveClock)) state_.halfmoveClock = 0;
    if (!(in >> fullmoveNumber_)) fullmoveNumber_ = 1;

    int file = 0, rank = 7;
    for (char ch : placement) {
        if (ch == '/') {
            if (file != 8 || rank == 0) badFen("each of the 8 ranks must have 8 squares");
            file = 0;
            --rank;
        } else if (ch >= '1' && ch <= '8') {
            file += ch - '0';
        } else {
            std::size_t piece = std::string(PIECE_LETTERS).find(static_cast<char>(std::tolower(ch)));
            if (piece == std::string::npos) badFen(std::string("unknown piece '") + ch + "'");
            if (file > 7) badFen("a rank has more than 8 squares");
            placePiece(std::isupper(ch) ? WHITE : BLACK, PieceType(piece), rank * 8 + file);
            ++file;
        }
        if (file > 8) badFen("a rank has more than 8 squares");
    }
    if (rank != 0 || file != 8) badFen("each of the 8 ranks must have 8 squares");

    if (side != "w" && side != "b") badFen("side to move must be 'w' or 'b'");
    side_ = side == "w" ? WHITE : BLACK;

    // Ignore a castling right if the king or rook isn't on its home square:
    // making that castling move would corrupt the board.
    auto grant = [&](char letter, CastlingRight right, Color c, Square king, Square rook) {
        if (castling.find(letter) != std::string::npos && (pieces(c, KING) & squareBB(king)) &&
            (pieces(c, ROOK) & squareBB(rook)))
            state_.castling |= right;
    };
    grant('K', WHITE_KINGSIDE, WHITE, E1, H1);
    grant('Q', WHITE_QUEENSIDE, WHITE, E1, A1);
    grant('k', BLACK_KINGSIDE, BLACK, E8, H8);
    grant('q', BLACK_QUEENSIDE, BLACK, E8, A8);

    // Likewise, only accept an en passant square just behind an enemy pawn.
    if (enPassant.size() == 2 && enPassant[0] >= 'a' && enPassant[0] <= 'h' &&
        enPassant[1] == (side_ == WHITE ? '6' : '3')) {
        Square s = (enPassant[1] - '1') * 8 + (enPassant[0] - 'a');
        Square pawn = side_ == WHITE ? s - 8 : s + 8;
        if ((pieces(~side_, PAWN) & squareBB(pawn)) && !(occupied() & squareBB(s))) state_.enPassant = s;
    }

    validate();
    state_.key ^= KEYS.castling[state_.castling] ^ enPassantKey();
    if (side_ == BLACK) state_.key ^= KEYS.blackToMove;
}

void Position::validate() const {
    if (std::popcount(pieces(WHITE, KING)) != 1 || std::popcount(pieces(BLACK, KING)) != 1)
        badFen("each side needs exactly one king");
    // Every piece beyond the starting set must be a promoted pawn. Besides being
    // a rule of chess, this keeps any position's moves within MoveList's size.
    for (Color c : {WHITE, BLACK}) {
        auto count = [&](PieceType p) { return std::popcount(pieces(c, p)); };
        int promoted = std::max(0, count(KNIGHT) - 2) + std::max(0, count(BISHOP) - 2) +
                       std::max(0, count(ROOK) - 2) + std::max(0, count(QUEEN) - 1);
        if (count(PAWN) + promoted > 8) badFen("a side has more pieces than a game can produce");
    }
    if (byType_[PAWN] & (RANK_1 | RANK_8)) badFen("pawns can't be on the first or last rank");
    if (isAttacked(kingSquare(~side_), side_)) badFen("the side not to move is in check");
}

std::string Position::fen() const {
    std::ostringstream out;
    for (int rank = 7; rank >= 0; --rank) {
        int empty = 0;
        for (int file = 0; file < 8; ++file) {
            Square s = rank * 8 + file;
            if (board_[s] == NO_PIECE) {
                ++empty;
                continue;
            }
            if (empty) out << empty;
            empty = 0;
            char letter = PIECE_LETTERS[board_[s]];
            out << (byColor_[WHITE] & squareBB(s) ? static_cast<char>(std::toupper(letter)) : letter);
        }
        if (empty) out << empty;
        if (rank) out << '/';
    }
    out << (side_ == WHITE ? " w " : " b ");
    if (state_.castling & WHITE_KINGSIDE) out << 'K';
    if (state_.castling & WHITE_QUEENSIDE) out << 'Q';
    if (state_.castling & BLACK_KINGSIDE) out << 'k';
    if (state_.castling & BLACK_QUEENSIDE) out << 'q';
    if (!state_.castling) out << '-';
    out << ' ';
    if (state_.enPassant == NO_SQUARE)
        out << '-';
    else
        out << static_cast<char>('a' + fileOf(state_.enPassant)) << rankOf(state_.enPassant) + 1;
    out << ' ' << state_.halfmoveClock << ' ' << fullmoveNumber_;
    return out.str();
}

bool Position::isAttacked(Square s, Color by) const {
    // Look outward from the square: a knight here would hit any enemy knight
    // that attacks it, and the same goes for every other piece. For pawns,
    // use the opposite color's attacks, since pawn attacks have a direction.
    if (PAWN_ATTACKS[~by][s] & pieces(by, PAWN)) return true;
    if (KNIGHT_ATTACKS[s] & pieces(by, KNIGHT)) return true;
    if (KING_ATTACKS[s] & pieces(by, KING)) return true;
    Bitboard queens = pieces(by, QUEEN);
    return (bishopAttacks(s, occupied()) & (pieces(by, BISHOP) | queens)) ||
           (rookAttacks(s, occupied()) & (pieces(by, ROOK) | queens));
}

void Position::makeMove(Move m) {
    const Color us = side_, them = ~us;
    const Square from = m.from(), to = m.to();
    const PieceType piece = board_[from];
    const int up = us == WHITE ? 8 : -8;

    history_.push_back(state_);
    state_.key ^= enPassantKey() ^ KEYS.castling[state_.castling];
    state_.captured = NO_PIECE;
    state_.enPassant = NO_SQUARE;
    ++state_.halfmoveClock;

    if (m.isCapture()) {
        Square captureSquare = m.isEnPassant() ? to - up : to;
        state_.captured = board_[captureSquare];
        removePiece(them, state_.captured, captureSquare);
        state_.halfmoveClock = 0;
    }

    removePiece(us, piece, from);
    placePiece(us, m.isPromotion() ? m.promotionPiece() : piece, to);

    if (piece == PAWN) {
        state_.halfmoveClock = 0;
        if (m.kind() == DOUBLE_PUSH) state_.enPassant = from + up;
    } else if (m.kind() == KING_CASTLE || m.kind() == QUEEN_CASTLE) {
        RookMove rook = castlingRook(m);
        removePiece(us, ROOK, rook.from);
        placePiece(us, ROOK, rook.to);
    }

    state_.castling &= RIGHTS_KEPT[from] & RIGHTS_KEPT[to];
    if (us == BLACK) ++fullmoveNumber_;
    side_ = them;
    state_.key ^= enPassantKey() ^ KEYS.castling[state_.castling] ^ KEYS.blackToMove;
}

void Position::undoMove(Move m) {
    const Color us = ~side_, them = side_;
    const Square from = m.from(), to = m.to();
    const int up = us == WHITE ? 8 : -8;

    side_ = us;
    if (us == BLACK) --fullmoveNumber_;

    if (m.kind() == KING_CASTLE || m.kind() == QUEEN_CASTLE) {
        RookMove rook = castlingRook(m);
        removePiece(us, ROOK, rook.to);
        placePiece(us, ROOK, rook.from);
    }

    PieceType piece = board_[to];
    removePiece(us, piece, to);
    placePiece(us, m.isPromotion() ? PAWN : piece, from);

    if (m.isCapture()) placePiece(them, state_.captured, m.isEnPassant() ? to - up : to);

    state_ = history_.back();
    history_.pop_back();
}

void Position::makeNullMove() {
    history_.push_back(state_);
    state_.key ^= enPassantKey() ^ KEYS.blackToMove;
    state_.enPassant = NO_SQUARE;
    state_.captured = NO_PIECE;
    state_.halfmoveClock = 0;  // positions before the pass can't be repeated after it
    side_ = ~side_;
}

void Position::undoNullMove() {
    side_ = ~side_;
    state_ = history_.back();
    history_.pop_back();
}

bool Position::isRepetition(int ply) const {
    // Captures and pawn moves can't be reversed, so nothing before the last one can match.
    const int limit = std::min(state_.halfmoveClock, static_cast<int>(history_.size()));
    int earlier = 0;
    for (int back = 4; back <= limit; back += 2) {
        if (history_[history_.size() - back].key != state_.key) continue;
        // Repeating a position from within the search means it can be repeated
        // again, so call it a draw at once. Positions from the game before the
        // search only make a draw by the real rule: the third occurrence.
        if (back < ply || ++earlier == 2) return true;
    }
    return false;
}

int Position::evaluate() const {
    int phase = std::min(phase_, MAX_PHASE);  // promotions can push it past the maximum
    return (score_.mg * phase + score_.eg * (MAX_PHASE - phase)) / MAX_PHASE;
}
