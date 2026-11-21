"""
Benchmark predictive prefetching with the real Gemini configuration.

Run from backend/:
    export GEMINI_API_KEY="..."
    python3 benchmark_prefetch.py

The benchmark compares:
1. Baseline waiting time: generation begins only when the next exercise is requested.
2. Prefetched waiting time: generation begins earlier and the simulated learner spends
   PREFETCH_LEAD_SECONDS on the current task before requesting the prepared exercise.

It also reports the fraction of prefetched generations that were already complete when
the next request occurred. This is a controlled engineering benchmark, not a user study.
"""

import csv
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from generator import generate, describe_mode

RUNS = int(os.getenv("BENCHMARK_RUNS", "10"))
PREFETCH_LEAD_SECONDS = float(os.getenv("PREFETCH_LEAD_SECONDS", "5"))
LEVEL = os.getenv("BENCHMARK_LEVEL", "B1")
CATEGORY = os.getenv("BENCHMARK_CATEGORY", "prepositions")
EXERCISE_TYPE = os.getenv("BENCHMARK_TYPE", "multiple_choice")

RESULTS = Path(__file__).resolve().parent / "results"
RESULTS.mkdir(exist_ok=True)


def timed_generation():
    start = time.perf_counter()
    generate(LEVEL, CATEGORY, EXERCISE_TYPE)
    return time.perf_counter() - start


def percentile(values, p):
    ordered = sorted(values)
    if not ordered:
        return None
    k = (len(ordered) - 1) * p
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def main():
    if not os.getenv("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is required; do not run this benchmark in fake mode.")

    print("Mode:", describe_mode())
    print(f"Runs per condition: {RUNS}")
    print(f"Prefetch lead time: {PREFETCH_LEAD_SECONDS:.1f}s")
    print(f"Exercise: {LEVEL} / {CATEGORY} / {EXERCISE_TYPE}")

    baseline = []
    for i in range(RUNS):
        t = timed_generation()
        baseline.append(t)
        print(f"baseline {i+1:02d}: {t:.3f}s")

    prefetched_wait = []
    prefetch_total = []
    completed_before_request = 0
    pool = ThreadPoolExecutor(max_workers=1)

    for i in range(RUNS):
        start = time.perf_counter()
        future = pool.submit(generate, LEVEL, CATEGORY, EXERCISE_TYPE)

        time.sleep(PREFETCH_LEAD_SECONDS)
        ready = future.done()
        request_start = time.perf_counter()
        future.result()
        wait = time.perf_counter() - request_start
        total = time.perf_counter() - start

        prefetched_wait.append(wait)
        prefetch_total.append(total)
        completed_before_request += int(ready)
        print(
            f"prefetch {i+1:02d}: user-wait={wait:.3f}s, "
            f"total-generation-window={total:.3f}s, ready={ready}"
        )

    hit_rate = completed_before_request / RUNS

    rows = [
        ["condition", "run", "waiting_seconds"],
        *[["baseline", i + 1, round(v, 4)] for i, v in enumerate(baseline)],
        *[["prefetch", i + 1, round(v, 4)] for i, v in enumerate(prefetched_wait)],
    ]
    with open(RESULTS / "prefetch_benchmark_raw.csv", "w", newline="") as f:
        csv.writer(f).writerows(rows)

    summary = [
        ["metric", "without prefetch", "with prefetch"],
        ["median next-exercise waiting time (s)",
         round(statistics.median(baseline), 3),
         round(statistics.median(prefetched_wait), 3)],
        ["95th-percentile waiting time (s)",
         round(percentile(baseline, 0.95), 3),
         round(percentile(prefetched_wait, 0.95), 3)],
        ["mean waiting time (s)",
         round(statistics.mean(baseline), 3),
         round(statistics.mean(prefetched_wait), 3)],
        ["prefetch hit rate", "n/a", f"{hit_rate:.1%}"],
        ["configured lead time (s)", "n/a", PREFETCH_LEAD_SECONDS],
        ["runs", RUNS, RUNS],
    ]

    with open(RESULTS / "prefetch_benchmark_summary.csv", "w", newline="") as f:
        csv.writer(f).writerows(summary)

    md = [
        "| Metric | Without prefetch | With prefetch |",
        "|---|---:|---:|",
    ]
    for metric, a, b in summary[1:]:
        md.append(f"| {metric} | {a} | {b} |")
    (RESULTS / "prefetch_benchmark_summary.md").write_text("\n".join(md) + "\n")

    print("\n" + "\n".join(md))
    print("\nSaved to backend/results/")


if __name__ == "__main__":
    main()
