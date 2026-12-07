from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from klyro_testing.benchmark import compare_results, run_benchmarks


def main() -> None:
    parser = argparse.ArgumentParser(description="Run reproducible Klyro benchmarks.")
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/results/latest.json"))
    parser.add_argument("--compare", type=Path, default=None)
    parser.add_argument("--no-optional", action="store_true")
    args = parser.parse_args()
    report = run_benchmarks(
        iterations=args.iterations,
        include_optional=not args.no_optional,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["environment"], indent=2))
    for item in report["results"]:
        print(
            f"{item['name']:<20} {item['operations_per_second']:>12,.1f} ops/s "
            f"p95={item['p95_ms']:.3f}ms"
        )
    if args.compare is not None:
        baseline: dict[str, Any] = json.loads(args.compare.read_text(encoding="utf-8"))
        comparison = compare_results(report, baseline)
        print(json.dumps(comparison, indent=2))
        if comparison["regressions"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
