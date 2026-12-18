#!/usr/bin/env python3
"""Smoke test of the Elmer FEM installation that gds2palace models use.

Runs two small models that ship with gds2palace (gds2palace/testdata/elmer_smoke) through the same chain
as a real model: ElmerGrid converts the gmsh mesh, ElmerSolver solves. It checks

  - that ElmerGrid and ElmerSolver are found, as gds2palace finds them: in ELMER_HOME/bin, else on PATH,
  - a thermal model (setupThermal, create_elmer_thermal): a heat source on a TopMetal2 line, the chip
    backside at a fixed temperature. The heat that leaves through the backside must equal the input power,
    and the peak temperature must match the stored value,
  - an EM model (setupEM in Elmer mode, create_elmer): the thru line of the Palace smoke test. Its
    S-parameters must match the stored values and look like a thru line. gds2palace's EM recipes use the
    direct solver MUMPS; an Elmer build without MUMPS fails here, and the check says so,
  - the EM model on 2 processes with MPI (mpiexec on Windows, mpirun on Linux, as run_elmer uses them),
    when the launcher is found, against the run on one process,
  - that the Touchstone conversion works (combine_snp, else the shipped combine_extend_snp.py).

With an Elmer version other than the one that wrote the stored values, a larger difference is reported as
a version effect, not as a failure. It prints the differences and the run times, not only pass or fail.
Run time is never a criterion. Exit code 0 when everything passed, 1 when a check failed, 2 when it could
not run (no Elmer, no test data).

    python -m gds2palace.scripts.check_elmer [--thermal-only] [--np N] [--keep] [--testdata DIR]

Standard library only. The Touchstone step needs scikit-rf, as combine_snp always does.
"""

import argparse
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

try:
    import check_palace                                  # run as a file, next to check_palace.py
except ImportError:
    from gds2palace.scripts import check_palace

__version__ = "0.1.0"

# Tolerances. A self-built Windows Elmer 26.2 with MUMPS and the Ubuntu package of Elmer 26.2 gave the same
# results to 1e-7 dB on 2026-12-05, and 1 against 2 MPI processes to 1e-6 dB; other Elmer versions are not
# measured yet.
TOL_DB = 5e-3        # S-parameters against the stored values
TOL_DEG = 0.05
RANKS_TOL_DB = 2e-3  # 1 against N MPI processes
RANKS_TOL_DEG = 0.02
TOL_K = 0.05         # peak temperature against the stored value (the rise is about 23 K)
BALANCE_REL = 1e-3   # heat flow through the fixed-temperature face against the input power
S21_MIN_DB = -1.0    # physics of the shipped thru line, at every frequency
S11_MAX_DB = -25.0
TIMEOUT_S = 1800     # per ElmerSolver run; only catches a hung run

NO_ELMER = "Elmer not found"     # setupEM looks for this in the output


def find_elmer_program(name):
    """ElmerGrid or ElmerSolver as gds2palace finds them: ELMER_HOME/bin first, then PATH."""
    exe = name + ".exe" if platform.system() == "Windows" else name
    home = os.environ.get("ELMER_HOME", "")
    if home:
        candidate = os.path.join(home, "bin", exe)
        if os.path.isfile(candidate):
            return candidate
    return shutil.which(name)


def mpi_launcher():
    """(program, flag) of the MPI launcher that run_elmer uses, or (None, None)."""
    if platform.system() == "Windows":
        return shutil.which("mpiexec"), "-n"
    return shutil.which("mpirun"), "-np"


