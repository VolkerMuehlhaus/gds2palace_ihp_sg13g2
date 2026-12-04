"""scripts/palace_summary.py: GMRES iterations per solve from palace.json, and the warning for high counts."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import palace_summary as ps  # noqa: E402


def _palace_json(path, its, solves, dof=1000):
    os.makedirs(path, exist_ok=True)
    data = {
        "ElapsedTime": {"Durations": {"Total": 12.5}},
        "PeakMemoryMegabytes": {"Total": 2048.0},
        "Problem": {"DegreesOfFreedom": dof, "MeshElements": dof // 6},
        "LinearSolver": {"TotalIts": its, "TotalSolves": solves},
    }
    with open(os.path.join(path, "palace.json"), "w") as f:
        json.dump(data, f)


def _run_dir(tmp_path, max_its=400, complex_coarse=True):
    run = tmp_path / "model_data"
    run.mkdir()
    linear = {"MaxIts": max_its}
    if complex_coarse:
        linear["ComplexCoarseSolve"] = True
    config = {"Problem": {"Output": "output/model"}, "Solver": {"Linear": linear}}
    (run / "config.json").write_text(json.dumps(config))
    return run


def test_average_iterations():
    assert ps._average_iterations({"linear_its": 6701, "linear_solves": 33}) == 6701 / 33
    assert ps._average_iterations({"linear_its": 0, "linear_solves": 0}) is None   # nothing solved
    assert ps._average_iterations({"linear_its": None, "linear_solves": None}) is None   # older Palace
    assert ps._average_iterations(None) is None


def test_normal_run_no_warning(tmp_path):
    run = _run_dir(tmp_path)
    _palace_json(run / "output" / "model", its=17 * 20, solves=20)
    text, rows = ps.build_results_summary(str(run), "model")
    assert rows is None
    assert "Linear solves      : 20, 17.0 GMRES iterations per solve on average" in text
    assert "WARNING" not in text


def test_high_iterations_warn_with_maxits(tmp_path):
    run = _run_dir(tmp_path, max_its=400)
    _palace_json(run / "output" / "model", its=6701, solves=33)
    text, _rows = ps.build_results_summary(str(run), "model")
    assert "WARNING: 203 GMRES iterations per solve" in text
    assert "settings['solver_maxits'] (400)" in text
    assert "ComplexCoarseSolve" not in text      # already on: no hint


def test_high_iterations_without_complex_coarse_solve(tmp_path):
    run = _run_dir(tmp_path, complex_coarse=False)   # older models: Palace's real-only coarse solve
    _palace_json(run / "output" / "model", its=319 * 20, solves=20)
    text, _rows = ps.build_results_summary(str(run), "model")
    assert "WARNING: 319 GMRES iterations per solve" in text
    assert "settings['complex_coarse_solve'] = True" in text


def test_palace_json_without_linear_solver(tmp_path):
    run = _run_dir(tmp_path)
    path = run / "output" / "model"
    _palace_json(path, its=0, solves=0)
    data = json.loads((path / "palace.json").read_text())
    del data["LinearSolver"]
    (path / "palace.json").write_text(json.dumps(data))
    text, _rows = ps.build_results_summary(str(run), "model")
    assert "Linear solves" not in text and "WARNING" not in text


def test_amr_table_column_and_warning(tmp_path):
    run = _run_dir(tmp_path, max_its=400)
    out = run / "output" / "model"
    _palace_json(out / "iteration1", its=20 * 10, solves=10)
    _palace_json(out / "iteration2", its=150 * 10, solves=10)
    _palace_json(out, its=30 * 10, solves=10)
    text, rows = ps.build_results_summary(str(run), "model")
    assert len(rows) == 3
    header = text.splitlines()[1]
    assert "Avg its" in header
    assert "150.0" in text and "20.0" in text
    assert "WARNING: 150 GMRES iterations per solve" in text   # the worst pass decides
