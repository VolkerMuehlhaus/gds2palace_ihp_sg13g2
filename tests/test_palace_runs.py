"""Solve the stored reference meshes with the installed Palace and compare with the stored results.

Marker `palace`, excluded by default: `python -m pytest tests -m palace`. Needs `run_palace` on PATH
(the wrapper that starts Palace, see scripts/README.md). The meshes under tests/golden/palace/ are
stored, not regenerated, so a difference comes from Palace, not from gmsh. Run this before a new
Palace version is accepted, and before the version floor of palace-solver is raised.

Each model folder holds config.json, <model>.msh, port_information.json and port-S.csv (the expected
result, from the Palace version named in tests/golden/palace/README.md). The test prints the largest
differences. Tolerances: those of check_palace (5e-3 dB and 0.05 degrees), which allow for version
differences in the direct solvers; measured 2026-12-04: Palace 0.19.0 against 0.20.0 differs by about
1e-3 dB on these models, two builds of the same version by about 1e-6.

UPDATE_GOLDEN=1 stores the results of this run as the new expected values.
"""

import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "golden", "palace")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import check_palace  # noqa: E402  (the smoke test module: CSV reader and comparison)

TOL_DB = check_palace.TOL_DB
TOL_DEG = check_palace.TOL_DEG

MODELS = sorted(d for d in os.listdir(GOLDEN) if os.path.isfile(os.path.join(GOLDEN, d, "config.json")))

pytestmark = pytest.mark.palace


@pytest.fixture(scope="module")
def run_palace():
    path = shutil.which("run_palace")
    if path is None:
        pytest.skip("run_palace is not on PATH: no Palace installation to test")
    return path


def solve(run_palace, model, workdir):
    src = os.path.join(GOLDEN, model)
    for name in os.listdir(src):
        if name.endswith((".json", ".msh")):
            shutil.copy(os.path.join(src, name), workdir)
    log_path = os.path.join(workdir, "palace.log")
    with open(log_path, "w") as log:
        proc = subprocess.run([run_palace, "config.json"], cwd=workdir, stdout=log, stderr=subprocess.STDOUT)
    with open(log_path, errors="replace") as f:
        text = f.read()
    assert proc.returncode == 0, f"run_palace failed for {model}; log tail:\n" + "\n".join(text.splitlines()[-10:])
    import json
    with open(os.path.join(src, "config.json")) as f:
        output_dir = json.load(f)["Problem"]["Output"]
    port_s = os.path.join(workdir, output_dir, "port-S.csv")
    assert os.path.isfile(port_s), f"no port-S.csv for {model}"
    assert "did NOT converge" not in text, f"Palace reported non-converged solves for {model}"
    return port_s, check_palace.palace_version(text)


@pytest.mark.parametrize("model", MODELS)
def test_reference_model(run_palace, model, tmp_path):
    port_s, version = solve(run_palace, model, str(tmp_path))
    cols, got = check_palace.read_port_s(port_s)
    expected_path = os.path.join(GOLDEN, model, "port-S.csv")
    if os.environ.get("UPDATE_GOLDEN"):
        shutil.copy(port_s, expected_path)
        pytest.skip(f"stored the result of Palace {version} as the expected values of {model}")
    exp_cols, expected = check_palace.read_port_s(expected_path)
    max_db, max_deg, where, ok = check_palace.compare(expected, got, TOL_DB, TOL_DEG)
    print(f"\n{model} with Palace {version}: max |diff| {max_db:.2e} dB ({where[0]} at {where[1]} GHz), "
          f"{max_deg:.2e} deg; limits {TOL_DB} dB, {TOL_DEG} deg")
    assert set(expected) == set(got), f"frequencies differ: {sorted(expected)} vs {sorted(got)}"
    assert ok, f"{model}: S-parameters differ from the stored values by {max_db:.2e} dB / {max_deg:.2e} deg"
