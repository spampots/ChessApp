// Plays the games from test_web.py with the website's code and reports what it finds.
// Reads a list of {start, moves} from standard input and writes one report for each.
import { readFileSync } from "node:fs";
import { Analysis, Game } from "../web/js/game.js";
import { mainLine, pgn, readPgn, san } from "../web/js/notation.js";

const games = JSON.parse(readFileSync(0, "utf8"));
const report = async ({ start, moves }) => {
  const game = new Game({ humans: "wb", level: 0, startFen: start, moves });
  const text = pgn(game.notation, { White: 'A "B" \\ C' }, game.pgnResult(), game.start);
  const [read] = readPgn(text);
  return {
    positions: game.positions.map((position) => ({
      fen: position.fen,
      check: position.inCheck,
      moves: Object.fromEntries(position.moves.map((move) => [move, san(position, move)])),
    })),
    notation: game.notation,
    result: game.result,
    captured: [game.capturedBy("w"), game.capturedBy("b")],
    lead: game.lead("w"),
    pgn: text,
    mainLine: mainLine(read.moves),
    loaded: moves.length ? (await Analysis.fromPgn(read)).moves : [],
    white: read.tags.White,
  };
};
console.log(JSON.stringify(await Promise.all(games.map(report))));
