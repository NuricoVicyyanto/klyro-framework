from __future__ import annotations

import json
import shutil

# subprocess is used only to invoke the project's fixed npm scripts.
import subprocess  # nosec B404
from pathlib import Path

import click

from klyro_cli.generators import GeneratorError, generate_view, locate_project_root
from klyro_view import AssetConfig, AssetManager

__all__ = [
    "assets_build_command",
    "assets_dev_command",
    "assets_manifest_command",
    "make_view_command",
    "view_clear_command",
]


def _root() -> Path:
    try:
        return locate_project_root()
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc


@click.command("make:view")
@click.argument("name", required=False)
@click.option("--force", is_flag=True, help="Overwrite an existing view.")
@click.option("--no-interaction", is_flag=True, help="Fail instead of prompting.")
def make_view_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create a template in resources/views/pages."""
    if name is None:
        if no_interaction:
            raise click.ClickException("View name is required in non-interactive mode")
        name = click.prompt("View name", type=str)
    try:
        artifact = generate_view(name, force=force)
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc
    action = "Updated" if artifact.overwritten else "Created"
    click.echo(f"{action} {artifact.relative_path} ({artifact.class_name})")
    click.echo(f"  {artifact.hint}")


@click.command("view:clear")
def view_clear_command() -> None:
    """Remove compiled view cache files."""
    root = _root()
    removed = 0
    for relative in ("storage/framework/views", "storage/framework/cache/views"):
        directory = root / relative
        if directory.exists():
            shutil.rmtree(directory)
            removed += 1
    click.echo(f"Cleared {removed} view cache director{'y' if removed == 1 else 'ies'}.")


def _asset_manager(root: Path) -> AssetManager:
    return AssetManager(AssetConfig(base_path=str(root)))


def _run_npm(root: Path, script: str) -> None:
    if not (root / "package.json").is_file():
        raise click.ClickException(
            "package.json is required for Vite commands; create a Vite frontend first"
        )
    npm = shutil.which("npm")
    if npm is None:
        raise click.ClickException("npm is not installed or not available on PATH")
    result = subprocess.run(  # nosec B603
        [npm, "run", script],
        cwd=root,
        check=False,
    )
    if result.returncode != 0:
        raise click.ClickException(f"npm run {script} failed with exit code {result.returncode}")


@click.command("assets:build")
@click.option("--vite", is_flag=True, help="Run the project's Vite production build.")
def assets_build_command(vite: bool) -> None:
    """Fingerprint local assets or run the optional Vite build."""
    root = _root()
    if vite:
        _run_npm(root, "build")
        click.echo("Vite build completed.")
        return
    manager = _asset_manager(root)
    try:
        manifest = manager.build()
    except Exception as exc:
        raise click.ClickException(f"Asset build failed: {type(exc).__name__}: {exc}") from exc
    click.echo(f"Built {len(manifest)} asset(s) into {manager.build_dir}.")


@click.command("assets:dev")
def assets_dev_command() -> None:
    """Run the project's Vite development server."""
    _run_npm(_root(), "dev")


@click.command("assets:manifest")
def assets_manifest_command() -> None:
    """Write or display the local asset manifest."""
    root = _root()
    manager = _asset_manager(root)
    try:
        manifest = manager.manifest()
        if not manifest:
            manifest = manager.build()
    except Exception as exc:
        raise click.ClickException(f"Asset manifest failed: {type(exc).__name__}: {exc}") from exc
    click.echo(json.dumps(manifest, indent=2, sort_keys=True))
    click.echo(f"Manifest: {manager.manifest_path}")
