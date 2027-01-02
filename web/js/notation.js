// The usual ways to write moves (SAN: Nf3, exd5, O-O) and whole games (PGN), and to read
// them. Works like engine/notation.py, which the tests compare it with.
import { START_FEN, from, to } from "./rules.js";

export const RESULTS = ["1-0", "0-1", "1/2-1/2", "*"];
const MOVE = /^([KQRBN]?)([a-h]?)([1-8]?)[x-]?([a-h][1-8])(?:=?([QRBN]))?$/; // e.g. Ngf3, R1xe4, e8=Q
const CASTLING = /^[Oo0]-[Oo0](-[Oo0])?/;
const TAG = /\{[^}]*\}|\[\s*(\w+)\s+"((?:[^"\\]|\\.)*)"\s*\]/g; // a comment, or [Name "Value"]
const COMMENT = /\{[^}]*\}?|;[^\n]*/g;

const isCastling = (position, move) =>
  position.board[from(move)][1] === "K" && Math.abs(move.charCodeAt(0) - move.charCodeAt(2)) === 2;

/** Writes a legal move in a position. `next` is the position after it. */
export function san(position, move, next = position.play(move)) {
  const { board } = position;
  const [start, target] = [from(move), to(move)];
  const capture = position.capturedBy(move) ? "x" : "";
  let text;
  if (isCastling(position, move)) {
    text = target[0] === "g" ? "O-O" : "O-O-O";
  } else if (board[start][1] === "p") {
    text = (capture && start[0] + capture) + target + (move[4] ? "=" + move[4].toUpperCase() : "");
  } else {
    // If another piece of the same kind could go there too, say which one moved.
    const rivals = position.moves
      .filter((m) => to(m) === target && from(m) !== start && board[from(m)] === board[start])
      .map(from);
    let origin = "";
    if (rivals.length) {
      if (rivals.every((square) => square[0] !== start[0])) origin = start[0];
      else if (rivals.every((square) => square[1] !== start[1])) origin = start[1];
      else origin = start;
    }
    text = board[start][1] + origin + capture + target;
  }
  if (next.inCheck) text += next.moves.length ? "+" : "#";
  return text;
}

/**
 * The legal move that is written like this, or undefined. Accepts what other programs write
 * too: 0-0 for O-O, e8Q for e8=Q, more detail than needed, and marks like "!?".
 */
export function findSan(text, position) {
  text = text.replace(/(e\.p\.)?[+#!?]*$/, "");
  let found = [];
  const castling = CASTLING.exec(text);
  const match = MOVE.exec(text);
  if (castling?.[0] === text) {
    found = position.moves.filter((m) => isCastling(position, m) && (to(m)[0] === "c") === Boolean(castling[1]));
  } else if (match) {
    const [, piece, file, rank, target, promotion] = match;
    found = position.moves.filter(
      (m) =>
        position.board[from(m)][1] === (piece || "p") && to(m) === target &&
        m[0].startsWith(file) && m[1].startsWith(rank) &&
        (m[4] ? m[4].toUpperCase() === (promotion ?? "Q") : !promotion),
    );
  }
  return found.length === 1 ? found[0] : undefined;
}

/** Splits a PGN file into its games: {tags, moves} for each, with the moves as text for mainLine(). */
export function* readPgn(text) {
  let tags = {};
  let end = 0;
  for (const match of text.matchAll(TAG)) {
    if (match[1] === undefined) continue; // a comment, which can contain anything
    const before = text.slice(end, match.index);
    if (Object.keys(tags).length && before.trim()) {
      yield { tags, moves: before }; // those were moves, so this tag belongs to the next game
      tags = {};
    }
    tags[match[1]] = match[2].replace(/\\(.)/g, "$1");
    end = match.index + match[0].length;
  }
  if (text.slice(end).trim()) yield { tags, moves: text.slice(end) };
}

/** The moves of a game as they are written in a PGN file, without comments and side lines. */
export function mainLine(text) {
  const moves = [];
  let depth = 0;
  for (let word of text.replace(COMMENT, " ").match(/[()]|[^\s()]+/g) ?? []) {
    if (word === "(") depth += 1;
    else if (word === ")") depth = Math.max(0, depth - 1);
    else if (depth === 0) {
      if (RESULTS.includes(word)) break;
      word = word.replace(/^\d*[.\u2026]+/, ""); // the number can be written right before the move
      if (/[a-h][1-8]/.test(word) || CASTLING.test(word)) moves.push(word); // not numbers, "$1" or "e.p."
    }
  }
  return moves;
}

/** Move numbers and moves, as words: "1.", "e4", "e5", "2.", ... */
export function numbered(moves, firstNumber, firstTurn) {
  const words = [];
  let [number, turn] = [firstNumber, firstTurn];
  moves.forEach((move, i) => {
    if (turn === "w") words.push(`${number}.`);
    else if (i === 0) words.push(`${number}...`);
    words.push(move);
    if (turn === "b") number += 1;
    turn = turn === "w" ? "b" : "w";
  });
  return words;
}

/** Writes a game as PGN. moves: in SAN. tags: e.g. {White: "Player"}. start: the first position. */
export function pgn(moves, tags, result, start) {
  tags = { Event: "?", Site: "?", Date: "????.??.??", Round: "?", White: "?", Black: "?", ...tags, Result: result };
  if (start.fen !== START_FEN) Object.assign(tags, { SetUp: "1", FEN: start.fen });
  const header = Object.entries(tags).map(([name, value]) => `[${name} "${value.replace(/[\\"]/g, "\\$&")}"]`);

  const lines = [""];
  for (const word of [...numbered(moves, start.number, start.turn), result]) {
    if (lines.at(-1).length + word.length >= 80) lines.push(""); // the usual longest line
    lines[lines.length - 1] += (lines.at(-1) && " ") + word;
  }
  return `${header.join("\n")}\n\n${lines.join("\n")}\n`;
}
