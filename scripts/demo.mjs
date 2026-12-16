// Replays a saved investigation in the normal app: no model calls, no tokens. See docs/demo.md.
//   npm run demo:save -- 5            save investigation 5 as a demo (once)
//   npm run demo                      play it in about 10 minutes (with several demos: say which)
//   npm run demo -- 5 --minutes 5     demo 5, shorter
import { existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const demos = join(root, "backend", "data", "demo");

function stop(message) {
  console.error(message);
  process.exit(1);
}

const saved = (existsSync(demos) ? readdirSync(demos) : [])
  .filter((name) => /^\d+$/.test(name) && existsSync(join(demos, name, "recording.sqlite3")))
  .sort((a, b) => a - b);
const args = process.argv.slice(2);
let minutes = 10;
let id = null;
while (args.length) {
  const arg = args.shift();
  if (arg === "--minutes") minutes = Number(args.shift());
  else if (/^\d+$/.test(arg) && id === null) id = arg;
  else stop(`I don't understand "${arg}". Example: npm run demo -- 5 --minutes 10`);
}
if (!(minutes >= 1 && minutes <= 120)) stop("--minutes must be a number from 1 to 120.");
if (!saved.length) stop("No demo saved yet. Save a finished investigation first, e.g.: npm run demo:save -- 5");
if (id === null) {
  if (saved.length > 1) stop(`Which demo? Saved: ${saved.join(", ")}. Example: npm run demo -- ${saved[0]}`);
  [id] = saved;
}
if (!saved.includes(id)) stop(`There is no demo ${id}. Saved: ${saved.join(", ")}. To save it: npm run demo:save -- ${id}`);

const folder = join(demos, id);
Object.assign(process.env, {
  HELIX_DEMO: "1",
  HELIX_DEMO_MINUTES: String(minutes),
  HELIX_DATA_DIR: folder,
  HELIX_QUOTA_DB: join(folder, "quota.sqlite3"),
  VITE_HELIX_DEMO: "1",
  // Empty keys win over backend/.env: nothing in the demo can reach a paid service.
  OPENAI_API_KEY: "", ANTHROPIC_API_KEY: "", GEMINI_API_KEY: "", OLLAMA_API_KEY: "", NCBI_API_KEY: "",
});
console.log(`[helix] Demo ${id}, about ${minutes} minutes. No AI calls, no tokens.`);
await import("./dev.mjs");
