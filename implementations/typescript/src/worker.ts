import { parentPort, workerData } from "node:worker_threads";
import { executeBatchTask } from "./scheduler.js";
import type { BatchResult, BatchTask } from "./types.js";

const data = workerData as { tasks: BatchTask[]; offset: number };
const results: BatchResult[] = new Array(data.tasks.length);
for (let i = 0; i < data.tasks.length; i++) {
  results[i] = executeBatchTask(data.tasks[i]!, data.offset + i);
}
parentPort?.postMessage(results);
