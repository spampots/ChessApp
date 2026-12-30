#include "search.h"

#include <algorithm>
#include <cstdlib>
#include <utility>

#include "movegen.h"

namespace {

// Rough piece values in tenths of a pawn, used only to order captures.
constexpr int ORDER_VALUE[6] = {10, 30, 33, 50, 100, 0};

// Likely-good moves first, so alpha-beta prunes more.
int scoreMove(const Position& pos, Move m) {
    int score = 0;
    const PieceType piece = pos.pieceOn(m.from());
    if (m.isCapture()) {
        // MVV-LVA: most valuable victim first, then least valuable attacker.
        const PieceType victim = m.isEnPassant() ? PAWN : pos.pieceOn(m.to());
        score += 10 * ORDER_VALUE[victim] - ORDER_VALUE[piece];
        if (piece == PAWN) score += 20;
    }
    if (m.isPromotion() && m.promotionPiece() == QUEEN) score += 90;
    return score;
}

// Hands out moves best first. Sorting as we go saves work, because after a
// cutoff the remaining moves are never needed.
class MovePicker {
public:
    MovePicker(const Position& pos, GenerateMode mode) {
        generateMoves(pos, moves_, mode);
        for (int i = 0; i < moves_.size(); ++i) scores_[i] = scoreMove(pos, moves_[i]);
    }

    // Returns an empty move when there are none left.
    Move next() {
        if (index_ == moves_.size()) return Move();
        int best = index_;
        for (int i = index_ + 1; i < moves_.size(); ++i)
            if (scores_[i] > scores_[best]) best = i;
        std::swap(moves_[index_], moves_[best]);
        std::swap(scores_[index_], scores_[best]);
        return moves_[index_++];
    }

private:
    MoveList moves_;
    int scores_[256];
    int index_ = 0;
};

}  // namespace

double Searcher::elapsedSeconds() const {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
}

void Searcher::countNode() {
    // Reading the clock costs time too, so only do it every 2048 nodes.
    if ((++nodes_ & 2047) == 0 &&
        (stop_->load(std::memory_order_relaxed) || (timeLimit_ > 0 && elapsedSeconds() > timeLimit_)))
        stopped_ = true;
}

void Searcher::updatePv(int ply, Move m) {
    // This move, followed by the best line of the position it leads to.
    pv_[ply][0] = m;
    std::copy_n(pv_[ply + 1], pvLength_[ply + 1], pv_[ply] + 1);
    pvLength_[ply] = pvLength_[ply + 1] + 1;
}

Move Searcher::findBestMove(Position& pos, const SearchLimits& limits, const std::atomic<bool>& stop,
                            const InfoCallback& onInfo) {
    pos_ = &pos;
    stop_ = &stop;
    stopped_ = false;
    nodes_ = 0;
    start_ = std::chrono::steady_clock::now();
    timeLimit_ = limits.timeMs / 1000.0;

    const MoveList legal = legalMoves(pos);
    std::vector<Move> moves(legal.begin(), legal.end());
    if (moves.empty()) return Move();
    std::stable_sort(moves.begin(), moves.end(),
                     [&](Move a, Move b) { return scoreMove(pos, a) > scoreMove(pos, b); });

    Move bestMove = moves[0];  // used only if not even depth 1 finishes in time
    const int maxDepth = std::clamp(limits.depth, 1, MAX_DEPTH);
    for (int depth = 1; depth <= maxDepth; ++depth) {
        Move best;
        const int score = searchRoot(moves, depth, best);
        if (stopped_) break;  // unfinished, so keep the previous depth's move
        bestMove = best;

        // Search this depth's best move first at the next depth.
        auto it = std::find(moves.begin(), moves.end(), best);
        std::rotate(moves.begin(), it, it + 1);

        const double seconds = elapsedSeconds();
        if (onInfo) onInfo({depth, score, nodes_, seconds, {pv_[0], pv_[0] + pvLength_[0]}});
        if (std::abs(score) >= MATE_THRESHOLD) break;  // a forced mate; going deeper won't change the move
        if (timeLimit_ > 0 && seconds > timeLimit_ / 2) break;  // the next depth would not finish
    }
    return bestMove;
}

int Searcher::searchRoot(std::vector<Move>& moves, int depth, Move& best) {
    int alpha = -INFINITE_SCORE;
    pvLength_[0] = 0;
    for (Move m : moves) {
        pos_->makeMove(m);
        const int score = -negamax(depth - 1, 1, -INFINITE_SCORE, -alpha);
        pos_->undoMove(m);
        if (stopped_) return 0;
        if (score > alpha) {
            alpha = score;
            best = m;
            updatePv(0, m);
        }
    }
    return alpha;
}

int Searcher::negamax(int depth, int ply, int alpha, int beta) {
    pvLength_[ply] = 0;
    if (depth == 0) return quiesce(ply, alpha, beta);

    countNode();
    if (stopped_) return 0;

    int best = -INFINITE_SCORE;
    bool anyLegal = false;
    MovePicker picker(*pos_, ALL_MOVES);
    while (Move m = picker.next()) {
        pos_->makeMove(m);
        if (!pos_->lastMoveWasLegal()) {
            pos_->undoMove(m);
            continue;
        }
        anyLegal = true;
        const int score = -negamax(depth - 1, ply + 1, -beta, -alpha);
        pos_->undoMove(m);
        if (stopped_) return 0;
        if (score > best) {
            best = score;
            if (score > alpha) {
                alpha = score;
                updatePv(ply, m);
                if (alpha >= beta) break;
            }
        }
    }
    if (!anyLegal) return pos_->inCheck() ? -(CHECKMATE - ply) : STALEMATE;
    return best;
}

// Before trusting the evaluation, play out captures until the position is
// quiet. This stops the engine from thinking it won material when the reply
// recaptures (the horizon effect).
int Searcher::quiesce(int ply, int alpha, int beta) {
    countNode();
    if (stopped_) return 0;

    const int standPat = pos_->sideToMove() == WHITE ? pos_->evaluate() : -pos_->evaluate();
    if (ply >= MAX_PLY) return standPat;

    // The side to move can usually decline to capture, so the evaluation is a
    // lower bound on its score. Not when in check: then every reply is
    // searched, and having none is checkmate.
    const bool inCheck = pos_->inCheck();
    int best = -INFINITE_SCORE;
    if (!inCheck) {
        if (standPat >= beta) return standPat;
        alpha = std::max(alpha, standPat);
        best = standPat;
    }

    bool anyLegal = false;
    MovePicker picker(*pos_, inCheck ? ALL_MOVES : TACTICAL_MOVES);
    while (Move m = picker.next()) {
        pos_->makeMove(m);
        if (!pos_->lastMoveWasLegal()) {
            pos_->undoMove(m);
            continue;
        }
        anyLegal = true;
        const int score = -quiesce(ply + 1, -beta, -alpha);
        pos_->undoMove(m);
        if (stopped_) return 0;
        if (score > best) {
            best = score;
            if (score > alpha) {
                alpha = score;
                if (alpha >= beta) break;
            }
        }
    }
    if (inCheck && !anyLegal) return -(CHECKMATE - ply);
    return best;
}
