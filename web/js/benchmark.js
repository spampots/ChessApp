// Measures the engine on the visitor's own device, for the engine lab.
import { Engine } from "./engine.js";

const MEMORY = 64; // MB, as in RESULTS.md
const SEARCH_MS = 400; // for each position
const STOPS = 5;
const TIMER_MS = 5;
const BENCH_DEPTH = 9;

/** From different stages of a game. The same as in "chess-engine bench" (cpp/src/uci.cpp). */
const POSITIONS = [
  "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
  "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
  "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
  "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
];

/** The positions that "chess-engine bench 9" searches. The same program must search as many anywhere. */
export const EXPECTED_POSITIONS = 570_191;

/** Runs a measurement with an engine of its own, and closes that afterwards, whatever happens. */
async function withEngine(resources, signal, measure) {
  const engine = new Engine(resources);
  const close = () => engine.close();
  signal.addEventListener("abort", close);
  try {
    await engine.ready();
    signal.throwIfAborted();
    return await measure(engine);
  } finally {
    signal.removeEventListener("abort", close);
    close();
  }
}

/** How many positions it searches per second with this many threads. */
export function measureSpeed(threads, signal) {
  return withEngine({ threads, memory: MEMORY }, signal, async (engine) => {
    let [nodes, ms] = [0, 0];
    for (const startFen of POSITIONS) {
      let last;
      const onLines = ([line]) => (last = line);
      await engine.search({ startFen, moves: [], limit: `movetime ${SEARCH_MS}`, onLines });
      signal.throwIfAborted();
      nodes += last.nodes;
      ms += last.ms;
    }
    return (nodes / ms) * 1000;
  });
}

/** The longest time, in ms, from telling it to stop until it is ready for the next command. */
export function measureStop(threads, signal) {
  return withEngine({ threads, memory: MEMORY }, signal, async (engine) => {
    let longest = 0;
    for (let i = 0; i < STOPS; i++) {
      engine.search({ startFen: POSITIONS[1], moves: [], limit: "movetime 60000" });
      await new Promise((resolve) => setTimeout(resolve, 150));
      signal.throwIfAborted();
      const before = performance.now();
      engine.cancel();
      await engine.ready();
      longest = Math.max(longest, performance.now() - before);
    }
    return longest;
  });
}

/** How many positions "bench 9" searches here. */
export function countPositions(signal) {
  return withEngine({ threads: 1, memory: 1, spare: MEMORY }, signal, async (engine) => {
    const answer = await engine.bench(BENCH_DEPTH);
    signal.throwIfAborted();
    return answer.nodes;
  });
}

/**
 * Watches how quickly the page reacts. It asks for a short timer again and again, and notes
 * how late each one is, because a click would have had to wait as long. Returns a function
 * that ends this and returns the delay, in ms, that 99 of 100 stayed within. The longest one
 * says little about the page: now and then the system runs something else for a moment.
 */
export function watchDelays() {
  const delays = [];
  let timer;
  const wait = () => {
    const due = performance.now() + TIMER_MS;
    timer = setTimeout(() => {
      delays.push(Math.max(0, performance.now() - due));
      wait();
    }, TIMER_MS);
  };
  wait();
  return () => {
    clearTimeout(timer);
    return delays.sort((a, b) => a - b)[Math.floor(delays.length * 0.99)] ?? 0;
  };
}
