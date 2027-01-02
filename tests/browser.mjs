// Opens pages in a real browser without a window, and uses them like a visitor would: with
// the mouse and the keyboard. Talks to Chrome through its debugging protocol, so that the
// tests need nothing else. https://chromedevtools.github.io/devtools-protocol/
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const PLACES = [
  process.env.CHROME,
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
];
export const CHROME = PLACES.find((path) => path && existsSync(path));

/** Starts a browser with an empty profile of its own. */
export async function startBrowser() {
  const profile = await mkdtemp(join(tmpdir(), "chess-test-"));
  // It takes commands from one pipe and answers through the other. Both are closed when this
  // program ends, in whatever way, and then the browser ends too.
  const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-pipe", `--user-data-dir=${profile}`,
    "--no-first-run", "--no-default-browser-check", "--window-size=1280,800", "about:blank"],
  { stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"] });
  const [, , log, commands, answers] = chrome.stdio;
  let problems = "";
  log.on("data", (data) => (problems = (problems + data).slice(-2000)));

  const waiting = new Map(); // by the number of each command that hasn't been answered yet
  const listeners = new Set();
  const exited = new Promise((resolve) => chrome.once("exit", resolve));
  exited.then(() => {
    for (const { reject } of waiting.values()) reject(new Error(`the browser has ended: ${problems}`));
  });
  const receive = ({ id, error, result, ...message }) => {
    if (!id) {
      for (const listener of listeners) listener(message);
      return;
    }
    const { resolve, reject } = waiting.get(id);
    waiting.delete(id);
    if (error) reject(new Error(error.message));
    else resolve(result);
  };
  let unread = "";
  answers.setEncoding("utf8").on("data", (data) => {
    const messages = (unread + data).split("\0");
    unread = messages.pop();
    for (const text of messages) receive(JSON.parse(text));
  });
  let count = 0;
  const send = (method, params = {}, sessionId = undefined) =>
    new Promise((resolve, reject) => {
      waiting.set(++count, { resolve, reject });
      commands.write(`${JSON.stringify({ id: count, method, params, sessionId })}\0`);
    });

  return {
    /** Opens a page that shares nothing with the others, as if in a private window. */
    async open(url, size) {
      const { browserContextId } = await send("Target.createBrowserContext");
      const { targetId } = await send("Target.createTarget", { url: "about:blank", browserContextId });
      const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
      const page = new Page((method, params) => send(method, params, sessionId));
      const hear = (message) => message.sessionId === sessionId && page.hear(message);
      listeners.add(hear);
      page.saveDownloads = (folder) =>
        send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: folder, browserContextId });
      page.close = () => {
        listeners.delete(hear);
        return send("Target.disposeBrowserContext", { browserContextId });
      };
      await page.start(url, size);
      return page;
    },
    /** How many seconds of processor time it uses in the next `ms`. */
    async work(ms) {
      const used = async () => {
        const { processInfo } = await send("SystemInfo.getProcessInfo");
        return processInfo.reduce((sum, { cpuTime }) => sum + cpuTime, 0);
      };
      const before = await used();
      await new Promise((resolve) => setTimeout(resolve, ms));
      return (await used()) - before;
    },
    async close() {
      send("Browser.close").catch(() => {});
      await exited;
      await rm(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    },
  };
}

class Page {
  problems = []; // errors that the page has reported
  #held = 0; // mouse buttons that are down: 1 for the left one, 2 for the right one, 3 for both

  constructor(send) {
    this.send = send;
  }

  hear({ method, params }) {
    if (method === "Runtime.exceptionThrown") {
      const { text, exception } = params.exceptionDetails;
      this.problems.push(exception?.description ?? text);
    } else if (method === "Log.entryAdded" && params.entry.level === "error") {
      this.problems.push(`${params.entry.text} ${params.entry.url ?? ""}`);
    }
  }

  async start(url, { width = 1280, height = 800, mobile = false } = {}) {
    await this.send("Runtime.enable");
    await this.send("Log.enable");
    await this.send("Page.enable");
    await this.send("Emulation.setDeviceMetricsOverride", { width, height, mobile, deviceScaleFactor: mobile ? 2 : 1 });
    if (mobile) await this.send("Emulation.setTouchEmulationEnabled", { enabled: true });
    await this.send("Page.navigate", { url });
  }

