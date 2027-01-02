// The analysis board: explore a position freely while the engine shows what it thinks.
import { Board } from "./board.js";
import { load, make, store, throttle } from "./dom.js";
import { savePgn } from "./files.js";
import { scoreText, whiteShare, workText } from "./format.js";
import { Analysis, playersText, resultText } from "./game.js";
import { setUpLoadDialog } from "./load-dialog.js";
import { MoveList } from "./moves.js";
import { numbered, pgn, san } from "./notation.js";

const LINE_COUNT = 3; // best moves to show
const SHOWN_MOVES = 12; // of each line, at most; fewer if there is no room
const REFRESH_MS = 100; // nobody can read faster-changing numbers
const DEEPEST = 64; // the engine stops there by itself (MAX_DEPTH in cpp/src/search.h)
const NOTICE_MS = 4000;

/** The start of a line of moves in UCI notation, as people write them. */
function movesText(position, pv) {
  const { number, turn } = position;
  const moves = [];
  for (const move of pv.slice(0, SHOWN_MOVES)) {
    const next = position.play(move);
    moves.push(san(position, move, next));
    position = next;
  }
  return numbered(moves, number, turn).join(" ");
}

export class AnalysisPage {
  #root;
  #engine;
  #settings;
  #board;
  #moveList;
  #line = new Analysis();
  #visible = false;
  #stopped = false; // the visitor switched the engine off
  #thinking = false;
  #lines = []; // the best moves that the engine has found in this position, best first
  #share = 0.5; // how much of the evaluation bar is White's
  #opening = "";
  #notice = ""; // a short message that disappears again
  #error = "";

  /** onPlay(line, flipped): called to start a game from the position on the board. */
  constructor(root, engine, settings, onPlay) {
    this.#root = root;
    this.#engine = engine;
    this.#settings = settings;
    this.#board = new Board(this.#find("board"), (move) => this.#play(move));
    this.#moveList = new MoveList(this.#find("moves"), (i) => this.#goTo(i + 1));
    const openDialog = setUpLoadDialog(document.querySelector("#load"), (line) => this.#load(line));

    const actions = {
      toggle: () => this.#toggleEngine(),
      first: () => this.#goTo(0),
      previous: () => this.#goTo(this.#line.cursor - 1),
      next: () => this.#goTo(this.#line.cursor + 1),
      last: () => this.#goTo(Infinity),
      load: openDialog,
      play: () => onPlay(this.#line, this.#board.flipped),
      copy: () => this.#copyFen(),
      save: () => this.#savePgn(),
      flip: () => this.#flip(),
    };
    for (const [name, action] of Object.entries(actions)) this.#find(name).addEventListener("click", action);

    const saved = load("analysis");
    if (saved) this.#restore(saved);
  }

  show() {
    this.#visible = true;
    this.#analyse();
  }

  hide() {
    this.#visible = this.#thinking = false;
    this.#engine.cancel();
  }

  keyPressed(key) {
    const actions = {
      ArrowLeft: () => this.#goTo(this.#line.cursor - 1),
      ArrowRight: () => this.#goTo(this.#line.cursor + 1),
      Home: () => this.#goTo(0),
      End: () => this.#goTo(Infinity),
      " ": () => this.#toggleEngine(),
      f: () => this.#flip(),
      Escape: () => this.#board.letGo(),
    };
    actions[key]?.();
    return key in actions;
  }

  /** Starts with another line of moves. */
  open(line, flipped = this.#board.flipped) {
    this.#line = line;
    this.#board.flipped = flipped;
    this.#opening = "";
    this.#save();
  }

  #find(name) {
    return this.#root.querySelector(`[data-${name}]`);
  }

  // ---- Moving around ----

  #play(move) {
    this.#line.play(move);
    this.#save();
    this.#analyse();
  }

  #goTo(cursor) {
    const { cursor: before } = this.#line;
    this.#line.goTo(cursor);
    if (this.#line.cursor === before) return;
    this.#save();
    this.#analyse();
  }

