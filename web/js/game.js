// A game in progress, and a line of moves being analysed.
import { Position, START_FEN, gameResult, other } from "./rules.js";
import { RESULTS, findSan, mainLine, san } from "./notation.js";

const PIECE_VALUE = { p: 1, N: 3, B: 3, R: 5, Q: 9, K: 0 };
const SLICE_MS = 20;

/** Goes through a long list a little at a time, so that the page can draw and react in between. */
export async function inSlices(items, action) {
  let end = performance.now() + SLICE_MS;
  for (const item of items) {
    if (performance.now() > end) {
      await new Promise((resolve) => setTimeout(resolve));
      end = performance.now() + SLICE_MS;
    }
    action(item);
  }
}

/** The engine's levels (see cpp/src/level.h; 0 is full strength) with their ratings from RESULTS.md. */
export const LEVELS = [
  { name: "Beginner", level: 1, rating: "about 1000" },
  { name: "Casual", level: 2, rating: "about 1200" },
  { name: "Intermediate", level: 3, rating: "about 1500" },
  { name: "Advanced", level: 4, rating: "about 1800" },
  { name: "Expert", level: 5, rating: "about 2100" },
  { name: "Maximum", level: 0, rating: "2700 or more" },
];

/** Both names from a game's PGN tags, or "" if neither is known. */
export function playersText(tags) {
  const names = [tags.White || "?", tags.Black || "?"];
  return names.every((name) => name === "?") ? "" : names.join(" – ");
}

export function resultText(result) {
  if (!result) return "";
  if (!result.winner) return `Draw by ${result.reason}`;
  return `${result.winner === "w" ? "White" : "Black"} wins by ${result.reason}`;
}

function pgnResult(result) {
  if (!result) return "*";
  return { w: "1-0", b: "0-1" }[result.winner] ?? "1/2-1/2";
}

/** Moves played one after another. */
class Line {
  constructor(startFen = START_FEN, moves = []) {
    this.positions = [new Position(startFen)]; // at the start, after the first move, and so on
    this.moves = []; // in UCI notation
    this.notation = []; // the same moves as people write them
    for (const move of moves) this.add(move);
  }

  get start() {
    return this.positions[0];
  }

  add(move) {
    const before = this.positions.at(-1);
    const after = before.play(move);
    this.moves.push(move);
    this.notation.push(san(before, move, after));
    this.positions.push(after);
  }

  /** Keeps only the first moves. */
  cut(count) {
    this.moves.length = this.notation.length = count;
    this.positions.length = count + 1;
  }
}

export class Game extends Line {
  /**
   * humans: the sides people play: "w", "b", or "" for the engine against itself.
   * moves: already played before this game starts. Taking back stops after them.
   */
  constructor({ humans, level, startFen, moves = [] }) {
    super(startFen, moves);
    this.humans = humans;
    this.level = level;
    this.given = moves.length;
    this.openings = {}; // number of moves to the opening's name after them, where the engine has told us
  }

  get position() {
    return this.positions.at(-1);
  }

  get lastMove() {
    return this.moves.at(-1);
  }

  /** The opening's name, as far as it is known. */
  get opening() {
    return this.openings[this.moves.length] ?? this.openings[this.moves.length - 1] ?? "";
  }

  set opening(name) {
    this.openings[this.moves.length] = name;
  }

  get result() {
    return gameResult(this.positions);
  }

  humanToMove() {
    return !this.result && this.humans.includes(this.position.turn);
  }

  engineToMove() {
    return !this.result && !this.humans.includes(this.position.turn);
  }

  play(move) {
    this.add(move);
  }

  canUndo() {
    return this.moves.length > this.given && this.humans !== "";
  }

  /** Takes back the last move, and the engine's answer with it, so that it is the player's turn again. */
  undo() {
    if (!this.canUndo()) return;
    do this.cut(this.moves.length - 1);
    while (this.canUndo() && !this.humans.includes(this.position.turn));
  }

