import json
import sys
from chronobench.scheduler import BatchTask, batch_evaluate_parallel

for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line)
    tasks = [
        BatchTask(
            expression=t["expression"],
            operation=t["operation"],
            timestamp=t.get("timestamp"),
            timezone=t.get("timezone"),
            count=int(t.get("count", 1)),
        )
        for t in req["tasks"]
    ]
    res = batch_evaluate_parallel(tasks, max_workers=4)
    print(json.dumps({"ok": True, "results": res}))
