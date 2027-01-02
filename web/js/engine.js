// The engine, as the pages use it. It runs in the background (see engine-worker.js) and is
// controlled with UCI, the same text commands that the desktop game sends it.

/** Whether the engine can use several threads. Browsers only allow it with the headers in web/_headers. */
export const HAS_THREADS = globalThis.crossOriginIsolated === true && typeof SharedArrayBuffer === "function";

/** Reads an "info depth ..." line: one of the best moves found, and what the engine expects to follow. */
export function parseLine(text) {
  const words = text.split(" ");
  const after = (word, skip = 1) => words[words.indexOf(word) + skip];
  const score = Number(after("score", 2));
  return {
    number: words.includes("multipv") ? Number(after("multipv")) : 1, // 1 for the best move
    depth: Number(after("depth")),
    cp: after("score") === "cp" ? score : null, // hundredths of a pawn for the side to move, or null if it is mate
    mate: after("score") === "mate" ? score : null, // moves until mate, negative if the side to move is mated
    nodes: Number(after("nodes")), // positions searched so far, for all lines together
    nps: Number(after("nps")), // and per second
    ms: Number(after("time")),
    pv: words.slice(words.indexOf("pv") + 1), // moves in UCI notation
  };
}

export class Engine {
  #worker = null;
  #jobs = []; // what it has been asked and not answered yet, oldest first
  #options = {}; // what has been set so far
  #resources;

  /**
   * threads: how many to use. memory: for the engine's table of positions.
   * spare: for anything else it needs a lot of memory for. Both are in MB.
   */
  constructor({ threads, memory, spare = 0 }) {
    this.#resources = { threads: HAS_THREADS ? threads : 0, memory, spare };
  }

  /** Changes how much it may use. That means starting again, but only when it is next asked something. */
  use({ threads, memory }) {
    const wanted = { threads: HAS_THREADS ? threads : 0, memory, spare: 0 };
    if (wanted.threads === this.#resources.threads && wanted.memory === this.#resources.memory) return;
    this.close();
    this.#resources = wanted;
  }

  /**
   * Searches a position. Resolves to {move, opening}, or to null if it is cancelled.
   * startFen, moves: the position, as the game that led to it.
   * limit: e.g. "depth 20" or "movetime 1000". level: 0 for full strength.
   * onLines(lines): called with the best `lineCount` lines, whenever one of them changes.
   * onOpening(name): called once at the start, with "" if the opening has no name.
   */
  async search({ startFen, moves, limit, level = 0, lineCount = 1, book = false, onLines, onOpening }) {
    this.#setOptions({ Level: level, MultiPV: lineCount, OwnBook: book });
    const lines = [];
    let opening = "";
    const answer = await this.#ask([...position(startFen, moves), `go ${limit}`], "bestmove", (text) => {
      const name = openingName(text);
      if (name !== null) {
        opening = name;
        onOpening?.(name);
      } else if (text.startsWith("info depth ")) {
        const line = parseLine(text);
        lines[line.number - 1] = line;
        onLines?.(lines.filter(Boolean));
      }
    });
    return answer && { move: answer.split(" ")[1], opening };
  }

  /** The opening's name, "" if it has none, or null if this was cancelled. */
  async opening(startFen, moves) {
    const answer = await this.#ask(position(startFen, moves), "info string opening");
    return answer && openingName(answer);
  }

  /**
   * Searches six positions to this depth on one thread, as "chess-engine bench" does.
   * Resolves to {nodes, seconds}, or null if it is cancelled. Needs 64 MB to spare.
   */
  async bench(depth) {
    const answer = await this.#ask([`bench ${depth}`], "total");
    if (!answer) return null;
    const [, nodes, seconds] = answer.split(/\s+/);
    return { nodes: Number(nodes), seconds: parseFloat(seconds) };
  }

  /** Resolves when the engine has started. */
  ready() {
    return this.#ask(["isready"], "readyok");
  }

  /**
   * Clears what earlier searches have found. Without this, a weak level would play better
   * after the same engine has analysed the game.
   */
  forget() {
    this.cancel();
    if (this.#worker) this.#send("ucinewgame");
  }

  /** Gives up on everything that it is doing. */
  cancel() {
    const active = this.#jobs.filter((job) => !job.cancelled);
    if (!active.length) return;
    for (const job of active) {
      job.cancelled = true;
      job.resolve(null);
    }
    if (HAS_THREADS) this.#send("stop");
    else this.close(); // without threads, it doesn't read its messages during a search
  }

  close() {
    this.#worker?.terminate();
    this.#worker = null;
    for (const job of this.#jobs.splice(0)) job.resolve(null);
  }

  #start() {
    const worker = new Worker(new URL("engine-worker.js", import.meta.url), { type: "module" });
    const ifCurrent = (action) => (event) => worker === this.#worker && action(event);
    worker.onmessage = ifCurrent(({ data }) => (data.error ? this.#fail(data.error) : this.#read(data)));
    worker.onerror = ifCurrent((event) => this.#fail(event.message || "it could not be loaded"));
    worker.postMessage(this.#resources);
    this.#worker = worker;
    this.#options = {};
    if (HAS_THREADS) this.#setOptions({ Threads: this.#resources.threads });
  }

  #fail(message) {
    const jobs = this.#jobs.splice(0);
    this.close();
    for (const job of jobs) job.reject(new Error(message));
  }

  #send(command) {
    if (!this.#worker) this.#start();
    this.#worker.postMessage(command);
  }

  #setOptions(options) {
    if (!this.#worker) this.#start();
    for (const [name, value] of Object.entries(options)) {
      if (this.#options[name] === value) continue;
      this.#options[name] = value;
      this.#send(`setoption name ${name} value ${value}`);
    }
  }

  /** Sends commands. Resolves to the line that starts with `ending`; onText gets the ones before it. */
  #ask(commands, ending, onText = () => {}) {
    return new Promise((resolve, reject) => {
      this.#jobs.push({ ending, onText, resolve, reject, cancelled: false });
      for (const command of commands) this.#send(command);
    });
  }

  #read(text) {
    const job = this.#jobs[0]; // it answers in order
    if (!job) return;
    if (text.startsWith(job.ending)) {
      this.#jobs.shift();
      job.resolve(text); // changes nothing if the job was cancelled
    } else if (!job.cancelled) {
      job.onText(text);
    }
  }
}

const position = (startFen, moves) => [
  `position fen ${startFen}${moves.length ? ` moves ${moves.join(" ")}` : ""}`,
  "opening",
];

const openingName = (text) => (text.startsWith("info string opening") ? text.slice("info string opening".length).trim() : null);
