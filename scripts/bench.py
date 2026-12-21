"""Time the checks and spread calculation on 100,000 invented rows."""

import platform
import statistics
import time
from pathlib import Path

from bond_margin import pipeline, synthetic

settings = pipeline.load_settings(Path(__file__).parents[1] / "config" / "buckets.yml")
frame, _ = synthetic.transactions(100_000, defects=100)
times = []
for _ in range(5):
    start = time.perf_counter()
    report = pipeline.run(frame, synthetic.CURVE, settings)
    times.append(time.perf_counter() - start)
print(f"rows={len(frame)} results={len(report.results)} issues={len(report.issues)}")
print(f"median of 5 runs: {statistics.median(times) * 1000:.0f} ms, in memory, on {platform.machine()}")
