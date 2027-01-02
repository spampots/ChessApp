// Uses the website like a visitor would, in a real browser without a window (see browser.mjs).
//
//     node tests/web_pages.mjs http://localhost:8000/
//
// test_web.py runs this with the headers that browsers need to allow threads, and without them.
// Everything has to work either way. Ends with the code 3 if there is no browser to use.
import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { CHROME, startBrowser } from "./browser.mjs";

if (!CHROME) process.exit(3);

const SITE = process.argv[2];
const PHONE = { width: 390, height: 844, mobile: true };
let browser;
before(async () => (browser = await startBrowser()));
after(() => browser.close());

/** A test that starts on one of the site's pages. The page must not report any errors. */
function visit(name, hash, steps, size) {
  test(name, async () => {
    const page = await browser.open(`${SITE}#${hash}`, size);
    try {
      await page.until((id) => document.querySelector(`#${id}`)?.checkVisibility(), hash);
      await steps(page);
      assert.deepEqual(page.problems, []);
    } finally {
      await page.close();
    }
  });
}

const square = (name) => `main > :not([hidden]) [data-square=${name}]`;
const MOVES = "main > :not([hidden]) .rows > :not(.number)";
const moves = (page) => page.texts(MOVES);
const waitForMoves = (page, count) => page.until((found, n) => document.querySelectorAll(found).length === n, MOVES, count);
const waitForStatus = (page, text) =>
  page.until((wanted) => document.querySelector("main > :not([hidden]) [data-status]").textContent.includes(wanted), text);
const waitForLines = (page, count = 3) =>
  page.until((n) => document.querySelectorAll("#analysis .lines li").length === n, count);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Waits until the processor rests. At first the browser is still busy itself, but not for long. */
async function waitForRest() {
  for (let i = 0; i < 20; i++) {
    if ((await browser.work(500)) < 0.15) return;
  }
  assert.fail("the engine should have stopped");
}

/** Plays a move on the board by clicking. */
async function play(page, start, end) {
  await page.click(square(start));
  await page.click(square(end));
}

/** Loads a position or a game into the analysis board by pasting it. */
async function paste(page, text) {
  await page.click("#analysis [data-load]");
  await page.until(() => document.activeElement.id === "load-text");
  await page.type(text);
  await page.click("#load .main");
}

/** Takes the place of the system's dialog for saving a file. Returns a function that gives what has been saved. */
async function catchSaving(page) {
  await page.run(() => {
    window.saved = "";
    window.showSaveFilePicker = async ({ suggestedName }) => ({
      name: suggestedName,
      createWritable: async () => ({ write: async (text) => (window.saved += text), close: async () => {} }),
    });
  });
  return () => page.until(() => window.saved);
}

// ---- Playing ----

visit("play White, and take a move back", "play", async (page) => {
  await page.click(".setup .main");
  await page.click(square("e2"));
  assert.equal(await page.run(() => document.querySelectorAll("#play .square.quiet").length), 2); // e3 and e4
  const before = Date.now();
  await page.click(square("e4"));
  await waitForMoves(page, 2);
  assert.ok(Date.now() - before >= 1000, "the engine takes at least a second over every move");
  await waitForStatus(page, "Your turn");
  await page.click("[data-undo]");
  await waitForMoves(page, 0);
  await page.drag(square("g1"), square("f3"));
  await waitForMoves(page, 2);
  assert.equal((await moves(page))[0], "Nf3");
});

visit("play Black, and come back later", "play", async (page) => {
  await page.click("[name=humans][value=b] + span");
  await page.click("[name=level][value='1'] + span");
  await page.click(".setup .main");
  await waitForMoves(page, 1);
  const [a1, h8] = await page.run(() => ["a1", "h8"].map((name) => document.querySelector(`#play [data-square=${name}]`).getBoundingClientRect().top));
  assert.ok(h8 > a1, "Black sits at the bottom");
  assert.match(await page.text("#play [data-top]"), /Beginner/);
  const played = await moves(page);
  await page.send("Page.reload");
  await waitForMoves(page, 1);
  assert.deepEqual(await moves(page), played);
  await play(page, "a7", "a6");
  await waitForMoves(page, 3);
});

