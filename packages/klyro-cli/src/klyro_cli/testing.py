from __future__ import annotations

import contextlib
from collections.abc import Mapping, Sequence
from pathlib import Path

from click.testing import CliRunner, Result

from klyro_cli.main import cli

__all__ = ["invoke_cli"]


def invoke_cli(
    args: Sequence[str],
    *,
    cwd: str | Path | None = None,
    input: str | None = None,
    env: Mapping[str, str] | None = None,
    catch_exceptions: bool = True,
) -> Result:
    """Invoke the default Klyro CLI in an optional working directory.

    The working directory is restored after the invocation. This helper is
    intended for tests; production commands run through the console script.
    """
    runner = CliRunner()
    if cwd is None:
        return runner.invoke(
            cli,
            list(args),
            input=input,
            env=dict(env) if env is not None else None,
            catch_exceptions=catch_exceptions,
        )
    with contextlib.chdir(Path(cwd)):
        return runner.invoke(
            cli,
            list(args),
            input=input,
            env=dict(env) if env is not None else None,
            catch_exceptions=catch_exceptions,
        )
