"""The Elmer smoke test check_elmer: reading Elmer's result files and the stored results, finding Elmer as
gds2palace does, the message without Elmer. Marker `elmer` (excluded by default, `python -m pytest tests -m elmer`)
runs the whole check with the installed Elmer (ELMER_HOME or PATH), a few seconds."""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import check_elmer  # noqa: E402

from gds2palace import utilities  # noqa: E402

DATA = utilities.get_testdata_dir("elmer_smoke")


def test_smoke_models_are_found_with_their_stored_results():
    assert DATA is not None and DATA == os.path.normpath(check_elmer.testdata_dir())
    for part, names in (("thermal", ["case.sif", "ELMERSOLVER_STARTINFO", "expected_thermal_results.dat",
                                     "expected_thermal_heatflow.dat"]),
                        ("em", ["case.sif", "physics.sif", "quadratic-direct.sif", "frequencies.dat",
                                "port_information.json", "ELMERSOLVER_STARTINFO", "expected_scalar_results"])):
        for name in names:
            assert os.path.isfile(os.path.join(DATA, part, name)), f"{part}/{name}"
        assert check_elmer.mesh_file(os.path.join(DATA, part)).endswith(".msh")


def test_stored_s_parameters_are_a_thru_line():
    table = check_elmer.read_s_parameters(os.path.join(DATA, "em", "expected_scalar_results"))
    assert sorted(table) == [1.0, 60.0]
    for values in table.values():
        assert -1.0 < values["|S[2][1]| (dB)"] < 0 and values["|S[1][1]| (dB)"] < -25
        assert abs(values["|S[2][1]| (dB)"] - values["|S[1][2]| (dB)"]) < 1e-6        # reciprocal
        assert -180 <= values["arg(S[2][1]) (deg.)"] <= 180


def test_stored_thermal_results_balance():
    t_min, t_max = check_elmer.read_scalars(os.path.join(DATA, "thermal", "expected_thermal_results.dat"))[-1]
    flow = check_elmer.read_scalars(os.path.join(DATA, "thermal", "expected_thermal_heatflow.dat"))[-1]
    assert t_max > 300 and abs(sum(flow) + 0.01) < 1e-5
    assert check_elmer.elmer_version(os.path.join(DATA, "thermal", "expected_thermal_results.dat.names")).startswith("26.2")


def test_model_copy_leaves_out_the_stored_results(tmp_path):
    check_elmer.copy_model(os.path.join(DATA, "em"), str(tmp_path))
    names = os.listdir(tmp_path)
    assert "case.sif" in names and not any(n.startswith("expected_") for n in names)


def test_elmer_home_comes_first(monkeypatch, tmp_path):
    exe = "ElmerSolver.exe" if os.name == "nt" else "ElmerSolver"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / exe).write_text("")
    monkeypatch.setenv("ELMER_HOME", str(tmp_path))
    assert check_elmer.find_elmer_program("ElmerSolver") == str(tmp_path / "bin" / exe)


def test_without_elmer_it_says_so(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ELMER_HOME", "")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert check_elmer.main([]) == 2
    out = capsys.readouterr().out
    assert check_elmer.NO_ELMER in out and "ELMER_HOME" in out


@pytest.mark.elmer
def test_installed_elmer_passes_the_smoke_test(capsys):
    if check_elmer.find_elmer_program("ElmerSolver") is None:
        pytest.skip("no Elmer (ELMER_HOME or PATH)")
    code = check_elmer.main([])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "is ready for thermal and EM models" in out
