import readline from "node:readline";
// STARTER (buggy): incorrectly always returns false.
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  if (!line.trim()) return;
  console.log(JSON.stringify({ ok: true, matched: false }));
});
