// Saving and opening PGN files.
import { make } from "./dom.js";

const TYPE = "application/x-chess-pgn";
const MAX_SIZE = 20e6; // bytes; larger ones would take a while to read

/**
 * Saves a game where the visitor chooses, if the browser lets a page ask for that.
 * Otherwise it is downloaded like any other file. Returns a message for them, or ""
 * if they cancel.
 */
export async function savePgn(text) {
  const now = new Date();
  const two = (number) => String(number).padStart(2, "0");
  const day = `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
  const name = `Chess ${day} ${two(now.getHours())}.${two(now.getMinutes())}.pgn`;
  if (window.showSaveFilePicker) {
    try {
      const file = await showSaveFilePicker({ suggestedName: name, types: [{ description: "Chess game", accept: { [TYPE]: [".pgn"] } }] });
      const stream = await file.createWritable();
      await stream.write(text);
      await stream.close();
      return `Saved as ${file.name}`;
    } catch (error) {
      if (error.name === "AbortError") return "";
      if (error.name !== "SecurityError") return `Could not save the game: ${error.message}`;
      // This page isn't allowed to ask, for example because it is shown inside another one.
    }
  }
  const link = make("a", { href: URL.createObjectURL(new Blob([text], { type: TYPE })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
  return `Downloaded as ${name}`;
}

/** The text of a file. */
export async function readText(file) {
  if (file.size > MAX_SIZE) throw new Error("the file is too large");
  const data = await file.arrayBuffer();
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(data);
  } catch {
    return new TextDecoder("windows-1252").decode(data); // as in many older files
  }
}
