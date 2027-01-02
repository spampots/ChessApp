// How the engine's numbers are written for people.

/** The score from White's side, as chess programs show it: "+0.35", or "−M3" if Black mates in 3. */
export function scoreText(line, turn) {
  const side = turn === "w" ? 1 : -1;
  const value = (line.mate ?? line.cp) * side;
  if (line.mate !== null) return `${value < 0 ? "−" : ""}M${Math.abs(value)}`;
  return `${value < 0 ? "−" : "+"}${(Math.abs(value) / 100).toFixed(2)}`;
}

/** How well White stands, from 0 to 1. */
export function whiteShare(line, turn) {
  const side = turn === "w" ? 1 : -1;
  if (line.mate !== null) return line.mate * side > 0 ? 1 : 0;
  return 1 / (1 + 10 ** ((-line.cp * side) / 400));
}

/** A large number in a few characters: 950, 12.3k, 4.5M. */
export function countText(count) {
  for (const [size, unit] of [[1e9, "B"], [1e6, "M"], [1e3, "k"]]) {
    if (count >= size) return (count / size).toFixed(1) + unit;
  }
  return String(count);
}

/** How far and how fast the engine has searched. */
export function workText(line) {
  return `Depth ${line.depth} · ${countText(line.nodes)} positions · ${countText(line.nps)}/s`;
}
