// A chessboard on the page. It shows a position, and turns clicks, dragging and the
// keyboard into moves.
import { make, makeSvg } from "./dom.js";
import { FILES, from, to } from "./rules.js";

const SQUARES = [..."87654321"].flatMap((rank) => [...FILES].map((file) => file + rank)); // a8, b8, ... h1
const NAMES = { p: "pawn", N: "knight", B: "bishop", R: "rook", Q: "queen", K: "king" };
const DRAG_DISTANCE = 4; // pixels the pointer has to move before a click becomes dragging
const SLIDE_MS = 200; // how long a piece takes to its new square, as in site.css
const KEYS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

const pieceImage = (piece) => `pieces/${piece}.svg`;

export class Board {
  #root;
  #onMove;
  #squares = new Map(); // e.g. "e4" to its element
  #pieces = new Map(); // the square of each piece to its image
  #pieceLayer = make("div", { className: "pieces" });
  #arrowLayer = makeSvg("svg", { class: "arrows", viewBox: "0 0 800 800" });
  #ranks = make("div", { className: "ranks" });
  #files = make("div", { className: "files" });
  #promotion = null; // the question which piece a pawn should become, while it is open

  #position = null;
  #lastMove;
  #movable = false; // whether the pieces can be moved now
  #flipped = false; // true puts Black at the bottom
  #chosen = null; // the square of the piece that has been picked
  #wasChosen = false; // it was already chosen before this click
  #drag = null; // the piece that the pointer is holding
  #suggested = []; // arrows from the engine: {move, width, best}
  #drawn = []; // arrows drawn by the visitor: [start, end], the same twice for a circle
  #drawing = null; // the one being drawn
  #moved = 0; // counts animated pieces, so that the latest is on top

