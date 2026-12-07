from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click

from klyro_testing.benchmark import compare_results, run_benchmarks

__all__ = ["benchmark_command"]


@click.command("benchmark")
@click.option(
    "--iterations", type=int, default=1000, show_default=True, help="Measured iterations."
)
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), default=None)
@click.option("--json", "as_json", is_flag=True, help="Emit the full JSON report.")
@click.option(
    "--compare", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None
)
def benchmark_command(
    iterations: int,
    output: Path | None,
    as_json: bool,
    compare: Path | None,
) -> None:
    """Run local Klyro benchmarks and optionally compare a baseline."""
    if iterations < 1:
        raise click.ClickException("--iterations must be at least 1")
    try:
        report = run_benchmarks(iterations=iterations)
    except Exception as exc:
        raise click.ClickException(f"Benchmark failed: {type(exc).__name__}: {exc}") from exc
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    if as_json:
        click.echo(rendered, nl=False)
    else:
        click.echo(f"Python {report['environment']['python']} · iterations {iterations}")
        for item in report["results"]:
            click.echo(
                f"{item['name']:<20} {item['operations_per_second']:>12,.1f} ops/s "
                f"p95={item['p95_ms']:.3f}ms"
            )
    if compare is not None:
        baseline: dict[str, Any] = json.loads(compare.read_text(encoding="utf-8"))
        comparison = compare_results(report, baseline)
        for item in comparison["regressions"]:
            click.echo(f"REGRESSION {item['name']}: {item['ratio']:.2%} of baseline")
        for item in comparison["improvements"]:
            click.echo(f"IMPROVEMENT {item['name']}: {item['ratio']:.2f}x baseline")
        if comparison["regressions"]:
            raise click.exceptions.Exit(1)
