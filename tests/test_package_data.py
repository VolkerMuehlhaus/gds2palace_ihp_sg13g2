"""Files that ship with the pip package besides the code: the agent guide AGENTS.md and the Palace smoke test model."""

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


def test_surface_impedance_table_is_in_the_wheel():
    tomllib = pytest.importorskip("tomllib")
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        setuptools = tomllib.load(f)["tool"]["setuptools"]
    # util_surface_impedance.py reads it for conductor_model = 'hybrid'
    assert "surface_data/*.json" in setuptools["package-data"]["gds2palace"]


def test_smoke_model_is_found():
    path = utilities.get_testdata_dir()
    assert path is not None
    for name in ("config.json", "port_information.json", "port-S.csv", "expected.json", "README.md"):
        assert os.path.isfile(os.path.join(path, name)), name
    assert any(f.endswith(".msh") for f in os.listdir(path))


def test_smoke_model_is_in_the_wheel():
    tomllib = pytest.importorskip("tomllib")
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        setuptools = tomllib.load(f)["tool"]["setuptools"]
    # get_testdata_dir() looks for gds2palace/testdata/palace_smoke in an installed package
    assert "testdata/palace_smoke/*" in setuptools["package-data"]["gds2palace"]
    for folder in ("elmer_smoke/*", "elmer_smoke/em/*", "elmer_smoke/thermal/*"):
        assert "testdata/" + folder in setuptools["package-data"]["gds2palace"], folder
    for module in ("check_palace", "install_palace", "check_system_libs", "check_elmer"):
        assert f"gds2palace.scripts.{module}" in setuptools["py-modules"], module