visit("watch the engine play itself, and pause it", "play", async (page) => {
  await page.click("[name=humans][value=''] + span");
  await page.click(".setup .main");
  const before = Date.now();
  await waitForMoves(page, 3);
  assert.ok(Date.now() - before > 2500, "the engine takes at least a second over every move");
  await page.click("[data-pause]");
  const paused = (await moves(page)).length;
  await sleep(1500);
  assert.equal((await moves(page)).length, paused);
  await page.send("Page.reload");
  await waitForStatus(page, "Paused"); // it doesn't go on without being asked
  await page.click("[data-pause]");
  await waitForMoves(page, paused + 1);
});

visit("play on from a position, win, and save the game", "analysis", async (page) => {
  const fen = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1";
  await paste(page, fen);
  await page.click("#analysis [data-play]");
  await page.until(() => document.querySelector("#play h1")?.textContent === "Play from this position");
  await page.click(".setup .main");
  await play(page, "a1", "a8");
  await waitForStatus(page, "White wins by checkmate");
  const saved = await catchSaving(page);
  await page.click("#play [data-save]");
  const text = await saved();
  assert.ok(text.includes(`[FEN "${fen}"]`) && text.includes("1. Ra8# 1-0"), text);
  await waitForStatus(page, "Saved as Chess");

  await page.click("[data-new]");
  await page.click("[data-back]");
  await waitForStatus(page, "White wins by checkmate");
  await page.click("[data-analyse]");
  await page.until(() => document.querySelector("#analysis [data-score]")?.textContent === "1–0");
});

visit("play by touch", "play", async (page) => {
  await page.click(".setup .main");
  await page.touch(square("d2"));
  await page.touch(square("d4"));
  await waitForMoves(page, 2);
  const before = await page.run(() => scrollY);
  await page.touch(square("g1"), square("f3"));
  await waitForMoves(page, 4);
  assert.deepEqual((await moves(page)).filter((_, i) => i % 2 === 0), ["d4", "Nf3"]);
  assert.equal(await page.run(() => scrollY), before); // dragging a piece doesn't scroll the page
}, PHONE);

// ---- The board ----

