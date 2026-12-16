// Replays a saved investigation in the normal app (backend/app/demo.py): no model calls, no tokens.
//   npm run demo:save -- 5          save investigation 5 as the demo (once)
//   npm run demo                    play it in about 10 minutes
//   npm run demo -- --minutes 5     shorter
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const folder = join(root, "backend", "data", "demo");
const at = process.argv.indexOf("--minutes");
const minutes = at > 0 ? Number(process.argv[at + 1]) : 10;

if (!existsSync(join(folder, "recording.sqlite3"))) {
  console.error("No demo saved yet. Save a finished investigation first, e.g.: npm run demo:save -- 5");
  process.exit(1);
}
if (!(minutes >= 1 && minutes <= 120)) {
  console.error("--minutes must be a number from 1 to 120.");
  process.exit(1);
}

Object.assign(process.env, {
  HELIX_DEMO: "1",
  HELIX_DEMO_MINUTES: String(minutes),
  HELIX_DATA_DIR: folder,
  HELIX_QUOTA_DB: join(folder, "quota.sqlite3"),
  VITE_HELIX_DEMO: "1",
  // Empty keys win over backend/.env: nothing in the demo can reach a paid service.
  OPENAI_API_KEY: "", ANTHROPIC_API_KEY: "", GEMINI_API_KEY: "", OLLAMA_API_KEY: "", NCBI_API_KEY: "",
});
console.log(`[helix] Demo replay, about ${minutes} minutes. No AI calls, no tokens.`);
await import("./dev.mjs");