  /** The engine's level, if it plays this side, and otherwise undefined. */
  engineLevel(side) {
    return this.humans.includes(side) ? undefined : LEVELS.find(({ level }) => level === this.level);
  }

  /** What to write about the game in a PGN file, where "You" would mean the reader. */
  pgnTags() {
    const name = (side) => (this.humans.includes(side) ? "Player" : `ChessApp (${this.engineLevel(side).name})`);
    return { White: name("w"), Black: name("b") };
  }

  pgnResult() {
    return pgnResult(this.result);
  }

  /** The pieces this side has taken, most valuable first. */
  capturedBy(side) {
    return this.moves
      .flatMap((move, i) => (this.positions[i].turn === side ? [this.positions[i].capturedBy(move)] : []))
      .filter(Boolean)
      .sort((a, b) => PIECE_VALUE[b[1]] - PIECE_VALUE[a[1]]);
  }

  /** How many pawns' worth of pieces this side is ahead by (negative if behind). */
  lead(side) {
    const value = (of) =>
      Object.values(this.position.board).reduce((sum, piece) => sum + (piece[0] === of ? PIECE_VALUE[piece[1]] : 0), 0);
    return value(side) - value(other(side));
  }

  /** Everything that restore() needs to continue it later. */
  saved() {
    return { humans: this.humans, level: this.level, startFen: this.start.fen, moves: this.moves, given: this.given };
  }

  static restore({ given, moves, ...rest }) {
    const game = new Game({ ...rest, moves: moves.slice(0, given) });
    for (const move of moves.slice(given)) game.play(move);
    return game;
  }
}

/** A line of moves to explore. The board can stand anywhere along it. */
export class Analysis extends Line {
  /** tags: what else is known about the game, as in a PGN file. */
  constructor(startFen = START_FEN, moves = [], tags = {}) {
    super(startFen, moves);
    this.tags = { ...tags };
    this.cursor = moves.length; // how many of the moves have been played on the board
  }

  /** Sets up a game from readPgn(), with the board at its start. Throws an Error that says what is wrong with it. */
  static async fromPgn({ tags, moves }) {
    const game = new Analysis(tags.FEN);
    await inSlices(mainLine(moves), (text) => {
      const move = findSan(text, game.positions.at(-1));
      if (!move) {
        const { number, turn } = game.positions.at(-1);
        throw new Error(`${number}${turn === "w" ? "." : "..."} ${text.slice(0, 12)} isn't a possible move`);
      }
      game.add(move);
    });
    if (!game.moves.length && !tags.FEN) throw new Error("there are no moves in it");
    game.tags = { ...tags };
    return game;
  }

  get position() {
    return this.positions[this.cursor];
  }

  get lastMove() {
    return this.moves[this.cursor - 1];
  }

  /** How the game is over at this point, if it is. */
  get result() {
    return gameResult(this.positions.slice(0, this.cursor + 1));
  }

  goTo(cursor) {
    this.cursor = Math.max(0, Math.min(cursor, this.moves.length));
  }

  /** Plays a move. The rest of the line is kept if this was its next move, and replaced if not. */
  play(move) {
    if (this.moves[this.cursor] !== move) {
      this.cut(this.cursor);
      delete this.tags.Result; // which was for the old line
      this.add(move);
    }
    this.cursor += 1;
  }

  /** Everything that restore() needs to continue it later. */
  saved() {
    return { startFen: this.start.fen, moves: this.moves, tags: this.tags, cursor: this.cursor };
  }

  static restore({ startFen, moves, tags, cursor }) {
    const line = new Analysis(startFen, moves, tags);
    line.goTo(cursor);
    return line;
  }

  /** The result at the end of the line, wherever the board stands. */
  pgnResult() {
    const result = pgnResult(gameResult(this.positions));
    return result === "*" && RESULTS.includes(this.tags.Result) ? this.tags.Result : result; // someone resigned
  }
}