  /** Runs code in the page. Returns what it returns, which can be a promise. */
  async run(code, ...args) {
    const expression = `(${code})(...${JSON.stringify(args)})`;
    const { result, exceptionDetails } = await this.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  }

  /** Waits until code in the page returns something true, and returns that. */
  async until(code, ...args) {
    const end = Date.now() + 20_000;
    while (Date.now() < end) {
      const value = await this.run(code, ...args).catch(() => null); // not while it is still loading
      if (value) return value;
      await new Promise((resolve) => setTimeout(resolve, 20));
    }
    throw new Error(`waited too long for ${code} (${args}). The page reported: ${this.problems.join("\n") || "nothing"}`);
  }

  /** The middle of the first visible element that a selector finds. */
  middle(selector) {
    return this.until((wanted) => {
      const element = [...document.querySelectorAll(wanted)].find((one) => one.checkVisibility());
      if (!element || element.disabled) return null;
      element.scrollIntoView({ block: "nearest" });
      const { left, top, width, height } = element.getBoundingClientRect();
      return { x: left + width / 2, y: top + height / 2 };
    }, selector);
  }

  /** type: "mousePressed", "mouseReleased", or "mouseMoved" with whatever buttons are down then. */
  mouse(type, { x, y }, button = "left") {
    const bit = button === "left" ? 1 : 2;
    if (type === "mousePressed") this.#held |= bit;
    else if (type === "mouseReleased") this.#held &= ~bit;
    else button = ["none", "left", "right", "left"][this.#held];
    return this.send("Input.dispatchMouseEvent", { type, x, y, button, buttons: this.#held, clickCount: 1 });
  }

  async click(selector, button = "left") {
    const place = await this.middle(selector);
    await this.mouse("mousePressed", place, button);
    await this.mouse("mouseReleased", place, button);
  }

  async drag(start, end, button = "left") {
    const [a, b] = [await this.middle(start), await this.middle(end)];
    await this.mouse("mousePressed", a, button);
    await this.mouse("mouseMoved", { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
    await this.mouse("mouseMoved", b);
    await this.mouse("mouseReleased", b, button);
  }

  /** Drags with a finger. Without an end, it only taps. */
  async touch(start, end = null) {
    const send = (type, ...touchPoints) => this.send("Input.dispatchTouchEvent", { type, touchPoints });
    const a = await this.middle(start);
    await send("touchStart", a);
    if (end) {
      const b = await this.middle(end);
      for (const part of [0.25, 0.5, 0.75, 1]) await send("touchMove", { x: a.x + (b.x - a.x) * part, y: a.y + (b.y - a.y) * part });
    }
    await send("touchEnd");
  }

  async key(key) {
    const text = key.length === 1 ? key : key === "Enter" ? "\r" : undefined;
    const code = { Enter: 13, Escape: 27, " ": 32, End: 35, Home: 36, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, Tab: 9 }[key];
    await this.send("Input.dispatchKeyEvent", { type: "keyDown", key, text, windowsVirtualKeyCode: code ?? key.toUpperCase().charCodeAt(0) });
    await this.send("Input.dispatchKeyEvent", { type: "keyUp", key, windowsVirtualKeyCode: code ?? key.toUpperCase().charCodeAt(0) });
  }

  /** Types into the field that has the focus. */
  type(text) {
    return this.send("Input.insertText", { text });
  }

  /** Chooses a file for an <input type="file">, as the system's dialog would. */
  async chooseFile(selector, path) {
    const { root } = await this.send("DOM.getDocument");
    const { nodeId } = await this.send("DOM.querySelector", { nodeId: root.nodeId, selector });
    await this.send("DOM.setFileInputFiles", { nodeId, files: [path] });
  }

  /** What each visible element says that a selector finds. */
  texts(selector) {
    return this.run((wanted) => [...document.querySelectorAll(wanted)].filter((one) => one.checkVisibility())
      .map((one) => one.textContent.trim()), selector);
  }

  async text(selector) {
    return (await this.texts(selector))[0] ?? "";
  }

  async screenshot() {
    return Buffer.from((await this.send("Page.captureScreenshot", { format: "png" })).data, "base64");
  }
}
