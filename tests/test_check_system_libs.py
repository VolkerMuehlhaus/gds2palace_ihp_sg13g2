"""What check_system_libs reads from the output of ldd. The lines are from Rocky Linux 8 (gmsh 5.0.0) and Ubuntu."""
import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_system_libs.py"
spec = importlib.util.spec_from_file_location("check_system_libs", SCRIPT)
libs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(libs)

TOO_OLD = ("/venv/lib64/libgmsh.so.5.0: /lib64/libstdc++.so.6: version `GLIBCXX_3.4.26' not found "
           "(required by /venv/lib64/libgmsh.so.5.0)\n")
FOUND = "\tlinux-vdso.so.1 (0x00007ffd)\n\tlibstdc++.so.6 => /lib64/libstdc++.so.6 (0x00007f1)\n"
MISSING = "\tlibGLU.so.1 => not found\n"


@pytest.fixture
def ldd(tmp_path, monkeypatch):
    """Sets what ldd prints for gmsh"""
    library = tmp_path / "libgmsh.so.5.0"
    library.write_text("")
    monkeypatch.setattr(libs.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(libs, "gmsh_library", lambda: str(library))
    monkeypatch.setattr(libs, "pyside_plugin", lambda: (None, None))
    monkeypatch.setattr(libs, "distro_family", lambda: "rhel")

    def prints(stdout, stderr=""):
        monkeypatch.setattr(libs.subprocess, "run", lambda command, **_: subprocess.CompletedProcess(command, 0, stdout, stderr))
        return [str(library)]
    return prints


def test_a_library_that_is_too_old_is_not_missing(ldd):
    gmsh = ldd(TOO_OLD + FOUND)
    assert libs.missing_libraries(gmsh) == []
    assert libs.too_old_libraries(gmsh) == ["libstdc++.so.6 without GLIBCXX_3.4.26"]
    assert libs.too_old_libraries(ldd(FOUND, TOO_OLD)) == ["libstdc++.so.6 without GLIBCXX_3.4.26"], "on the other output"


def test_a_missing_library(ldd):
    gmsh = ldd(FOUND + MISSING)
    assert libs.missing_libraries(gmsh) == ["libGLU.so.1"] and libs.too_old_libraries(gmsh) == []


def test_the_report_names_the_older_gmsh_and_no_package(ldd, capsys):
    ldd(TOO_OLD + FOUND)
    assert libs.report() == 3
    text = capsys.readouterr().out
    assert '"gmsh<5"' in text and "dnf" not in text and "all system libraries" not in text
    ldd(TOO_OLD + MISSING)
    assert libs.report() == 3
    text = capsys.readouterr().out
    assert '"gmsh<5"' in text and "dnf install -y mesa-libGLU\n" in text
    ldd(FOUND)
    assert libs.report() == 0
