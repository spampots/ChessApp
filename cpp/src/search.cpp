#include "search.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <utility>

#include "endgame.h"
#include "movegen.h"

namespace {

// Rough piece values in tenths of a pawn, used only to order captures.
constexpr int ORDER_VALUE[6] = {10, 30, 33, 50, 100, 0};

// Move ordering scores, best first: the table's move, then captures and queen
// promotions, then killers, then the other quiet moves by their history.
constexpr int TABLE_MOVE_SCORE = 1'000'000;
constexpr int CAPTURE_SCORE = 100'000;
constexpr int KILLER_SCORE = 50'000;
constexpr int MAX_HISTORY = 16'000;

bool isQuiet(Move m) { return !m.isCapture() && !m.isPromotion(); }

int scoreCapture(const Position& pos, Move m) {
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

// Hands out moves best first, since alpha-beta prunes more when good moves come
// early. Sorting as we go saves work, because after a cutoff the remaining
// moves are never needed.
class MovePicker {
public:
    // For quiescence search, where nearly every move is a capture.
    MovePicker(const Position& pos, GenerateMode mode, Move tableMove) {
        generateMoves(pos, moves_, mode);
        for (int i = 0; i < moves_.size(); ++i)
            scores_[i] = moves_[i] == tableMove ? TABLE_MOVE_SCORE : scoreCapture(pos, moves_[i]);
    }

    MovePicker(const Position& pos, Move tableMove, const MoveHistory& history, int ply) {
        generateMoves(pos, moves_, ALL_MOVES);
        for (int i = 0; i < moves_.size(); ++i) {
            const Move m = moves_[i];
            if (m == tableMove)
                scores_[i] = TABLE_MOVE_SCORE;
            else if (!isQuiet(m))
                scores_[i] = CAPTURE_SCORE + scoreCapture(pos, m);
            else if (m == history.killers[ply][0] || m == history.killers[ply][1])
                scores_[i] = KILLER_SCORE;
            else
                scores_[i] = history.score[pos.sideToMove()][m.from()][m.to()];
        }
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

// How many plies less to search the nth move of a position, at a given depth.
// Grows slowly with both: with good ordering, late moves are rarely the best.
int lateMoveReduction(int depth, int moveNumber) {
    static const auto table = [] {
        std::array<std::array<int, 64>, MAX_DEPTH + 1> t{};
        for (int d = 1; d <= MAX_DEPTH; ++d)
            for (int n = 1; n < 64; ++n) t[d][n] = static_cast<int>(0.75 + std::log(d) * std::log(n) / 2.25);
        return t;
    }();
    return table[std::min(depth, MAX_DEPTH)][std::min(moveNumber, 63)];
}

// A mate score counts plies from the root, but the same position can be met at
// different plies, so the table holds the distance from the position itself.
int scoreToTable(int score, int ply) {
    if (score >= MATE_THRESHOLD) return score + ply;
    if (score <= -MATE_THRESHOLD) return score - ply;
    return score;
}
int scoreFromTable(int score, int ply) {
    if (score >= MATE_THRESHOLD) return score - ply;
    if (score <= -MATE_THRESHOLD) return score + ply;
    return score;
}

}  // namespace

void MoveHistory::addCutoff(Color side, int ply, int depth, Move cutoff, const MoveList& triedBefore) {
    if (killers[ply][0] != cutoff) {
        killers[ply][1] = killers[ply][0];
        killers[ply][0] = cutoff;
    }
    // Deeper searches count for more. The second term shrinks each step as the
    // score nears the limit, which also lets old results fade.
    auto adjust = [&](Move m, int bonus) {
        int& entry = score[side][m.from()][m.to()];
        entry += bonus - entry * std::abs(bonus) / MAX_HISTORY;
    };
    const int bonus = std::min(16 * depth * depth, 1600);
    adjust(cutoff, bonus);
    for (Move m : triedBefore) adjust(m, -bonus);  // these came first and didn't work
}

void MoveHistory::newSearch() {
    for (auto& pair : killers) pair[0] = pair[1] = Move();
    for (auto& side : score)
        for (auto& from : side)
            for (int& entry : from) entry /= 2;
}

double Searcher::elapsedSeconds() const {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
}

// Looks the position up in the table. Gives the best move from there if it has
// one, and returns whether the stored score settles this search.
bool Searcher::scoreFromEarlierSearch(int depth, int ply, int alpha, int beta, int& score, Move& tableMove) const {
    const std::optional<TableEntry> entry = table_.find(pos_->key());
    if (!entry) return false;
    tableMove = entry->move;
    score = scoreFromTable(entry->score, ply);
    if (entry->depth < depth || beta - alpha > 1) return false;  // on the main line, search anyway to keep the whole line
    return entry->bound == EXACT || (entry->bound == LOWER_BOUND && score >= beta) ||
           (entry->bound == UPPER_BOUND && score <= alpha);
}

void Searcher::storeResult(int depth, int ply, int best, Move bestMove, int alpha, int beta) {
    const Bound bound = best >= beta ? LOWER_BOUND : best > alpha ? EXACT : UPPER_BOUND;
    table_.store(pos_->key(), scoreToTable(best, ply), bestMove, depth, bound);
}

int Searcher::evaluate() const {
    const Color us = pos_->sideToMove();
    if (!plain_) {
        for (Color winner : {us, ~us})
            if (hasOnlyKing(*pos_, ~winner))
                if (const auto score = scoreAgainstBareKing(*pos_, winner)) return winner == us ? *score : -*score;
    }
    return us == WHITE ? pos_->evaluate() : -pos_->evaluate();
}

void Searcher::countNode() {
    // Reading the clock costs time too, so only do it every 2048 nodes.
    const std::uint64_t count = nodes() + 1;
    nodes_.store(count, std::memory_order_relaxed);
    if ((count & 2047) == 0 &&
        (stop_->load(std::memory_order_relaxed) || (timeLimit_ > 0 && elapsedSeconds() > timeLimit_)))
        stopped_ = true;
    if (count >= nodeLimit_) stopped_ = true;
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
    start_ = std::chrono::steady_clock::now();
    timeLimit_ = limits.timeMs / 1000.0;
    nodeLimit_ = std::numeric_limits<std::uint64_t>::max();
    lines_.clear();

    const MoveList legal = legalMoves(pos);
    std::vector<Move> moves(legal.begin(), legal.end());
    if (moves.empty()) return Move();
    std::stable_sort(moves.begin(), moves.end(),
                     [&](Move a, Move b) { return scoreCapture(pos, a) > scoreCapture(pos, b); });
    history_.newSearch();

    std::vector<SearchInfo> lines(std::clamp<std::size_t>(limits.lines, 1, moves.size()));
    const int maxDepth = std::clamp(limits.depth, 1, MAX_DEPTH);
    for (int depth = limits.firstDepth; depth <= maxDepth; ++depth) {
        // The first depth is always finished, so that there are lines to choose from.
        if (depth > limits.firstDepth && limits.nodes > 0) nodeLimit_ = limits.nodes;
        // The second-best move is the best one once the first is left out, and so on.
        for (std::size_t i = 0; i < lines.size() && !stopped_; ++i) {
            const int score = searchAroundGuess(moves, i, depth, lines[i].score);
            lines[i].score = score;
            lines[i].pv = {pv_[0], pv_[0] + pvLength_[0]};
        }
        if (stopped_) break;

        // A later line can come out better than an earlier one.
        std::stable_sort(lines.begin(), lines.end(),
                         [](const SearchInfo& a, const SearchInfo& b) { return a.score > b.score; });
        const double seconds = elapsedSeconds();
        for (std::size_t i = 0; i < lines.size(); ++i) {
            lines[i] = {depth, static_cast<int>(i) + 1, lines[i].score, nodes(), seconds, lines[i].pv};
            moves[i] = lines[i].pv[0];
            if (onInfo) onInfo(lines[i]);
        }
        lines_ = lines;

        // Forced mates. After searching as deep as they are long, there is no shorter one to find.
        if (std::all_of(lines.begin(), lines.end(), [&](auto& l) { return CHECKMATE - std::abs(l.score) <= depth; }))
            break;
        // On a clock, don't start what can't be finished, or think about the only move.
        if (limits.softTimeMs > 0 && (seconds * 1000 > limits.softTimeMs || moves.size() == 1)) break;
    }
    return moves[0];
}

// Aspiration windows. The score rarely changes much from one depth to the next,
// so look only near the last one, which prunes more. If the real score is
// outside the window, widen that side and search again.
int Searcher::searchAroundGuess(std::vector<Move>& moves, std::size_t first, int depth, int guess) {
    int margin = 30;
    int alpha = -INFINITE_SCORE, beta = INFINITE_SCORE;
    if (depth >= 5) {  // shallow searches are quick, and their scores jump around
        alpha = guess - margin;
        beta = guess + margin;
    }
    while (true) {
        const int score = searchRoot(moves, first, depth, alpha, beta);
        if (stopped_ || (score > alpha && score < beta)) return score;
        margin *= 3;
        if (margin > 1000) margin = 2 * INFINITE_SCORE;  // give up on guessing
        if (score <= alpha) alpha = std::max(-INFINITE_SCORE, score - margin);
        if (score >= beta) beta = std::min(INFINITE_SCORE, score + margin);
    }
}

// Searches the moves from `first` on, and puts the best one at `first`, so that
// it is searched first next time. This holds even if time runs out halfway: the
// old best move is searched first, so anything that has beaten it by then really
// is better.
int Searcher::searchRoot(std::vector<Move>& moves, std::size_t first, int depth, int alpha, int beta) {
    int best = -INFINITE_SCORE;
    std::size_t bestIndex = first;
    pvLength_[0] = 0;
    for (std::size_t i = first; i < moves.size(); ++i) {
        pos_->makeMove(moves[i]);
        const int score = searchMove(depth - 1, 0, 0, alpha, beta, i == first);
        pos_->undoMove(moves[i]);
        if (stopped_) break;
        best = std::max(best, score);
        if (score > alpha) {
            alpha = score;
            bestIndex = i;
            updatePv(0, moves[i]);
            if (alpha >= beta) break;
        }
    }
    std::rotate(moves.begin() + first, moves.begin() + bestIndex, moves.begin() + bestIndex + 1);
    return best;
}

// Principal variation search. The first move is searched normally. Every other
// move is expected to be worse, and proving just that is cheaper: with a window
// one point wide, almost everything is cut off. Only a move that turns out
// better is searched again for its real score.
int Searcher::searchMove(int depth, int reduction, int ply, int alpha, int beta, bool firstMove) {
    if (firstMove) return -negamax(depth, ply + 1, -beta, -alpha);
    int score = -negamax(depth - reduction, ply + 1, -alpha - 1, -alpha);
    if (score > alpha && reduction > 0) score = -negamax(depth, ply + 1, -alpha - 1, -alpha);
    if (score > alpha && score < beta) score = -negamax(depth, ply + 1, -beta, -alpha);
    return score;
}

int Searcher::negamax(int depth, int ply, int alpha, int beta, bool afterNullMove) {
    pvLength_[ply] = 0;
    const bool inCheck = pos_->inCheck();
    // Check extension: with few legal replies, looking further costs little.
    if (inCheck && !plain_) ++depth;
    if (depth == 0 || ply >= MAX_DEPTH) return quiesce(ply, alpha, beta);

    countNode();
    if (stopped_) return 0;

    const bool onMainLine = beta - alpha > 1;  // searched with a full window
    const int originalAlpha = alpha;
    Move tableMove;
    if (!plain_) {
        if (pos_->isRepetition(ply)) return DRAW;
        // The 50-move rule, unless the last move was checkmate.
        if (pos_->halfmoveClock() >= 100 && (!inCheck || legalMoves(*pos_).size() > 0)) return DRAW;

        int score;
        if (scoreFromEarlierSearch(depth, ply, alpha, beta, score, tableMove)) return score;
    }

    const int staticEval = evaluate();
    // Pruning that relies on the evaluation isn't safe in these cases.
    const bool mayPrune = !plain_ && !onMainLine && !inCheck;

    // Reverse futility pruning: this close to the end of the search, the
    // opponent won't make up such a large lead.
    if (mayPrune && depth <= 6 && std::abs(beta) < MATE_THRESHOLD && staticEval - 80 * depth >= beta)
        return staticEval;

    // Null-move pruning: if the position is still too good for the opponent to
    // allow after letting them move twice in a row, a real move would be better
    // still, so stop here. A shallower search is enough to tell. Not with only
    // pawns left, where having to move can be what loses (zugzwang).
    if (mayPrune && !afterNullMove && depth >= 3 && std::abs(beta) < MATE_THRESHOLD &&
        pos_->hasPieces(pos_->sideToMove()) && staticEval >= beta) {
        const int nullDepth = std::max(0, depth - 4 - depth / 6);
        pos_->makeNullMove();
        const int score = -negamax(nullDepth, ply + 1, -beta, -beta + 1, true);
        pos_->undoNullMove();
        if (stopped_) return 0;
        // Don't trust a mate score from a line that includes passing.
        if (score >= beta) return std::min(score, MATE_THRESHOLD - 1);
    }

    int best = -INFINITE_SCORE;
    Move bestMove;
    int movesSearched = 0;
    MoveList quietsTried;
    MovePicker picker(*pos_, tableMove, history_, ply);
    while (Move m = picker.next()) {
        pos_->makeMove(m);
        if (!pos_->lastMoveWasLegal()) {
            pos_->undoMove(m);
            continue;
        }
        const bool quiet = isQuiet(m) && !pos_->inCheck();  // a check can matter however late it comes

        // Near the end of the search, skip quiet moves that are unlikely to
        // matter: ones far down the list (late move pruning), and all of them
        // when the position is too far behind for a quiet move to fix (futility
        // pruning). Not before finding some move that avoids being mated.
        if (mayPrune && quiet && best > -MATE_THRESHOLD) {
            const bool late = depth <= 4 && movesSearched >= 3 + depth * depth;
            const bool hopeless =
                depth <= 3 && std::abs(alpha) < MATE_THRESHOLD && staticEval + 100 + 100 * depth <= alpha;
            if (late || hopeless) {
                pos_->undoMove(m);
                continue;
            }
        }
        ++movesSearched;

        // Late move reductions: quiet moves far down the list get a shallower
        // search first. Not when escaping check, where every move matters.
        int reduction = 0;
        if (!plain_ && depth >= 3 && movesSearched > 3 && quiet && !inCheck) {
            reduction = lateMoveReduction(depth, movesSearched) - onMainLine;
            reduction = std::clamp(reduction, 0, depth - 2);
        }
        const int score = searchMove(depth - 1, reduction, ply, alpha, beta, movesSearched == 1);
        pos_->undoMove(m);
        if (stopped_) return 0;
        if (score > best) {
            best = score;
            if (score > alpha) {
                alpha = score;
                bestMove = m;
                updatePv(ply, m);
                if (alpha >= beta) {
                    if (isQuiet(m)) history_.addCutoff(pos_->sideToMove(), ply, depth, m, quietsTried);
                    break;
                }
            }
        }
        if (isQuiet(m)) quietsTried.add(m);
    }
    if (movesSearched == 0) return inCheck ? -(CHECKMATE - ply) : DRAW;

    if (!plain_) storeResult(depth, ply, best, bestMove, originalAlpha, beta);
    return best;
}

// Before trusting the evaluation, play out captures until the position is
// quiet. This stops the engine from thinking it won material when the reply
// recaptures (the horizon effect).
int Searcher::quiesce(int ply, int alpha, int beta) {
    countNode();
    if (stopped_) return 0;

    Move tableMove;
    int tableScore;
    if (!plain_ && scoreFromEarlierSearch(0, ply, alpha, beta, tableScore, tableMove)) return tableScore;
    const int originalAlpha = alpha;

    const int standPat = evaluate();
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
    Move bestMove;
    MovePicker picker(*pos_, inCheck ? ALL_MOVES : TACTICAL_MOVES, tableMove);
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
                bestMove = m;
                if (alpha >= beta) break;
            }
        }
    }
    if (inCheck && !anyLegal) return -(CHECKMATE - ply);
    if (!plain_) storeResult(0, ply, best, bestMove, originalAlpha, beta);
    return best;
}
