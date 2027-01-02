// Runs the engine away from the page's own thread, so that the page never has to wait for it.
//
// The first message says how to start it: {threads, memory, spare}, where 0 threads means
// the version for browsers without them. Every later message is a UCI command. It answers
// with the engine's lines of text, or with {error} if the engine has stopped working.

const PAGE = 64 * 1024; // WebAssembly counts memory in these
const MB = 1024 * 1024;

let engine; // a promise of the function that carries out a command

async function start({ threads, memory, spare }) {
  const { default: create } = await import(threads ? "../engine/engine-threads.js" : "../engine/engine-single.js");
  // The table of positions, the rest of the engine, and what each thread needs. It can do
  // with 3 MB and 1 MB per thread.
  const pages = ((memory + spare + 8 + 1.5 * threads) * MB) / PAGE;
  const module = await create({
    poolSize: threads,
    wasmMemory: new WebAssembly.Memory({ initial: pages, maximum: pages, shared: threads > 0 }),
    print: (line) => postMessage(line),
    printErr: (line) => console.error(line),
  });
  module.ccall("start", null, ["number"], [memory]);
  return (command) => module.ccall("send", null, ["string"], [command]);
}

onmessage = async ({ data }) => {
  try {
    if (engine) (await engine)(data);
    else await (engine = start(data));
  } catch (error) {
    postMessage({ error: String(error?.message ?? error) });
  }
};
