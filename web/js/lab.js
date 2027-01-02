// The engine lab: what makes the engine fast and strong, with measurements. Some of them
// can be repeated on the visitor's own device. The others are from RESULTS.md.
import { EXPECTED_POSITIONS, countPositions, measureSpeed, measureStop, watchDelays } from "./benchmark.js";
import { make } from "./dom.js";
import { HAS_THREADS } from "./engine.js";
import { MAX_THREADS } from "./settings.js";

const MILLION = 1e6;

/** Million positions per second of the native program, by threads (Ryzen 7 6800HS with 8 cores). */
const NATIVE_SPEED = { 1: 2.84, 2: 5.64, 4: 11.37, 6: 17.35, 7: 20.05, 8: 22.63, 12: 28.15, 16: 32.95 };

/** Positions searched to look nine moves ahead in six test positions, after each of these was added. */
const FIRST_VERSION = 1_010_632_077;
const IDEAS = [
  {
    name: "Remember what was found",
    about: "Different orders of the same moves lead to the same position. A table keeps the result of each.",
    term: "transposition table",
    positions: 177_009_943,
  },
  {
    name: "Try promising moves first",
    about: "The sooner it finds a good move, the more of the others it can rule out after one reply.",
    term: "killer moves, history",
    positions: 94_357_294,
  },
  {
    name: "Look less far after unlikely moves",
    about: "If one of them turns out well after all, it looks again properly.",
    term: "late move reductions, principal variation search",
    positions: 4_967_074,
  },
  {
    name: "Skip a turn",
    about: "If a side would be winning even without making a move, the position needs no closer look.",
    term: "null-move pruning",
    positions: 2_592_512,
  },
  {
    name: "Guess the score",
    about: "It is rarely far from what it was one move ago, so it starts by looking only for scores near that.",
    term: "aspiration windows",
    positions: 2_488_731,
  },
  {
    name: "Leave out what is already decided",
    about: "Close to the end of a line, one quiet move won't save a lost position.",
    term: "futility and late move pruning",
    positions: 570_191,
  },
];

/** Ratings against Stockfish 19 at a set strength, at one second per move, on one thread. */
const VERSIONS = [
  { name: "First version", about: "in Python", rating: 1516, margin: 65 },
  { name: "Rewritten in C++", about: "the same search, 300 times faster", rating: 2035, margin: 108 },
  { name: "With the first five ideas above", about: "", rating: 2603, margin: 66 },
  { name: "With the last one", about: "and better use of its time", rating: 2703, margin: 68 },
];
const RATING_AXIS = { min: 1400, max: 2800, ticks: [1500, 2000, 2500] };

/** A bar in a table cell, with its value at the end. share: of the longest possible one. */
function bar(share, value) {
  const fill = make("span", { className: "fill" });
  fill.style.setProperty("--share", share);
  return make("td", { className: "bar" }, make("div", {}, fill, make("strong", {}, value)));
}

const cell = (text, className = "") => make("td", { className }, text);

const milliseconds = (ms) => `${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms`;

export class LabPage {
  #root;
  #test = null; // the AbortController of the test that is running

  constructor(root) {
    this.#root = root;
    this.#find("run").addEventListener("click", () => (this.#test ? this.#test.abort() : this.#run()));
    this.#showIdeas();
    this.#showVersions();
    setUpSlot(this.#find("slot"));
  }

  show() {}

  hide() {
    this.#test?.abort();
  }

  keyPressed() {
    return false;
  }

  #find(name) {
    return this.#root.querySelector(`[data-${name}]`);
  }

  // ---- The test on this device ----

  async #run() {
    const test = (this.#test = new AbortController());
    const { signal } = test;
    const progress = (text) => (this.#find("progress").textContent = text);
    const counts = [1, 2, 4, 8, 16, 32].filter((count) => count < MAX_THREADS).concat(MAX_THREADS);
    const speeds = [];
    this.#find("run").textContent = "Stop";
    this.#find("results").hidden = false;
    this.#find("checks").replaceChildren();
    this.#showSpeeds(counts, speeds);
    const stopWatching = watchDelays();
    try {
      for (const threads of counts) {
        progress(`Searching with ${threads} thread${threads > 1 ? "s" : ""}…`);
        speeds.push(await measureSpeed(threads, signal));
        this.#showSpeeds(counts, speeds);
      }
      progress("Stopping it in the middle of a search…");
      const stop = await measureStop(MAX_THREADS, signal);
      const delay = stopWatching();
      progress("Comparing it with the native program…");
      const positions = await countPositions(signal);
      progress("");
      this.#find("checks").replaceChildren(
        check(delay <= 50, milliseconds(delay), "was the longest this page took to react in 99 of 100 cases, while the engine was searching. The goal was at most 50 ms."),
        check(stop <= 100, milliseconds(stop), "was the longest it took to stop a search and be ready for the next. The goal was at most 100 ms."),
        check(positions === EXPECTED_POSITIONS, positions.toLocaleString("en"),
          positions === EXPECTED_POSITIONS
            ? "positions searched to look nine moves ahead, exactly as many as the native program. So it is the same engine, not a simpler one."
            : `positions searched to look nine moves ahead, but the native program searches ${EXPECTED_POSITIONS.toLocaleString("en")}.`),
      );
    } catch (error) {
      progress(signal.aborted ? "Stopped." : `The test failed (${error.message}).`);
    } finally {
      stopWatching();
      this.#test = null;
      this.#find("run").textContent = "Run it again";
    }
  }