visit("castling, en passant and promotion", "analysis", async (page) => {
  await paste(page, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1");
  await page.drag(square("e1"), square("g1"));
  await play(page, "e8", "c8");
  assert.deepEqual(await moves(page), ["O-O", "O-O-O"]);
  const name = (place) => page.run((found) => document.querySelector(found).getAttribute("aria-label"), square(place));
  assert.deepEqual([await name("f1"), await name("d8")], ["f1, white rook", "d8, black rook"]);

  await paste(page, "4k3/8/8/8/3p4/8/4P3/4K3 w - - 0 1");
  await play(page, "e2", "e4");
  await page.drag(square("d4"), square("e3"));
  assert.deepEqual(await moves(page), ["e4", "dxe3"]);
  assert.equal(await name("e4"), "e4"); // the pawn is gone

  await paste(page, "8/P6k/8/8/8/8/8/K7 w - - 0 1");
  await play(page, "a7", "a8");
  await page.click(".promotion [alt=knight]");
  assert.deepEqual(await moves(page), ["a8=N"]);
  await page.click("#analysis [data-previous]");
  await page.drag(square("a7"), square("a8"));
  await page.until(() => document.querySelector(".promotion"));
  await page.key("Escape");
  assert.equal(await page.run(() => document.querySelector(".promotion")), null);
  await play(page, "a7", "a8");
  await page.click(square("h1")); // beside the pieces to choose from
  assert.equal(await page.run(() => document.querySelector(".promotion")), null);
  assert.equal(await name("a7"), "a7, white pawn");
});

visit("moving pieces with the keyboard", "analysis", async (page) => {
  await page.run(() => document.querySelector("#analysis [tabindex='0'][data-square]").focus()); // as Tab would
  const press = async (key, times = 1) => {
    for (let i = 0; i < times; i++) await page.key(key);
  };
  await press("ArrowRight", 4); // from a8 to e8
  await press("ArrowDown", 6);
  await press("Enter");
  await press("ArrowUp", 2);
  await press(" ");
  assert.deepEqual(await moves(page), ["e4"]);

  await page.run(() => document.activeElement.blur()); // now the keys belong to the whole page
  await page.key("ArrowLeft");
  assert.equal(await page.run((found) => document.querySelector(found).ariaCurrent, MOVES), null);
  await page.key("End");
  assert.equal(await page.run((found) => document.querySelector(found).ariaCurrent, MOVES), "true");
  await page.key("f");
  assert.ok(await page.run(() => document.querySelector("#analysis").classList.contains("flipped")));
});

visit("drawing arrows", "analysis", async (page) => {
  const drawn = () => page.run(() => [...document.querySelectorAll("#analysis .drawn")].map((shape) => shape.tagName));
  await page.drag(square("g1"), square("f3"), "right");
  await page.click(square("e5"), "right");
  assert.deepEqual(await drawn(), ["polygon", "circle"]);
  await page.drag(square("g1"), square("f3"), "right"); // the same again removes it
  assert.deepEqual(await drawn(), ["circle"]);
  await page.click(square("d5"));
  assert.deepEqual(await drawn(), []);

  await page.drag(square("g1"), "nav", "right"); // let go outside the board, it is gone
  await page.mouse("mouseMoved", await page.middle(square("f3")));
  assert.deepEqual(await drawn(), []);

  const [start, end] = [await page.middle(square("e2")), await page.middle(square("e4"))];
  await page.mouse("mousePressed", start);
  await page.mouse("mouseMoved", end);
  await page.mouse("mousePressed", end, "right"); // puts back the piece that the left button holds
  await page.mouse("mouseReleased", end, "right");
  await page.mouse("mouseReleased", end);
  assert.deepEqual(await moves(page), []);
});

// ---- Analysis ----

visit("analyse, stop, and play the move it suggests", "analysis", async (page) => {
  await waitForLines(page);
  assert.ok(await page.run(() => document.querySelectorAll("#analysis .arrows .best").length === 1));
  await page.click("[data-toggle]");
  await waitForStatus(page, "engine is off");
  const [score, work, [best]] = [await page.text("[data-score]"), await page.text("#analysis .work"), await page.texts(".lines button")];
  assert.match(score, /^[+−]\d\.\d\d$/);
  assert.match(work, /^Depth \d+ · .+ positions · .+\/s$/);
  await waitForRest();
  assert.equal(await page.text("#analysis .work"), work); // and what it found is still there

  await page.click("[data-toggle]");
  await waitForStatus(page, "analysing");
  await page.click(".lines button");
  await waitForMoves(page, 1);
  assert.match(best, /^[+−]\d\.\d\d1\. /);

  await paste(page, "3qk3/8/8/8/8/8/8/4K3 b - - 0 1"); // the score is White's, whoever is to move
  await waitForLines(page);
  await page.until(() => /^−/.test(document.querySelector("[data-score]").textContent));
});

visit("stop at a fixed depth, and keep the settings", "analysis", async (page) => {
  await page.click("#open-settings");
  await page.click("[name=analysis][value=depth] + span");
  await page.run(() => document.querySelector("[data-amount]").focus());
  await page.key("Home"); // the lowest value
  await page.click("[name=preset][value=Eco] + span");
  await page.click("#settings .done .button");
  await waitForStatus(page, "reached depth 5");
  assert.equal((await page.texts(".lines li")).length, 3);

  await page.send("Page.reload");
  await waitForStatus(page, "reached depth 5");
  await page.click("#open-settings");
  const checked = await page.run(() => [...document.querySelectorAll("#settings :checked")].map(({ value }) => value));
  assert.deepEqual(checked, ["Eco", "16", "depth"]);
  const hasThreads = await page.run(() => crossOriginIsolated);
  assert.equal(await page.run(() => document.querySelector("[data-threads]").disabled), !hasThreads);
  if (hasThreads) {
    await page.click("[name=preset][value=Performance] + span");
    assert.ok(await page.run(() => document.querySelector("[data-threads]").value > 1));
    await page.key("Escape");
    await waitForStatus(page, "reached depth 5");
  }
});

visit("rest while nobody is looking", "analysis", async (page) => {
  const look = (hidden) => page.run((value) => {
    Object.defineProperty(document, "hidden", { value, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
  await waitForLines(page);
  await look(true);
  await waitForRest();
  const before = await page.text("#analysis .work");
  await look(false);
  await page.until((old) => ![old, ""].includes(document.querySelector("#analysis .work").textContent), before);
});

visit("recover when the engine stops working", "play", async (page) => {
  await page.run(() => {
    const { Worker } = window;
    window.Worker = class {
      postMessage() {
        setTimeout(() => this.onerror({ message: "out of memory" }));
      }
      terminate() {
        window.Worker = Worker; // the next one works
      }
    };
  });
  await page.click("[name=humans][value=b] + span");
  await page.click(".setup .main");
  await waitForStatus(page, "The engine stopped working (out of memory)");
  await page.click("[data-retry]");
  await waitForMoves(page, 1);
});

// ---- Loading and saving ----

const GAMES = `[Event "First"]
[White "Anna"]
[Black "Ben"]
[Result "1-0"]

1. e4 e5 2. Bc4 {a "comment"} Nc6 (2... Nf6 3. d3) 3. Qh5 Nf6?? 4. Qxf7# 1-0

[Event "Second"]
[White "Zoë"]
[Black "?"]
[Result "1/2-1/2"]

1. d4 d5 2. c4 1/2-1/2
`;

visit("load one of several games from a file", "analysis", async (page) => {
  const folder = await mkdtemp(join(tmpdir(), "chess-test-"));
  try {
    await writeFile(join(folder, "games.pgn"), Buffer.from(GAMES, "latin1")); // as older programs write them
    await page.click("#analysis [data-load]");
    await page.chooseFile("#load [data-file]", join(folder, "games.pgn"));
    await page.until(() => document.querySelectorAll("#load .games li").length === 2);
    assert.deepEqual(await page.texts("#load .games strong"), ["Anna – Ben", "Zoë – ?"]);
    await page.click("#load .games li:first-child button");
    await waitForMoves(page, 7);
    await waitForStatus(page, "Anna – Ben");
    await page.click("#analysis [data-last]");
    await page.until(() => document.querySelector("#analysis [data-score]").textContent === "1–0");
    await waitForStatus(page, "White wins by checkmate");

    await page.saveDownloads(folder);
    await page.run(() => (window.showSaveFilePicker = undefined)); // as in browsers that don't have it
    await page.click("#analysis [data-save]");
    await waitForStatus(page, "Downloaded as Chess");
    let name;
    while (!name) name = (await readdir(folder)).find((one) => /^Chess .*\.pgn$/.test(one));
    const text = await readFile(join(folder, name), "utf8");
    assert.ok(text.includes('[White "Anna"]') && text.includes("1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0"), text);
  } finally {
    await rm(folder, { recursive: true, force: true });
  }
});

visit("say what is wrong with something that can't be loaded", "analysis", async (page) => {
  await page.click("#analysis [data-load]");
  const attempt = async (text) => {
    await page.run(() => (document.querySelector("#load-text").value = ""));
    await page.run(() => document.querySelector("#load-text").focus());
    if (text) await page.type(text);
    await page.key("Enter");
    return page.until(() => document.querySelector("#load [data-error]").textContent);
  };
  assert.match(await attempt(""), /there is nothing in it/);
  assert.match(await attempt("hello"), /there are no moves in it/);
  assert.match(await attempt("1. e4 e5 2. Ke3"), /2\. Ke3 isn't a possible move/);
  assert.match(await attempt("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1"), /side to move/);
  assert.match(await attempt("8/8/8/8/8/8/8/8 w - - 0 1"), /king/);
  await page.click("#load [data-examples] button:nth-child(4)");
  await waitForStatus(page, "analysing");
  await page.until(() => document.querySelector("#analysis [data-score]").textContent === "M3");
});

visit("know the opening, and copy the position", "analysis", async (page) => {
  await page.run(() => (navigator.clipboard.writeText = async (text) => (window.copied = text)));
  await paste(page, "1. e4 e5 2. Nf3 Nc6 3. Bc4");
  await page.key("End");
  await page.until(() => document.querySelector("#analysis .opening")?.textContent === "Italian Game");
  await page.click("#analysis [data-copy]");
  await waitForStatus(page, "FEN copied");
  assert.equal(await page.run(() => window.copied), "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3");
});

// ---- The engine lab ----

visit("the same engine as the native one", "lab", async (page) => {
  await page.click("[data-run]");
  const checks = await page.until(() => {
    const found = [...document.querySelectorAll("#lab [data-checks] strong")];
    return found.length === 3 && found.map((one) => one.textContent);
  });
  assert.equal(checks[2], "570,191"); // the positions that "chess-engine bench 9" searches
  await page.click("[data-at-once]");
  assert.match(await page.text("[data-verdict]"), /neither position/);
  await page.click("[data-in-turn]");
  assert.match(await page.text("[data-verdict]"), /thread B's position/);
});
