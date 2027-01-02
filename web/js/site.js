// Puts the site together: one engine, and the pages that take turns in using it.
import { AnalysisPage } from "./analysis.js";
import { Engine, HAS_THREADS } from "./engine.js";
import { Analysis } from "./game.js";
import { LabPage } from "./lab.js";
import { PlayPage } from "./play.js";
import { Settings, setUpSettingsDialog } from "./settings.js";

const find = (selector) => document.querySelector(selector);

export function start() {
  const settings = Settings.load();
  const engine = new Engine(settings);
  const play = new PlayPage(find("#play"), engine, (game, flipped) => {
    analysis.open(new Analysis(game.start.fen, game.moves, game.pgnTags()), flipped);
    location.hash = "analysis";
  });
  const analysis = new AnalysisPage(find("#analysis"), engine, settings, (line, flipped) => {
    play.offer(line, flipped);
    location.hash = "play";
  });
  const pages = { play, analysis, lab: new LabPage(find("#lab")) };
  const titles = { play: "Play", analysis: "Analysis", lab: "Engine lab" };
  let current = null; // the name of the page being shown

  function open() {
    const name = Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "play";
    if (current) pages[current].hide();
    current = name;
    document.title = `${titles[name]} · ChessApp`;
    for (const other of Object.keys(pages)) {
      find(`#${other}`).hidden = other !== name;
      const link = find(`nav a[href="#${other}"]`);
      if (other === name) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    scrollTo(0, 0);
    pages[name].show();
  }

  function showThreads() {
    const { threads } = settings;
    const text = HAS_THREADS && threads > 1 ? `${threads} threads of your own device` : "your own device";
    for (const element of document.querySelectorAll("[data-threads-used]")) element.textContent = text;
  }

  const openSettings = setUpSettingsDialog(find("#settings"), settings, () => {
    showThreads();
    engine.use(settings);
    pages[current].show();
  });
  find("#open-settings").addEventListener("click", () => {
    pages[current].hide(); // it starts again with the new settings
    openSettings();
  });

  addEventListener("hashchange", open);
  document.addEventListener("visibilitychange", () => {
    // Nobody is looking, so the engine doesn't use the processor.
    if (find("#settings").open) return; // it isn't working now either
    if (document.hidden) pages[current].hide();
    else pages[current].show();
  });
  addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.altKey || event.metaKey || find("dialog[open]")) return;
    if (event.target.closest("input, textarea")) return;
    if (event.key === " " && event.target.closest("button, a")) return; // it presses them
    if (pages[current].keyPressed(event.key.length === 1 ? event.key.toLowerCase() : event.key)) event.preventDefault();
  });

  showThreads();
  open();
}
