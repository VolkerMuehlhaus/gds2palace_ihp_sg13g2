"""Files that ship with the pip package besides the code: here the agent guide AGENTS.md."""

import os

import pytest

from gds2palace import utilities

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def test_agents_guide_is_found():
    path = utilities.get_agents_guide_path()
    assert path is not None and os.path.basename(path) == "AGENTS.md" and os.path.isfile(path)


def test_agents_guide_is_in_the_wheel():
    tomllib = pytest.importorskip("tomllib")
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        setuptools = tomllib.load(f)["tool"]["setuptools"]
    # get_agents_guide_path() looks for gds2palace/guide/AGENTS.md in an installed package
    assert "gds2palace.guide" in setuptools["packages"]
    assert setuptools["package-dir"]["gds2palace.guide"] == "."
    assert setuptools["package-data"]["gds2palace.guide"] == ["AGENTS.md"]
