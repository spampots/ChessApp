// The list of moves beside the board, with the opening's name above it.
import { make } from "./dom.js";

export class MoveList {
  #root;
  #onChoose;
  #shown = ""; // what the list was last made from
  #moves = []; // the element of each move

  /** onChoose(i): called when the move with this index is clicked. Leave it out if they can't be. */
  constructor(root, onChoose) {
    this.#root = root;
    this.#onChoose = onChoose;
  }

  /** line: a Game or an Analysis. current: the index of the move to highlight, or -1. */
  show(line, current, opening = "") {
    const { start, notation } = line;
    const wanted = JSON.stringify([start.fen, notation, opening]);
    if (wanted !== this.#shown) {
      this.#shown = wanted;
      this.#build(start, notation, opening);
    }
    this.#moves.forEach((element, i) => {
      if (i === current) element.setAttribute("aria-current", "true");
      else element.removeAttribute("aria-current");
    });
    this.#keepInView(this.#moves[current]);
  }

  #build(start, notation, opening) {
    const [family, variation] = opening.split(/: (.*)/);
    const title = make("div", { className: "opening" }, make("strong", {}, family), make("span", {}, variation ?? ""));
    const rows = make("div", { className: "rows" });
    this.#moves = notation.map((text, i) =>
      this.#onChoose
        ? make("button", { type: "button", onclick: () => this.#onChoose(i) }, text)
        : make("span", {}, text));

    const late = start.turn === "b" ? 1 : 0; // Black moves first, so White's first place stays empty
    this.#moves.forEach((element, i) => {
      if (i === 0 || (i + late) % 2 === 0) {
        rows.append(make("span", { className: "number" }, `${start.number + Math.floor((i + late) / 2)}.`));
        if (i === 0 && late) rows.append(make("span", {}, "…"));
      }
      rows.append(element);
    });
    const empty = notation.length ? [] : [make("p", { className: "empty" }, "No moves yet")];
    this.#root.replaceChildren(...(opening ? [title] : []), rows, ...empty);
  }

  /** Scrolls only the list. scrollIntoView() would move the whole page too. */
  #keepInView(element) {
    if (!element) {
      this.#root.scrollTop = 0;
      return;
    }
    const [box, view] = [element.getBoundingClientRect(), this.#root.getBoundingClientRect()];
    if (box.top < view.top + 40 || box.bottom > view.bottom - 40) {
      this.#root.scrollTop += box.top - view.top - view.height / 2;
    }
  }
}