def run(cmd, cwd, log_name, timeout):
    """Run a command with its output in a log file. Returns (exit code or None on timeout, seconds, log)."""
    t0 = time.time()
    path = os.path.join(cwd, log_name)
    with open(path, "w") as log:
        try:
            code = subprocess.run(cmd, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code = None
        except OSError as e:
            log.write(f"could not start {cmd[0]}: {e}\n")
            code = -1
    with open(path, errors="replace") as f:
        return code, time.time() - t0, f.read()


def show_tail(text, n=8):
    for line in text.strip().splitlines()[-n:]:
        print("   | " + line)


def copy_model(src, dst):
    """The model files (sif, mesh, port information) without the stored results."""
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        if name.startswith("expected_") or name == "README.md":
            continue
        path = os.path.join(src, name)
        if os.path.isfile(path):
            shutil.copy(path, dst)


def mesh_file(folder):
    return next(n for n in sorted(os.listdir(folder)) if n.endswith(".msh"))


def convert_mesh(grid, workdir, partitions, timeout):
    """ElmerGrid as gds2palace calls it: the gmsh mesh to an Elmer mesh in 'mesh', split for MPI if asked."""
    code, _s, text = run([grid, "14", "2", mesh_file(workdir), "-autoclean", "-out", "mesh"], workdir,
                         "elmergrid.log", timeout)
    if code != 0 or not os.path.isfile(os.path.join(workdir, "mesh", "mesh.nodes")):
        print(f"   ElmerGrid failed (exit code {code}); last lines of its output:")
        show_tail(text)
        return False
    if partitions > 1:
        code, _s, text = run([grid, "2", "2", "mesh", "-partdual", "-metiskway", str(partitions)], workdir,
                             "elmergrid_partition.log", timeout)
        if code != 0:
            print(f"   ElmerGrid could not split the mesh into {partitions} parts (exit code {code}):")
            show_tail(text)
            return False
    return True


def read_names(path):
    """Column names of an Elmer SaveScalars file (the .names file), and its metadata lines."""
    columns, meta = [], {}
    with open(path, errors="replace") as f:
        for line in f:
            m = re.match(r"\s*(\d+):\s*[^:]*:\s*(.+?)\s*$", line)
            if m:
                columns.append(m.group(2))
            elif ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
    return columns, meta


def read_scalars(path):
    """Rows of an Elmer SaveScalars data file, as lists of floats."""
    with open(path) as f:
        return [[float(x) for x in line.split()] for line in f if line.strip()]


def elmer_version(names_path):
    """'26.2 (ec425e40a, 2026-11-23)' from the metadata of a .names file, or 'unknown'."""
    if not os.path.isfile(names_path):
        return "unknown"
    _c, meta = read_names(names_path)
    version = meta.get("Elmer version", "unknown")
    extra = ", ".join(v for v in (meta.get("Elmer revision"), meta.get("Elmer compilation date")) if v)
    return f"{version} ({extra})" if extra else version


def read_s_parameters(results_path):
    """Elmer's scalar_results of an EM model as {frequency_GHz: {column: value}}, with the column names of
    Palace's port-S.csv, so that check_palace.compare() works on both.
    Only for the smoke test, whose two ports are the same: the values are as Elmer wrote them. With ports of
    unequal size or impedance they need the correction of combine_extend_snp.py (elmer_port_weights)."""
    columns, _meta = read_names(results_path + ".names")
    omega = columns.index("angular frequency")
    cmf = [c for c in columns if c.startswith("cmf ") and not c.startswith("cmf im")]
    ports = int(round(math.sqrt(len(cmf))))
    table = {}
    for row in read_scalars(results_path):
        f_ghz = round(row[omega] / (2 * math.pi * 1e9), 9)
        values = {}
        for i in range(1, ports + 1):
            for j in range(1, ports + 1):
                re_col = columns.index(f"cmf {i} {j}") if f"cmf {i} {j}" in columns else columns.index(f"cmf {i}{j}")
                im_col = columns.index(f"cmf im {i} {j}") if f"cmf im {i} {j}" in columns else columns.index(f"cmf im {i}{j}")
                s = complex(row[re_col], row[im_col])
                values[f"|S[{i}][{j}]| (dB)"] = 20 * math.log10(max(abs(s), 1e-30))
                values[f"arg(S[{i}][{j}]) (deg.)"] = math.degrees(math.atan2(s.imag, s.real))
        table[f_ghz] = values
    return table


def solve(solver, workdir, nprocs, launcher, timeout):
    """ElmerSolver on one process, or with the MPI launcher. Returns (exit code, seconds, log)."""
    if nprocs > 1:
        program, flag = launcher
        cmd = [program, flag, str(nprocs), solver, "case.sif"]
    else:
        cmd = [solver]          # reads ELMERSOLVER_STARTINFO, as run_elmer does
    return run(cmd, workdir, f"elmersolver_np{nprocs}.log", timeout)


def check_thermal(grid, solver, data, workdir, expected, timeout, tol_k, failed):
    """Returns the Elmer version string of the run."""
    print("\n== thermal model: heat source on a TopMetal2 line, chip backside at a fixed temperature")
    src = os.path.join(data, "thermal")
    copy_model(src, workdir)
    if not convert_mesh(grid, workdir, 1, timeout):
        failed.append("ElmerGrid failed on the thermal model")
        return "unknown"
    code, seconds, text = solve(solver, workdir, 1, None, timeout)
    results = os.path.join(workdir, "thermal_results.dat")
    version = elmer_version(results + ".names")
    print(f"   ElmerSolver {version}, {seconds:.1f} s")
    if code != 0 or not os.path.isfile(results):
        print(f"   ElmerSolver failed (exit code {code}); last lines of its output:")
        show_tail(text)
        failed.append("the thermal model did not solve")
        return version

    t_min, t_max = read_scalars(results)[-1][:2]
    flow = sum(read_scalars(os.path.join(workdir, "thermal_heatflow.dat"))[-1])
    power, t_fixed = expected["thermal"]["power_w"], expected["thermal"]["fixed_temperature_k"]
    balance = abs(flow + power) / power
    ok = balance <= BALANCE_REL
    print(f"-- heat balance: {-flow * 1e3:.4f} mW leave through the backside, input {power * 1e3:.4f} mW "
          f"(difference {balance:.1e}, limit {BALANCE_REL:g}): {'ok' if ok else 'FAILED'}")
    if not ok:
        failed.append("the heat flow does not add up to the input power")
    ok = t_max > t_fixed
    print(f"-- physics: peak {t_max:.3f} K above the fixed {t_fixed:.1f} K: {'ok' if ok else 'FAILED'}")
    if not ok:
        failed.append("the thermal model has no temperature rise")

    stored = os.path.join(src, "expected_thermal_results.dat")
    stored_version = expected.get("elmer_version")
    diff = abs(t_max - read_scalars(stored)[-1][1])
    if diff <= tol_k:
        verdict = "ok"
    elif stored_version is None or version == stored_version:
        verdict = "FAILED"
        failed.append("the peak temperature differs from the stored value")
    else:
        verdict = f"differs; a version effect, not a failure: the stored value is from Elmer {stored_version}"
    print(f"-- stored peak temperature {read_scalars(stored)[-1][1]:.3f} K (Elmer {stored_version}), "
          f"this run {t_max:.3f} K, difference {diff:.3f} K (limit {tol_k:g} K): {verdict}")
    return version


def check_em(grid, solver, data, root, expected, args, launcher, failed):
    print("\n== EM model: the thru line of the Palace smoke test, direct solver MUMPS")
    src = os.path.join(data, "em")
    results = {}
    timings = {}
    nprocs_list = [1] + ([args.np] if args.np > 1 and launcher[0] else [])
    if args.np > 1 and not launcher[0]:
        print(f"   No MPI launcher ({'mpiexec' if platform.system() == 'Windows' else 'mpirun'}) found: only the "
              "run on one process. Models with more than one Elmer process (ELMER_MPI_THREADS) need it.")
    version = "unknown"
    for n in nprocs_list:
        workdir = os.path.join(root, f"em_np{n}")
        copy_model(src, workdir)
        check_palace.copy_combine_script(workdir)
        if not convert_mesh(grid, workdir, n, args.timeout):
            failed.append(f"ElmerGrid failed on the EM model ({n} processes)")
            continue
        code, seconds, text = solve(solver, workdir, n, launcher, args.timeout)
        path = os.path.join(workdir, "mesh", "scalar_results")
        version = elmer_version(path + ".names")
        timings[n] = seconds
        print(f"-- run on {n} process{'es' if n > 1 else ''}: {seconds:.1f} s")
        if code != 0 or not os.path.isfile(path):
            print(f"   ElmerSolver failed (exit code {code}); last lines of its output:")
            show_tail(text)
            if "mumps" in text.lower():
                print("   This Elmer build seems to have no MUMPS, the direct solver of gds2palace's EM recipes: Elmer "
                      "EM models can't run with it. Thermal models are not affected. Run Elmer EM models on Linux or "
                      "in WSL, or install an Elmer build with MUMPS.")
                failed.append("Elmer EM models can't run: no MUMPS")
            else:
                failed.append(f"the EM model did not solve on {n} process{'es' if n > 1 else ''}")
            continue
        results[n] = (path, read_s_parameters(path))

    if 1 in results and len(results) == 2:
        max_db, max_deg, _where, ok = check_palace.compare(results[1][1], results[args.np][1], RANKS_TOL_DB, RANKS_TOL_DEG)
        print(f"-- 1 against {args.np} processes: max |diff| {max_db:.2e} dB, {max_deg:.2e} deg "
              f"(limits {RANKS_TOL_DB:g} dB, {RANKS_TOL_DEG:g} deg): {'ok' if ok else 'FAILED'}")
        if not ok:
            failed.append(f"1 and {args.np} processes disagree")

    if 1 not in results:
        return version
    table = results[1][1]
    stored = read_s_parameters(os.path.join(src, "expected_scalar_results"))
    stored_version = expected.get("elmer_version")
    max_db, max_deg, where, ok = check_palace.compare(stored, table, args.tol_db, args.tol_deg)
    if ok:
        verdict = "ok"
    elif stored_version is None or version == stored_version:
        verdict = "FAILED"
        failed.append("S-parameters differ from the stored values")
    else:
        verdict = f"differs; a version effect, not a failure: the stored values are from Elmer {stored_version}"
    at = f" ({where[0]} at {where[1]} GHz)" if where[0] else ""
    print(f"-- stored values (Elmer {stored_version}): max |diff| {max_db:.2e} dB{at}, "
          f"{max_deg:.2e} deg (limits {args.tol_db:g} dB, {args.tol_deg:g} deg): {verdict}")
    print("   f (GHz)      |S11| dB expected / got         |S21| dB expected / got")
    s11, s21 = "|S[1][1]| (dB)", "|S[2][1]| (dB)"
    for f in sorted(table):
        e = stored.get(f, {})
        print(f"   {f:8.3f}   {e.get(s11, float('nan')):10.4f} / {table[f][s11]:10.4f}"
              f"   {e.get(s21, float('nan')):10.4f} / {table[f][s21]:10.4f}")

    worst11 = max(v[s11] for v in table.values())
    worst21 = min(v[s21] for v in table.values())
    ok = worst21 >= S21_MIN_DB and worst11 <= S11_MAX_DB
    print(f"-- physics of the thru line: worst |S21| {worst21:.3f} dB (limit {S21_MIN_DB} dB), worst |S11| "
          f"{worst11:.2f} dB (limit {S11_MAX_DB} dB): {'ok' if ok else 'FAILED'}")
    if not ok:
        failed.append("the thru line does not look like a thru line")

    ok, how, message = check_palace.convert_touchstone(os.path.join(root, "em_np1"), sys.executable)
    print(f"-- Touchstone conversion with {how}: {'ok, ' + message if ok else 'FAILED: ' + message}")
    if not ok:
        failed.append("Touchstone conversion failed")
    return version


def testdata_dir():
    pkg = check_palace.package_dir()
    if pkg is None:
        return None
    candidate = os.path.join(pkg, "testdata", "elmer_smoke")
    return candidate if os.path.isfile(os.path.join(candidate, "expected.json")) else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Smoke test of the Elmer FEM installation used by gds2palace.")
    parser.add_argument("--thermal-only", action="store_true", help="only the thermal model (setupThermal)")
    parser.add_argument("--np", type=int, default=2, help="MPI processes for the second EM run (default 2; 1: none)")
    parser.add_argument("--tol-db", type=float, default=TOL_DB, help=f"tolerance against stored values, dB (default {TOL_DB})")
    parser.add_argument("--tol-deg", type=float, default=TOL_DEG, help=f"tolerance against stored values, degrees (default {TOL_DEG})")
    parser.add_argument("--tol-k", type=float, default=TOL_K, help=f"tolerance of the peak temperature, K (default {TOL_K})")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S,
                        help=f"seconds after which an ElmerSolver run is treated as hung (default {TIMEOUT_S})")
    parser.add_argument("--keep", action="store_true", help="keep the temporary run folder and print its path")
    parser.add_argument("--testdata", default=None, help="folder with the thermal and em test models (default: the shipped one)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    data = args.testdata or testdata_dir()
    if data is None:
        print("ERROR: the smoke test models were not found (gds2palace/testdata/elmer_smoke). Is gds2palace installed?")
        return 2
    solver, grid = find_elmer_program("ElmerSolver"), find_elmer_program("ElmerGrid")
    if solver is None or grid is None:
        missing = " and ".join(n for n, p in (("ElmerSolver", solver), ("ElmerGrid", grid)) if p is None)
        print(f"ERROR: {NO_ELMER}: {missing} is missing. gds2palace looks in ELMER_HOME/bin, then on PATH. Install "
              "Elmer FEM (https://www.elmerfem.org/), and on Windows set ELMER_HOME to its folder.")
        return 2
    with open(os.path.join(data, "expected.json")) as f:
        expected = json.load(f)
    launcher = mpi_launcher()

    print(f"Elmer smoke test: ElmerSolver = {solver}")
    print(f"   ElmerGrid = {grid}")
    print(f"   MPI launcher = {launcher[0] or 'none found'}")
    root = tempfile.mkdtemp(prefix="elmer_smoke_")
    print(f"   run folder {root}")
    failed = []
    version = check_thermal(grid, solver, data, os.path.join(root, "thermal"), expected, args.timeout, args.tol_k, failed)
    if not args.thermal_only:
        version_em = check_em(grid, solver, data, root, expected, args, launcher, failed)
        version = version if version != "unknown" else version_em

    print()
    if failed:
        print("Elmer smoke test FAILED: " + "; ".join(failed))
        print(f"   run folder kept: {root}")
        return 1
    what = "thermal models" if args.thermal_only else "thermal and EM models"
    print(f"Elmer {version} is ready for {what}: {solver}")
    if args.keep:
        print(f"   run folder kept: {root}")
    else:
        shutil.rmtree(root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
