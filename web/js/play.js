// The page for playing a game against the engine, or watching it play itself.
import { Board } from "./board.js";
import { load, make, store, throttle } from "./dom.js";
import { savePgn } from "./files.js";
import { workText } from "./format.js";
import { Game, LEVELS, resultText } from "./game.js";
import { MoveList } from "./moves.js";
import { pgn } from "./notation.js";
import { Position, other } from "./rules.js";

// The engine takes at least this long over every move, so that a game has a steady pace.
// Its answer is often ready at once: at the easy levels, from the book and in endgames.
const MOVE_MS = 1000;
const NOTICE_MS = 4000;
const REFRESH_MS = 100; // nobody can read faster-changing numbers

export class PlayPage {
  #root;
  #engine;
  #board;
  #moveList;
  #setup; // the form for choosing a level and a side
  #game = null;
  #settingUp = true; // the form is shown instead of the game
  #offered = null; // a position from the analysis board to play from: {start, moves, position}
  #visible = false;
  #paused = false; // only possible when the engine plays itself
  #turn = 0; // changes whenever the engine should forget about the move it is working on
  #work = ""; // what the engine said about its last move
  #notice = ""; // a short message that disappears again
  #error = "";

  /** onAnalyse(game, flipped): called to open the analysis board with the game so far. */
  constructor(root, engine, onAnalyse) {
    this.#root = root;
    this.#engine = engine;
    this.#board = new Board(this.#find("board"), (move) => this.#play(move));
    this.#moveList = new MoveList(this.#find("moves"));
    this.#setUpForm();

    const actions = {
      undo: () => this.#undo(),
      pause: () => this.#pause(),
      flip: () => this.#flip(),
      analyse: () => onAnalyse(this.#game, this.#board.flipped),
      save: () => this.#savePgn(),
      new: () => this.#openSetup(),
      retry: () => this.#continue(),
    };
    for (const [name, action] of Object.entries(actions)) this.#find(name).addEventListener("click", action);

    const saved = load("game");
    if (saved) this.#restore(saved);
  }

  show() {
    this.#visible = true;
    this.#engine.forget(); // what it found while analysing would help the weak levels
    this.#continue();
  }

  hide() {
    this.#visible = false;
    this.#interrupt();
  }

  keyPressed(key) {
    if (key === "f") this.#flip();
    else if (key === "Escape") this.#board.letGo();
    else if (key === "ArrowLeft" && !this.#settingUp) this.#undo();
    else return false;
    return true;
  }

  /** Asks who should play from the position on the analysis board. */
  offer(line, flipped) {
    const moves = line.moves.slice(0, line.cursor);
    this.#offered = { startFen: line.start.fen, moves, position: line.position, lastMove: line.lastMove };
    this.#board.flipped = flipped;
    this.#setup.elements.humans.value = line.position.turn;
    this.#settingUp = true;
  }

  #find(name) {
    return this.#root.querySelector(`[data-${name}]`);
  }

  // ---- Choosing a level and a side ----

  #setUpForm() {
    this.#setup = this.#find("setup");
    this.#find("levels").append(...LEVELS.map(({ name, level, rating }) => {
      const input = make("input", { type: "radio", name: "level", value: level, defaultChecked: level === 2 });
      return make("label", { className: "choice" }, input, make("span", {}, make("strong", {}, name), rating));
    }));
    this.#setup.addEventListener("submit", (event) => {
      event.preventDefault();
      this.#start();
    });
    this.#setup.addEventListener("input", ({ target }) => {
      if (target.name === "humans" && !this.#offered) this.#board.flipped = target.value === "b";
    });
    this.#find("back").addEventListener("click", () => this.#closeSetup());
    this.#find("beginning").addEventListener("click", () => {
      this.#offered = null;
      this.#show();
    });
  }

  #start() {
    const { level, humans } = this.#setup.elements;
    const { startFen, moves } = this.#offered ?? {};
    this.#game = new Game({ humans: humans.value, level: Number(level.value), startFen, moves });
    if (humans.value) this.#board.flipped = humans.value === "b";
    this.#paused = false;
    this.#work = "";
    this.#closeSetup();
  }

  #openSetup() {
    this.#interrupt();
    this.#settingUp = true;
    this.#show();
  }

  #closeSetup() {
    this.#settingUp = false;
    this.#offered = null;
    this.#save();
    this.#engine.forget();
    this.#continue();
  }

  // ---- Playing ----

  #play(move) {
    this.#game.play(move);
    this.#save();
    this.#continue();
  }

  #interrupt() {
    this.#turn += 1;
    this.#engine.cancel();
  }

  /** Shows the game as it is now, and lets the engine move if it is its turn. */
  async #continue() {
    this.#interrupt();
    this.#error = "";
    this.#show();
    const game = this.#game;
    if (!this.#visible || this.#settingUp) return;

    const turn = this.#turn;
    const request = { startFen: game.start.fen, moves: game.moves };
    const nameOpening = (name) => {
      game.opening = name;
      this.#showMoves();
    };
    try {
      if (!game.engineToMove() || this.#paused) {
        const name = await this.#engine.opening(request.startFen, request.moves);
        if (turn === this.#turn) nameOpening(name);
        return;
      }
      this.#work = "";
      const showStatus = throttle(() => turn === this.#turn && this.#showStatus(), REFRESH_MS);
      const [answer] = await Promise.all([
        this.#engine.search({
          ...request,
          limit: `movetime ${MOVE_MS}`,
          level: game.level,
          book: true,
          onOpening: nameOpening,
          onLines: ([line]) => {
            this.#work = workText(line);
            showStatus();
          },
        }),
        new Promise((resolve) => setTimeout(resolve, MOVE_MS)),
      ]);
      if (turn !== this.#turn) return;
      this.#work ||= "From its opening book";
      this.#play(answer.move);
    } catch (error) {
      if (turn !== this.#turn) return;
      this.#error = `The engine stopped working (${error.message})`;
      this.#show();
    }
  }

  // ---- The buttons ----

  #undo() {
    if (!this.#game.canUndo()) return;
    this.#game.undo();
    this.#work = "";
    this.#save();
    this.#continue();
  }

  #pause() {
    this.#paused = !this.#paused;
    this.#continue();
  }

  #flip() {
    this.#board.flipped = !this.#board.flipped;
    this.#save();
    this.#show();
  }

  async #savePgn() {
    const game = this.#game;
    const date = new Date().toLocaleDateString("sv").replaceAll("-", "."); // 2027.01.31
    const tags = { Event: "Chess", Date: date, ...game.pgnTags() };
    this.#notify(await savePgn(pgn(game.notation, tags, game.pgnResult(), game.start)));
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
    if (this.#game) store("game", { ...this.#game.saved(), flipped: this.#board.flipped });
  }

  #restore({ flipped, ...saved }) {
    try {
      this.#game = Game.restore(saved);
    } catch {
      return; // not a game that this version of the page understands
    }
    this.#board.flipped = flipped;
    this.#settingUp = false;
    this.#paused = this.#game.humans === ""; // it shouldn't start playing itself without being asked
    const { level, humans } = this.#setup.elements;
    level.value = this.#game.level;
    humans.value = this.#game.humans;
  }

  // ---- Showing ----

  #show() {
    const game = this.#game;
    this.#setup.hidden = !this.#settingUp;
    this.#find("game").hidden = this.#settingUp;
    if (this.#settingUp) {
      this.#board.show(this.#offered?.position ?? new Position(), { lastMove: this.#offered?.lastMove });
      this.#find("title").textContent = this.#offered ? "Play from this position" : "Play the engine";
      this.#find("back").hidden = !game;
      this.#find("beginning").hidden = !this.#offered;
      return;
    }
    this.#board.show(game.position, { lastMove: game.lastMove, movable: game.humanToMove() });
    const bottom = this.#board.flipped ? "b" : "w";
    this.#showPlayer(this.#find("top"), other(bottom));
    this.#showPlayer(this.#find("bottom"), bottom);
    this.#find("undo").hidden = !game.humans;
    this.#find("undo").disabled = !game.canUndo();
    this.#find("pause").hidden = Boolean(game.humans);
    this.#find("pause").disabled = Boolean(game.result);
    this.#find("pause").textContent = this.#paused ? "Continue" : "Pause";
    this.#find("save").disabled = !game.moves.length;
    this.#showMoves();
    this.#showStatus();
  }

  #showMoves() {
    this.#moveList.show(this.#game, this.#game.moves.length - 1, this.#game.opening);
  }

  /** A card with the player's name, the pieces they have taken and how far they are ahead. */
  #showPlayer(card, side) {
    const game = this.#game;
    const level = game.engineLevel(side);
    const lead = game.lead(side);
    card.classList.toggle("to-move", !game.result && game.position.turn === side);
    card.replaceChildren(
      make("img", { className: `portrait ${side === "w" ? "white" : "black"}`, src: `pieces/${side}K.svg`, alt: side === "w" ? "White" : "Black" }),
      make("div", {},
        make("p", {}, make("strong", {}, level?.name ?? "You"), make("span", {}, level?.rating ?? "")),
        make("div", { className: "captured" },
          ...game.capturedBy(side).map((piece) => make("img", { src: `pieces/${piece}.svg`, alt: "" })))),
      make("span", { className: "lead" }, lead > 0 ? `+${lead}` : ""),
    );
  }

  #showStatus() {
    const status = this.#find("status");
    const over = this.#game.result && !this.#notice;
    status.textContent = this.#error || this.#notice || this.#statusText();
    status.classList.toggle("over", Boolean(over));
    status.classList.toggle("error", Boolean(this.#error));
    this.#find("work").textContent = this.#work;
    this.#find("retry").hidden = !this.#error;
  }

  #statusText() {
    const game = this.#game;
    if (game.result) return resultText(game.result);
    if (this.#paused) return "Paused";
    if (game.humanToMove()) return game.position.inCheck ? "Your turn, you are in check" : "Your turn";
    if (game.humans) return "Thinking…";
    return `${game.position.turn === "w" ? "White" : "Black"} is thinking…`;
  }
}