  #showSpeeds(counts, speeds) {
    const longest = Math.max(...speeds, speeds[0] * counts.at(-1) * 0.7 || 1);
    this.#find("speeds").replaceChildren(...counts.map((threads, i) => {
      const speed = speeds[i];
      const row = make("tr", {}, make("th", { scope: "row" }, String(threads)));
      if (speed) {
        row.append(bar(speed / longest, `${(speed / MILLION).toFixed(1)}M`), cell(`${(speed / speeds[0]).toFixed(1)}×`));
      } else {
        row.append(bar(0, i === speeds.length ? "…" : ""), cell(""));
      }
      row.append(cell(NATIVE_SPEED[threads] ? `${NATIVE_SPEED[threads].toFixed(1)}M` : "–", "aside"));
      return row;
    }));
    const best = Math.max(...speeds);
    this.#find("headline").textContent = speeds.length === counts.length
      ? `Your device searches ${(best / MILLION).toFixed(1)} million positions per second`
      : "Testing your device…";
    this.#find("one-thread").hidden = HAS_THREADS;
  }

  // ---- What has been measured before ----

  #showIdeas() {
    const factors = IDEAS.map(({ positions }, i) => (IDEAS[i - 1]?.positions ?? FIRST_VERSION) / positions);
    const longest = Math.max(...factors);
    this.#find("ideas").replaceChildren(...IDEAS.map(({ name, about, term, positions }, i) =>
      make("tr", {},
        make("th", { scope: "row" }, make("strong", {}, name), make("span", {}, about), make("small", {}, term)),
        bar(factors[i] / longest, `${factors[i].toFixed(1)}×`),
        cell(positions.toLocaleString("en"), "aside"))));
  }

  #showVersions() {
    const { min, max, ticks } = RATING_AXIS;
    const place = (rating) => (rating - min) / (max - min);
    const marks = () => ticks.map((tick) => {
      const line = make("i", { className: "tick" });
      line.style.setProperty("--at", place(tick));
      return line;
    });
    this.#find("versions").replaceChildren(...VERSIONS.map(({ name, about, rating, margin }) => {
      const range = make("span", { className: "range" });
      range.style.setProperty("--from", place(rating - margin));
      range.style.setProperty("--to", place(rating + margin));
      const dot = make("span", { className: "dot" });
      dot.style.setProperty("--at", place(rating));
      return make("tr", {},
        make("th", { scope: "row" }, make("strong", {}, name), make("span", {}, about)),
        make("td", { className: "track" }, make("div", {}, ...marks(), range, dot)),
        make("td", {}, make("strong", {}, String(rating)), ` ± ${margin}`));
    }));
    this.#find("rating-axis").replaceChildren(...ticks.map((tick) => {
      const label = make("span", {}, String(tick));
      label.style.setProperty("--at", place(tick));
      return label;
    }));
  }
}

/** One finding of the test: whether it reached its goal, the number, and what it means. */
function check(passed, value, text) {
  return make("li", { className: passed ? "passed" : "failed" },
    make("span", { className: "mark", ariaLabel: passed ? "Passed" : "Failed", role: "img" }, passed ? "✓" : "✕"),
    make("p", {}, make("strong", {}, value), ` ${text}`));
}

/** Shows how one entry of the shared table survives two threads writing it at the same moment. */
function setUpSlot(root) {
  const find = (name) => root.querySelector(`[data-${name}]`);
  const A = { thread: "A", key: 0x7f3a, data: 0x0352 };
  const B = { thread: "B", key: 0x2c91, data: 0xb80e };
  const hex = (number) => number.toString(16).toUpperCase().padStart(4, "0");

  /** first, second: which thread's half ended up in each half of the entry. */
  function show(first, second) {
    const [check, { data }] = [first.key ^ first.data, second];
    const key = check ^ data;
    for (const [name, value, { thread }] of [["check", check, first], ["data", data, second]]) {
      find(name).textContent = hex(value);
      find(name).className = `half ${thread.toLowerCase()}`;
      find(`${name}-by`).textContent = `written by thread ${thread}`;
    }
    const owner = [A, B].find((one) => one.key === key);
    find("sum").textContent = `${hex(check)} xor ${hex(data)} = ${hex(key)}`;
    find("verdict").textContent = owner
      ? `That is the key of thread ${owner.thread}'s position, so the entry is whole and can be used.`
      : "That is the key of neither position, so the entry is ignored. Losing one costs a little work, but never gives a wrong move.";
    find("verdict").className = owner ? "good" : "bad";
  }
  find("in-turn").addEventListener("click", () => show(B, B));
  find("at-once").addEventListener("click", () => show(A, B));
  show(A, B);
}
