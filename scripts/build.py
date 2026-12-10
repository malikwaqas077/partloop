"""Rebuild results/metrics.json. --fast runs a shorter simulation (CI smoke test)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from partloop import pipeline  # noqa: E402

if __name__ == "__main__":
    if "--fast" in sys.argv:
        b = pipeline.build(days=400)
        print(json.dumps(pipeline.metrics(b)["availability_model"], indent=2))
    else:
        print(json.dumps(pipeline.write_metrics(pipeline.build()), indent=2))
