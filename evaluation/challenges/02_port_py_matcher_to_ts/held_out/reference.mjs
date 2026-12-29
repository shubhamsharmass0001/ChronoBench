import readline from "node:readline";
const { CronError, isMatch } = await import(process.env.CHRONOBENCH_TS_DIST_URL);

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  if (!line.trim()) return;
  const req = JSON.parse(line);
  try {
    const matched = isMatch(req.expression, new Date(req.timestamp));
    console.log(JSON.stringify({ ok: true, matched }));
  } catch (err) {
    console.log(JSON.stringify({ ok: false, error_code: err instanceof CronError ? err.code : "INTERNAL_ERROR" }));
  }
});
