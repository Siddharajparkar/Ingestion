"""Task 600: the package has a working entry point and holds only code."""

import importlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_command_points_at_a_real_function():
    module, _, name = PYPROJECT["project"]["scripts"]["fieldserve-ingest"].partition(":")
    assert callable(getattr(importlib.import_module(module), name))


def test_only_the_code_package_is_shipped():
    assert PYPROJECT["tool"]["setuptools"]["packages"]["find"]["include"] == ["ingest*"]


def test_dependencies_are_pinned():
    assert all("==" in d for d in PYPROJECT["project"]["dependencies"])


def test_help_runs_without_a_database(capsys):
    from ingest.cli import main
    try:
        main(["--help"], env={})
    except SystemExit as stop:
        assert stop.code == 0
    assert "run" in capsys.readouterr().out
