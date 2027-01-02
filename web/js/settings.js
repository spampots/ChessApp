// How much of the device the engine may use, and how long it analyses for.
import { load, make, store } from "./dom.js";
import { HAS_THREADS } from "./engine.js";

const PROCESSORS = navigator.hardwareConcurrency || 2;
export const MAX_THREADS = HAS_THREADS ? Math.min(PROCESSORS, 64) : 1; // 64 is the engine's own limit

const MEMORY_SIZES = [16, 32, 64, 128, 256]; // MB; larger tables gave no clear gain (see RESULTS.md)

/** What can end an analysis: the setting that says when, its range, and how to describe it. */
const LIMITS = {
  continuous: { name: "Continuous", key: "pauseMinutes", min: 1, max: 60, label: "Pause after", unit: " min" },
  depth: { name: "Fixed depth", key: "depth", min: 5, max: 40, label: "Moves ahead, counting both sides", unit: "" },
  time: { name: "Fixed time", key: "seconds", min: 1, max: 120, label: "For each position", unit: " s" },
};

// Many processors count as two for each of their cores, and with more than one thread per
// core the engine gets no further (see RESULTS.md). So it uses at most half of them.
const PRESETS = {
  Eco: { about: "Quiet, easy on the battery", threads: 1, memory: 16, pauseMinutes: 1 },
  Balanced: { about: "Leaves room for other things", threads: Math.ceil(PROCESSORS / 4), memory: 64, pauseMinutes: 5 },
  Performance: { about: "Strong, uses more power", threads: Math.ceil(PROCESSORS / 2), memory: 64, pauseMinutes: 30 },
};
const PRESET_KEYS = ["threads", "memory", "pauseMinutes"];

export class Settings {
  threads = Math.min(PRESETS.Balanced.threads, MAX_THREADS);
  memory = PRESETS.Balanced.memory; // MB, for the engine's table of positions
  analysis = "continuous"; // or "depth" or "time"
  pauseMinutes = PRESETS.Balanced.pauseMinutes; // when continuous analysis stops by itself
  depth = 20;
  seconds = 10;

  /** The saved settings, or the Balanced preset if there are none. Ignores anything that makes no sense. */
  static load() {
    const settings = new Settings();
    const saved = load("settings") ?? {};
    const within = (value, min, max) => Number.isInteger(value) && value >= min && value <= max;
    if (within(saved.threads, 1, MAX_THREADS)) settings.threads = saved.threads;
    if (MEMORY_SIZES.includes(saved.memory)) settings.memory = saved.memory;
    if (Object.hasOwn(LIMITS, saved.analysis)) settings.analysis = saved.analysis;
    for (const { key, min, max } of Object.values(LIMITS)) {
      if (within(saved[key], min, max)) settings[key] = saved[key];
    }
    return settings;
  }

  save() {
    store("settings", this);
  }

  usePreset(name) {
    for (const key of PRESET_KEYS) this[key] = PRESETS[name][key];
    this.threads = Math.min(this.threads, MAX_THREADS);
  }

  hasPreset(name) {
    const { threads, memory, pauseMinutes } = PRESETS[name];
    return this.threads === Math.min(threads, MAX_THREADS) && this.memory === memory && this.pauseMinutes === pauseMinutes;
  }

  /** The limit for an analysis, as the engine takes it. */
  get analysisLimit() {
    if (this.analysis === "depth") return `depth ${this.depth}`;
    return `movetime ${(this.analysis === "time" ? this.seconds : this.pauseMinutes * 60) * 1000}`;
  }

  /** What to say when an analysis has reached its limit. */
  get finishedText() {
    return {
      continuous: `paused after ${this.pauseMinutes} min`,
      depth: `reached depth ${this.depth}`,
      time: `analysed for ${this.seconds} s`,
    }[this.analysis];
  }
}

/** Connects the dialog in index.html to the settings. onClose: called when it is closed. */
export function setUpSettingsDialog(dialog, settings, onClose) {
  const find = (name) => dialog.querySelector(`[data-${name}]`);

  function radio(group, value, title, about = "") {
    const input = make("input", { type: "radio", name: group, value });
    return make("label", { className: "choice" }, input, make("span", {}, make("strong", {}, title), about));
  }
  find("presets").append(...Object.entries(PRESETS).map(([name, { about }]) => radio("preset", name, name, about)));
  find("memory").append(...MEMORY_SIZES.map((size) => radio("memory", String(size), `${size} MB`)));
  find("limits").append(...Object.entries(LIMITS).map(([value, { name }]) => radio("analysis", value, name)));

  const threads = find("threads");
  Object.assign(threads, { min: 1, max: MAX_THREADS, disabled: !HAS_THREADS });
  find("no-threads").hidden = HAS_THREADS;
  const amount = find("amount");

  function show() {
    for (const input of dialog.querySelectorAll("input[type=radio]")) {
      input.checked = input.name === "preset" ? settings.hasPreset(input.value) : String(settings[input.name]) === input.value;
    }
    threads.value = settings.threads;
    find("threads-text").textContent = `${settings.threads} of ${PROCESSORS}`;
    const limit = LIMITS[settings.analysis];
    Object.assign(amount, { min: limit.min, max: limit.max, value: settings[limit.key] });
    find("amount-label").textContent = limit.label;
    find("amount-text").textContent = settings[limit.key] + limit.unit;
  }

  dialog.addEventListener("input", ({ target }) => {
    if (target.name === "preset") settings.usePreset(target.value);
    else if (target.name === "memory") settings.memory = Number(target.value);
    else if (target.name === "analysis") settings.analysis = target.value;
    else if (target === threads) settings.threads = Number(target.value);
    else if (target === amount) settings[LIMITS[settings.analysis].key] = Number(target.value);
    settings.save();
    show();
  });
  dialog.addEventListener("close", onClose);
  return () => {
    show();
    dialog.showModal();
  };
}
