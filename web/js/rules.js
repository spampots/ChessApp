// The rules of chess. The answers come from the engine's own C++ code, compiled for the
// browser (see cpp/web/rules.cpp), so the board and the engine always agree.
import load from "../engine/rules.js";

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
export const FILES = "abcdefgh";

const rules = await load();

/** A position. It never changes: playing a move gives a new one. */
export class Position {
  /** The position with this FEN, or after `move` there. Throws an Error that says what is wrong with them. */
  constructor(fen = START_FEN, move = "") {
    const answer = rules.ccall("look", "string", ["string", "string"], [fen, move]);
    if (answer.startsWith("error: ")) throw new Error(answer.slice("error: ".length));
    const [cleanFen, key, check, moves] = answer.split("\n");
    const [placement, turn, , , halfmoves, number] = cleanFen.split(" ");
    this.fen = cleanFen;
    this.key = key; // equal for positions that count as repeated
    this.inCheck = check !== "";
    this.moves = moves.split(" ").filter(Boolean); // the legal ones, in UCI notation: "e2e4", "e7e8q"
    this.turn = turn; // "w" or "b"
    this.halfmoves = Number(halfmoves); // since the last capture or pawn move
    this.number = Number(number);
    this.board = readBoard(placement); // e.g. board.e1 is "wK", and board.e2 is "wp"
  }

  play(move) {
    return new Position(this.fen, move);
  }

  movesFrom(square) {
    return this.moves.filter((move) => from(move) === square);
  }

  /** The piece that a move takes, or undefined. */
  capturedBy(move) {
    const enPassant = this.board[from(move)][1] === "p" && from(move)[0] !== to(move)[0];
    return this.board[to(move)] ?? (enPassant ? other(this.turn) + "p" : undefined);
  }

  kingInCheck() {
    return this.inCheck ? Object.keys(this.board).find((square) => this.board[square] === this.turn + "K") : undefined;
  }
}

export const from = (move) => move.slice(0, 2);
export const to = (move) => move.slice(2, 4);
export const other = (side) => (side === "w" ? "b" : "w");

function readBoard(placement) {
  const board = {};
  placement.split("/").forEach((row, i) => {
    let file = 0;
    for (const letter of row) {
      if (letter >= "1" && letter <= "8") {
        file += Number(letter);
      } else {
        const upper = letter.toUpperCase();
        board[FILES[file] + (8 - i)] = (letter === upper ? "w" : "b") + (upper === "P" ? "p" : upper);
        file += 1;
      }
    }
  });
  return board;
}

/**
 * How a game ended that went through these positions: {winner, reason}, where winner is
 * "w", "b" or null for a draw. Returns null while the game is still going.
 */
export function gameResult(positions) {
  const position = positions.at(-1);
  if (!position.moves.length) {
    return position.inCheck
      ? { winner: other(position.turn), reason: "checkmate" }
      : { winner: null, reason: "stalemate" };
  }
  if (insufficientMaterial(position)) return { winner: null, reason: "insufficient material" };
  if (position.halfmoves >= 100) return { winner: null, reason: "the 50-move rule" };
  if (positions.filter(({ key }) => key === position.key).length >= 3) return { winner: null, reason: "repetition" };
  return null;
}

/** Whether neither side could ever checkmate: bare kings, or one extra bishop or knight. */
function insufficientMaterial(position) {
  const pieces = Object.values(position.board).map((piece) => piece[1]).filter((kind) => kind !== "K");
  return pieces.length === 0 || (pieces.length === 1 && "NB".includes(pieces[0]));
}
