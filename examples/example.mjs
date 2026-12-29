import { compile, nextRuns, previousRuns, getCacheStats } from "../implementations/typescript/dist/index.js";

const compiled = compile("0 9 * * mon-fri");
const from = new Date("2026-03-15T14:30:00Z");

console.log("Description:", compiled.describe());
console.log("Next 3 (NY):", compiled.nextRuns(3, { from, timezone: "America/New_York" }).map((d) => d.toISOString()));
console.log("Prev 2 (IST):", previousRuns("0 9 * * mon-fri", 2, { from, timezone: "Asia/Kolkata" }).map((d) => d.toISOString()));
console.log("With alias:", nextRuns("@daily", 2, { from, allowAliases: true }).map((d) => d.toISOString()));
console.log("Cache stats:", getCacheStats());
