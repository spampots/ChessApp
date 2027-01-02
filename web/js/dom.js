// Small helpers for building the page and remembering things between visits.

/** Makes an element: make("button", { className: "main", onclick: start }, "Start"). */
export function make(tag, properties = {}, ...children) {
  const element = Object.assign(document.createElement(tag), properties);
  element.append(...children);
  return element;
}

/** Makes a part of a drawing: makeSvg("circle", { r: 5 }). */
export function makeSvg(tag, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  return element;
}

/** What was last stored under this name, or null. */
export function load(name) {
  try {
    return JSON.parse(localStorage.getItem(name));
  } catch {
    return null; // storage is switched off, or holds something else
  }
}

export function store(name, value) {
  try {
    localStorage.setItem(name, JSON.stringify(value));
  } catch {
    // Storage is switched off or full. Everything works without it until the page is closed.
  }
}

/** Runs an action at most once per `ms`, and always once more after the last call. */
export function throttle(action, ms) {
  let timer = null;
  return () => {
    timer ??= setTimeout(() => {
      timer = null;
      action();
    }, ms);
  };
}
