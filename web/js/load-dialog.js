// The dialog for loading a position or a game into the analysis board.
import { make } from "./dom.js";
import { readText } from "./files.js";
import { Analysis, inSlices, playersText } from "./game.js";
import { readPgn } from "./notation.js";
import { START_FEN } from "./rules.js";

const MAX_LISTED = 500; // games in one file to choose from

/** For visitors who have nothing at hand. */
const EXAMPLES = [
  { name: "Starting position", text: START_FEN },
  {
    name: "Deep Blue beats Kasparov, 1997",
    text: `[Event "Rematch, game 6"] [Date "1997.05.11"] [White "Deep Blue"] [Black "Kasparov"] [Result "1-0"]
      1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Nd7 5. Ng5 Ngf6 6. Bd3 e6 7. N1f3 h6 8. Nxe6 Qe7 9. O-O fxe6
      10. Bg6+ Kd8 11. Bf4 b5 12. a4 Bb7 13. Re1 Nd5 14. Bg3 Kc8 15. axb5 cxb5 16. Qd3 Bc6 17. Bf5 exf5
      18. Rxe7 Bxe7 19. c4 1-0`,
  },
  {
    name: "The Opera Game, 1858",
    text: `[Event "Opera house"] [Site "Paris"] [Date "1858.??.??"] [White "Morphy"] [Black "Duke of Brunswick and Count Isouard"] [Result "1-0"]
      1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5
      10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8
      17. Rd8# 1-0`,
  },
  { name: "White mates in three", text: "r5rk/5p1p/5R2/4B3/8/8/7P/7K w - - 0 1" },
];

/** Whether the first word is a board with its 8 ranks. */
const isFen = (text) => text.match(/\S+/)?.[0].split("/").length === 8;

/**
 * Connects the dialog in index.html. onLoad(line): called with the Analysis that was loaded.
 * Returns a function that opens it.
 */
export function setUpLoadDialog(dialog, onLoad) {
  const find = (name) => dialog.querySelector(`[data-${name}]`);
  const [text, file, error] = [find("text"), find("file"), find("error")];
  let latest = 0; // counts attempts to load something, because only the last one matters

  function choose(games) {
    find("enter").hidden = Boolean(games);
    find("choose").hidden = !games;
    find("games").replaceChildren(...(games ?? []).slice(0, MAX_LISTED).map((game) => {
      const { tags } = game;
      const about = [tags.Event, tags.Date].map((value) => value?.replace(/^[?.]+$|\.\?\?/g, "")).filter(Boolean);
      return make("li", {}, make("button", { type: "button", className: "button", onclick: () => attempt(() => Analysis.fromPgn(game)) },
        make("span", {}, make("strong", {}, playersText(tags) || "Unknown players"), about.join(" · ")),
        make("span", {}, tags.Result ?? "")));
    }));
    find("count").textContent = games?.length > MAX_LISTED ? `The first ${MAX_LISTED} of ${games.length} games` : "";
  }

  /** Loads the Analysis that `read` returns, lets the visitor choose from several games, or says what is wrong. */
  async function attempt(read) {
    const number = ++latest;
    error.textContent = "";
    try {
      const found = await read();
      if (number !== latest) return;
      if (Array.isArray(found)) {
        choose(found);
      } else {
        dialog.close();
        onLoad(found);
      }
    } catch (problem) {
      if (number === latest) error.textContent = `This can't be loaded: ${problem.message}`;
    }
  }

  /** content: text, or a promise of it. */
  function read(content) {
    return attempt(async () => {
      content = await content;
      if (!content.trim()) throw new Error("there is nothing in it");
      if (isFen(content)) return new Analysis(content.trim().replace(/\s+/g, " "));
      const games = [];
      await inSlices(readPgn(content), (game) => games.push(game));
      if (games.length === 1) return Analysis.fromPgn(games[0]);
      if (!games.length) throw new Error("there is no game in it");
      return games;
    });
  }

  find("examples").append(...EXAMPLES.map(({ name, text: content }) =>
    make("button", { type: "button", className: "button", onclick: () => read(content) }, name)));
  find("load").addEventListener("click", () => read(text.value));
  find("open").addEventListener("click", () => file.click());
  find("back").addEventListener("click", () => {
    error.textContent = "";
    choose(null);
  });
  file.addEventListener("change", () => {
    const [chosen] = file.files;
    file.value = ""; // so that choosing the same file again works too
    if (chosen) read(readText(chosen));
  });
  dialog.addEventListener("close", () => (latest += 1)); // forget about what is still being read
  text.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      read(text.value);
    }
  });

  return () => {
    text.value = error.textContent = "";
    choose(null);
    dialog.showModal();
    text.focus();
  };
}