  #load(line) {
    this.open(line);
    this.#notify(playersText(line.tags) || "Loaded");
    this.#analyse();
  }

  // ---- The engine ----

  #toggleEngine() {
    this.#stopped = this.#thinking;
    if (!this.#stopped) {
      this.#analyse();
      return;
    }
    this.#thinking = false;
    this.#engine.cancel();
    this.#showEngine(); // what it has found so far
  }

  /** Has the engine look at the position on the board, instead of whatever it was doing. */
  async #analyse() {
    this.#engine.cancel();
    const { position, start, moves, cursor } = this.#line;
    this.#lines = [];
    this.#error = "";
    this.#thinking = this.#visible && !this.#stopped && position.moves.length > 0;
    this.#show();
    if (!this.#visible) return;

    const played = moves.slice(0, cursor);
    const nameOpening = (name) => {
      this.#opening = name;
      this.#showMoves();
    };
    try {
      if (this.#thinking) {
        const refresh = throttle(() => this.#visible && this.#showEngine(), REFRESH_MS);
        const answer = await this.#engine.search({
          startFen: start.fen,
          moves: played,
          limit: this.#settings.analysisLimit,
          lineCount: LINE_COUNT,
          onOpening: nameOpening,
          onLines: (lines) => {
            this.#lines = lines;
            refresh();
          },
        });
        if (!answer) return; // cancelled, so something else is shown by now
        this.#thinking = false;
        this.#showEngine();
      } else {
        const name = await this.#engine.opening(start.fen, played);
        if (name !== null) nameOpening(name);
      }
    } catch (error) {
      this.#thinking = false;
      this.#stopped = true;
      this.#error = `The engine stopped working (${error.message})`;
      this.#showEngine();
    }
  }

  // ---- The other buttons ----

  #flip() {
    this.#board.flipped = !this.#board.flipped;
    this.#root.classList.toggle("flipped", this.#board.flipped);
    this.#save();
  }

  async #copyFen() {
    try {
      await navigator.clipboard.writeText(this.#line.position.fen);
      this.#notify("FEN copied");
    } catch {
      this.#notify(this.#line.position.fen); // to copy by hand
    }
  }

  async #savePgn() {
    const { notation, start } = this.#line;
    const date = new Date().toLocaleDateString("sv").replaceAll("-", "."); // 2027.01.31
    const tags = { Event: "Chess", Date: date, ...this.#line.tags };
    this.#notify(await savePgn(pgn(notation, tags, this.#line.pgnResult(), start)));
  }

  #notify(text) {
    this.#notice = text;
    this.#showStatus();
    setTimeout(() => {
      if (this.#notice !== text) return;
      this.#notice = "";
      this.#showStatus();
    }, NOTICE_MS);
  }

  #save() {
    store("analysis", { ...this.#line.saved(), flipped: this.#board.flipped });
  }

  #restore({ flipped, ...saved }) {
    try {
      this.#line = Analysis.restore(saved);
      this.#board.flipped = flipped;
    } catch {
      // not something that this version of the page understands
    }
  }

  // ---- Showing ----

  #show() {
    const line = this.#line;
    this.#board.show(line.position, { lastMove: line.lastMove, movable: true });
    this.#root.classList.toggle("flipped", this.#board.flipped);
    this.#find("first").disabled = this.#find("previous").disabled = line.cursor === 0;
    this.#find("last").disabled = this.#find("next").disabled = line.cursor === line.moves.length;
    this.#find("play").disabled = Boolean(line.result);
    this.#find("save").disabled = !line.moves.length;
    this.#showMoves();
    this.#showEngine();
  }

  #showMoves() {
    this.#moveList.show(this.#line, this.#line.cursor - 1, this.#opening);
  }

  /** What the engine has found so far. */
  #showEngine() {
    const { position, result } = this.#line;
    const { turn } = position;
    // While the engine is between depths, a move can have a new place and still be in its old one.
    const lines = this.#lines.filter(({ pv }, i) => this.#lines.findIndex((other) => other.pv[0] === pv[0]) === i);
    const [best] = lines;

    const toggle = this.#find("toggle");
    toggle.hidden = !position.moves.length;
    toggle.textContent = this.#thinking ? "Stop" : "Start";
    toggle.classList.toggle("main", !this.#thinking);
    let score = best ? scoreText(best, turn) : this.#thinking ? "…" : "–";
    if (!position.moves.length) score = { w: "1–0", b: "0–1" }[result.winner] ?? "½–½";
    this.#find("score").textContent = score;
    this.#find("work").textContent = best ? workText(best) : "";

    this.#find("lines").replaceChildren(...lines.map((line) => {
      const ahead = whiteShare(line, turn) >= 0.5 ? "white" : "black";
      const button = make("button", { type: "button", title: "Play this move", onclick: () => this.#play(line.pv[0]) },
        make("span", { className: `chip ${ahead}` }, scoreText(line, turn)), movesText(position, line.pv));
      return make("li", {}, button);
    }));

    if (!position.moves.length) this.#share = { w: 1, b: 0 }[result.winner] ?? 0.5;
    else if (best) this.#share = whiteShare(best, turn); // otherwise keep the last one until the engine has looked
    this.#find("evaluation").style.setProperty("--white", this.#share);
    this.#board.suggest(this.#arrows(lines));
    this.#showStatus();
  }

  /** An arrow for the best move, and thinner ones for others that are nearly as good. */
  #arrows(lines) {
    const shares = lines.map((line) => whiteShare(line, "w")); // as if White were to move, whoever is
    return lines.flatMap(({ pv }, i) => {
      const worse = Math.max(0, shares[0] - shares[i]);
      return worse < 0.1 ? [{ move: pv[0], best: i === 0, width: i === 0 ? 14 : 10 - 55 * worse }] : [];
    });
  }

  #showStatus() {
    const status = this.#find("status");
    status.textContent = this.#error || this.#notice || this.#statusText();
    status.classList.toggle("error", Boolean(this.#error));
  }

  #statusText() {
    const { position, result } = this.#line;
    const [best] = this.#lines;
    if (!position.moves.length || (result && !best)) return resultText(result);
    const side = position.turn === "w" ? "White" : "Black";
    if (this.#thinking) return `${side} to move, analysing…`;
    if (this.#stopped || !best) return `${side} to move, engine is off`;
    if (best.mate !== null) return `${side} to move, found mate`;
    if (best.depth === DEEPEST) return `${side} to move, nothing left to search`;
    return `${side} to move, ${this.#settings.finishedText}`;
  }
}