  /** onMove(move): called with each move that is made on the board, in UCI notation. */
  constructor(root, onMove) {
    this.#root = root;
    this.#onMove = onMove;
    const squares = make("div", { className: "squares" });
    SQUARES.forEach((square, i) => {
      const shade = (i + Math.floor(i / 8)) % 2 ? "dark" : "light";
      const element = make("button", { type: "button", className: `square ${shade}`, tabIndex: i ? -1 : 0 });
      element.dataset.square = square;
      this.#squares.set(square, element);
      squares.append(element);
    });
    root.append(squares, this.#ranks, this.#files, this.#pieceLayer, this.#arrowLayer);
    root.setAttribute("role", "group");
    root.setAttribute("aria-label", "Chessboard");

    root.addEventListener("pointerdown", (event) => this.#down(event));
    root.addEventListener("pointermove", (event) => this.#move(event));
    root.addEventListener("pointerup", (event) => this.#up(event));
    root.addEventListener("pointercancel", () => (this.#drawing ? this.#finishArrow(null) : this.#putBack()));
    root.addEventListener("mousedown", (event) => event.preventDefault()); // or it would select text
    root.addEventListener("contextmenu", (event) => event.preventDefault()); // that button draws arrows
    squares.addEventListener("keydown", (event) => this.#keyPressed(event));
    this.#layOut();
  }

  get flipped() {
    return this.#flipped;
  }

  set flipped(flipped) {
    if (flipped === this.#flipped) return;
    this.#flipped = flipped;
    this.#layOut();
    this.#drawArrows();
  }

  /** Shows a position. movable: whether the visitor can make a move in it. */
  show(position, { lastMove, movable = false } = {}) {
    if (position !== this.#position) this.letGo();
    this.#position = position;
    this.#lastMove = lastMove;
    this.#movable = movable;
    if (!movable) this.#chosen = null;
    this.#movePieces();
    this.#mark();
    for (const [square, element] of this.#squares) {
      const piece = position.board[square];
      const name = piece ? `, ${piece[0] === "w" ? "white" : "black"} ${NAMES[piece[1]]}` : "";
      element.setAttribute("aria-label", square + name);
    }
  }

  /** Draws the engine's arrows: {move, width, best} for each, the most important first. */
  suggest(arrows) {
    this.#suggested = arrows;
    this.#drawArrows();
  }

  /** Drops whatever the visitor was in the middle of, and their arrows. */
  letGo() {
    this.#putBack();
    this.#closePromotion();
    this.#chosen = this.#drawing = null;
    this.#drawn = [];
    if (this.#position) this.#mark();
    this.#drawArrows();
  }

  // ---- Places ----

  /** How many squares a square is from the left and from the top. */
  #place(square) {
    const [x, y] = [FILES.indexOf(square[0]), 8 - Number(square[1])];
    return this.#flipped ? [7 - x, 7 - y] : [x, y];
  }

  /** The square in this place, or null outside the board. */
  #squareIn(x, y) {
    if (x < 0 || x > 7 || y < 0 || y > 7) return null;
    return this.#flipped ? FILES[7 - x] + (y + 1) : FILES[x] + (8 - y);
  }

  #squareAt(event) {
    const box = this.#root.getBoundingClientRect();
    return this.#squareIn(
      Math.floor(((event.clientX - box.left) / box.width) * 8),
      Math.floor(((event.clientY - box.top) / box.height) * 8),
    );
  }

  #put(element, square) {
    const [x, y] = this.#place(square);
    element.style.setProperty("--x", x);
    element.style.setProperty("--y", y);
  }

  #layOut() {
    for (const [square, element] of this.#squares) this.#put(element, square);
    for (const [square, image] of this.#pieces) this.#put(image, square);
    const places = [0, 1, 2, 3, 4, 5, 6, 7];
    this.#ranks.replaceChildren(...places.map((y) => make("span", {}, this.#squareIn(0, y)[1])));
    this.#files.replaceChildren(...places.map((x) => make("span", {}, this.#squareIn(x, 7)[0])));
  }

  // ---- Showing ----

  /** Brings the pieces to where they are in the position. They slide there. */
  #movePieces() {
    const missing = { ...this.#position.board };
    const free = [];
    for (const [square, image] of this.#pieces) {
      if (image.dataset.piece === missing[square]) {
        delete missing[square]; // it is in the right place
      } else {
        free.push([square, image]);
        this.#pieces.delete(square);
      }
    }
    for (const [square, piece] of Object.entries(missing)) {
      const distance = ([other]) => Math.hypot(...this.#place(square).map((v, i) => v - this.#place(other)[i]));
      const [nearest] = free.filter(([, image]) => image.dataset.piece === piece).sort((a, b) => distance(a) - distance(b));
      let image;
      if (nearest) {
        free.splice(free.indexOf(nearest), 1);
        image = nearest[1];
        image.style.zIndex = ++this.#moved;
      } else {
        image = make("img", { className: "piece", src: pieceImage(piece), alt: "", draggable: false });
        image.dataset.piece = piece;
        this.#pieceLayer.append(image);
      }
      this.#put(image, square);
      this.#pieces.set(square, image);
    }
    for (const [, image] of free) setTimeout(() => image.remove(), SLIDE_MS * 0.75); // when it is covered
  }

  /** Marks the last move, the chosen piece and where it can go, and a king in check. */
  #mark() {
    const last = this.#lastMove ? [from(this.#lastMove), to(this.#lastMove)] : [];
    const check = this.#position.kingInCheck();
    const targets = new Map();
    if (this.#chosen) {
      for (const move of this.#position.movesFrom(this.#chosen)) {
        targets.set(to(move), this.#position.capturedBy(move) ? "capture" : "quiet");
      }
    }
    for (const [square, { classList }] of this.#squares) {
      classList.toggle("last", last.includes(square));
      classList.toggle("chosen", square === this.#chosen);
      classList.toggle("check", square === check);
      classList.toggle("quiet", targets.get(square) === "quiet");
      classList.toggle("capture", targets.get(square) === "capture");
      classList.toggle("movable", this.#movable && this.#position.movesFrom(square).length > 0);
    }
  }

  #drawArrows() {
    const shapes = this.#suggested.map(({ move, width, best }) =>
      this.#arrow(from(move), to(move), best ? "best" : "good", width));
    shapes.reverse(); // the most important on top
    for (const [start, end] of [...this.#drawn, ...(this.#drawing ? [this.#drawing] : [])]) {
      if (start === end) {
        const [cx, cy] = this.#place(start).map((v) => v * 100 + 50);
        shapes.push(makeSvg("circle", { class: "drawn", cx, cy, r: 46 }));
      } else if (end) {
        shapes.push(this.#arrow(start, end, "drawn", 14));
      }
    }
    this.#arrowLayer.replaceChildren(...shapes);
  }

  /** An arrow from one square to another. It starts beside the piece, so as not to cover it. */
  #arrow(start, end, kind, width) {
    const [ax, ay] = this.#place(start).map((v) => v * 100 + 50);
    const [bx, by] = this.#place(end).map((v) => v * 100 + 50);
    const length = Math.hypot(bx - ax, by - ay);
    const [ux, uy] = [(bx - ax) / length, (by - ay) / length];
    const at = (along, aside) => `${(ax + ux * along - uy * aside).toFixed(1)},${(ay + uy * along + ux * aside).toFixed(1)}`;
    const shaft = width / 2;
    const head = width + 7;
    const neck = length - width - 16; // where the head begins
    const points = [at(33, shaft), at(neck, shaft), at(neck, head), at(length, 0), at(neck, -head), at(neck, -shaft), at(33, -shaft)];
    return makeSvg("polygon", { class: kind, points: points.join(" ") });
  }

  // ---- Mouse and touch ----

  #down(event) {
    if (this.#promotion) return; // that covers the board, and has buttons of its own
    const square = this.#squareAt(event);
    if (event.button === 2) {
      if (!square) return;
      this.#drawing = [square, square];
      this.#drawArrows();
      this.#root.setPointerCapture(event.pointerId); // or it wouldn't end when the button is let go elsewhere
      return;
    }
    if (event.button !== 0 || !event.isPrimary) return;
    if (!square) {
      this.letGo();
      return;
    }
    this.#drawn = [];
    this.#drawArrows();
    if (!this.#movable || (this.#chosen && this.#tryMove(square))) return;
    this.#wasChosen = square === this.#chosen;
    this.#chosen = this.#position.movesFrom(square).length ? square : null;
    this.#mark();
    if (this.#chosen) {
      this.#drag = { image: this.#pieces.get(square), pointer: event.pointerId, x: event.clientX, y: event.clientY };
      this.#root.setPointerCapture(event.pointerId);
    }
  }

  #move(event) {
    if (this.#drawing) {
      this.#drawing[1] = this.#squareAt(event);
      this.#drawArrows();
    }
    const drag = this.#drag;
    if (drag?.pointer !== event.pointerId) return;
    if (event.buttons & 2) { // pressing a second button counts as moving
      this.letGo(); // puts the piece back
      return;
    }
    if (!drag.moving && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < DRAG_DISTANCE) return;
    drag.moving = true;
    const box = this.#root.getBoundingClientRect();
    const size = box.width / 8;
    drag.image.classList.add("dragged");
    drag.image.style.transform =
      `translate(${event.clientX - box.left - size / 2}px, ${event.clientY - box.top - size / 2}px) scale(1.1)`;
  }

  #up(event) {
    const square = this.#squareAt(event);
    if (this.#drawing) {
      this.#finishArrow(square);
    } else if (this.#drag?.pointer === event.pointerId) {
      this.#putBack(); // or on to its new square, if it can go there
      if (square === this.#chosen) {
        if (this.#wasChosen) this.#chosen = null; // a second click lets go of it
        this.#mark();
      } else if (square) {
        this.#tryMove(square);
      }
    }
  }

  #putBack() {
    if (!this.#drag) return;
    this.#drag.image.classList.remove("dragged");
    this.#drag.image.style.transform = "";
    this.#drag = null;
  }

  /** Keeps the arrow that was drawn, unless it ends outside the board. A second one like it removes both. */
  #finishArrow(end) {
    const [start] = this.#drawing;
    this.#drawing = null;
    if (end) {
      const same = this.#drawn.findIndex(([a, b]) => a === start && b === end);
      if (same >= 0) this.#drawn.splice(same, 1);
      else this.#drawn.push([start, end]);
    }
    this.#drawArrows();
  }

  // ---- Keyboard ----

  /** Arrow keys go from square to square. Enter or Space picks a piece, and then where it goes. */
  #keyPressed(event) {
    const { square } = event.target.dataset;
    if (event.key in KEYS) {
      const [x, y] = this.#place(square).map((v, i) => v + KEYS[event.key][i]);
      this.#focus(this.#squareIn(x, y) ?? square);
    } else if (event.key === "Enter" || event.key === " ") {
      if (this.#movable && !(this.#chosen && this.#tryMove(square))) {
        this.#chosen = square !== this.#chosen && this.#position.movesFrom(square).length ? square : null;
        this.#mark();
      }
    } else if (event.key === "Escape") {
      this.letGo();
    } else {
      return;
    }
    event.preventDefault();
    event.stopPropagation(); // the page uses some of these keys too
  }

  #focus(square) {
    for (const [name, element] of this.#squares) element.tabIndex = name === square ? 0 : -1;
    this.#squares.get(square).focus();
  }

  // ---- Making moves ----

  /** Moves the chosen piece to a square if that is legal. Returns whether it was. */
  #tryMove(square) {
    const moves = this.#position.movesFrom(this.#chosen).filter((move) => to(move) === square);
    if (moves.length > 1) this.#askPromotion(moves);
    else if (moves.length) this.#play(moves[0]);
    return moves.length > 0;
  }

  #play(move) {
    this.letGo();
    this.#onMove(move);
  }

  #askPromotion(moves) {
    const { turn } = this.#position;
    const choices = [..."QRBN"].map((kind) => {
      const image = make("img", { src: pieceImage(turn + kind), alt: NAMES[kind], draggable: false });
      const move = moves.find((m) => m[4] === kind.toLowerCase());
      return make("button", { type: "button", onclick: () => this.#play(move) }, image);
    });
    this.#promotion = make("div", { className: "promotion" }, make("div", {}, ...choices));
    this.#promotion.addEventListener("pointerdown", (event) => event.target === this.#promotion && this.letGo());
    this.#root.append(this.#promotion);
    choices[0].focus();
  }

  #closePromotion() {
    this.#promotion?.remove();
    this.#promotion = null;
  }
}
