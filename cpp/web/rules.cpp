// The rules of chess for the website's board. They are compiled on their own, without
// the search, so that the page can ask directly instead of waiting for the engine. And
// because they are the engine's own code, the two can't disagree about a move.
#include <emscripten.h>

#include <algorithm>
#include <stdexcept>
#include <string>

#include "bitboard.h"
#include "movegen.h"
#include "position.h"

// Plays a move, in UCI notation, in the position with this FEN. An empty move leaves
// the position as it is. Returns four lines about the result:
//     its FEN
//     a number that is the same whenever a position counts as repeated
//     "check" if the side to move is in check
//     its legal moves, separated by spaces
// or a single line "error: ...", if the FEN or the move isn't valid.
extern "C" EMSCRIPTEN_KEEPALIVE const char* look(const char* fen, const char* move) {
    static std::string answer;  // stays valid until the next call
    static const bool ready = (initBitboards(), true);
    (void)ready;
    try {
        Position pos{std::string(fen)};
        if (*move) {
            const MoveList legal = legalMoves(pos);
            const Move* found = std::find_if(legal.begin(), legal.end(), [&](Move m) { return m.uci() == move; });
            if (found == legal.end()) throw std::invalid_argument(std::string("illegal move: ") + move);
            pos.makeMove(*found);
        }
        answer = pos.fen() + '\n' + std::to_string(pos.key()) + '\n' + (pos.inCheck() ? "check" : "") + '\n';
        for (Move m : legalMoves(pos)) answer += m.uci() + ' ';
    } catch (const std::invalid_argument& error) {
        answer = std::string("error: ") + error.what();
    }
    return answer.c_str();
}
