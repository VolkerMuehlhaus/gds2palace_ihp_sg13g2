#!/usr/bin/env python3
"""Smoke test of the Palace installation that gds2palace models use.

Runs a small thru-line model that ships with gds2palace (gds2palace/testdata/palace_smoke) through the
same chain as a real model: the `run_palace` wrapper on PATH, then `combine_snp` (or the shipped
combine_extend_snp.py) for the Touchstone file. It checks

  - that Palace runs and writes S-parameters,
  - the S-parameters against the stored values, within a tolerance for small Palace version differences;
    with a Palace version other than the one that wrote the stored values, a larger difference is
    reported as a version effect, not as a failure (0.18.1 differs from 0.20.0 by 0.1 dB in |S11|),
  - the physics of a thru line: |S21| near 0 dB, |S11| well below -30 dB,
  - 1 rank against 2 ranks, where the wrapper honours PALACE_NP; otherwise it reports that,
  - that the Touchstone conversion works.

It prints the differences and the run times, not only pass or fail. Run time is never a criterion.
Exit code 0 when everything passed, 1 when a check failed, 2 when it could not run (no run_palace, no
test data).

    python -m gds2palace.scripts.check_palace [--run-palace PATH] [--keep] [--tol-db X] [--tol-deg X]

Standard library only. The Touchstone step needs scikit-rf, as combine_snp always does.
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

__version__ = "0.1.0"

# Tolerances, from measurements on 2026-12-04 with the shipped thru line: Palace 0.19.0 against the stored
# 0.20.0 values differed by 8e-4 dB and 6e-4 deg; 1 against 2 ranks of 0.20.0 by 2.6e-4 dB and 1.5e-3 deg
# (the direct solvers partition differently). A solver problem shows up as 0.01 dB or more.
TOL_DB = 5e-3        # stored values, across Palace versions
TOL_DEG = 0.05
RANKS_TOL_DB = 2e-3  # 1 rank against 2 ranks of the same Palace
RANKS_TOL_DEG = 0.02
S21_MIN_DB = -1.0    # physics of the shipped thru line, at every frequency
S11_MAX_DB = -25.0
TIMEOUT_S = 1800     # per Palace run; only catches a hung run. Run time is reported, never judged: the model
                     # solves in seconds on a workstation and may take a minute or more on a laptop or in WSL


def package_dir():
    """The folder of the installed gds2palace package, found without importing it (its imports need gmsh
    and gdstk, which the Palace check does not). None when gds2palace is not installed."""
    import importlib.util
    try:
        spec = importlib.util.find_spec("gds2palace")
    except (ImportError, ValueError):
        spec = None
    if spec is not None and spec.submodule_search_locations:
        return list(spec.submodule_search_locations)[0]
    here = os.path.dirname(os.path.abspath(__file__))           # a repository clone: scripts/ next to workflow/
    candidate = os.path.join(here, "..", "workflow", "gds2palace")
    return os.path.normpath(candidate) if os.path.isdir(candidate) else None


def testdata_dir():
    """The folder with the shipped smoke model, or None."""
    pkg = package_dir()
    if pkg is None:
        return None
    candidate = os.path.join(pkg, "testdata", "palace_smoke")
    return candidate if os.path.isfile(os.path.join(candidate, "config.json")) else None


def copy_combine_script(workdir):
    """The combine_extend_snp.py of this gds2palace, next to the model, as create_run_script() does."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "combine_extend_snp.py"),
                      os.path.join(package_dir() or "", "scripts", "combine_extend_snp.py")):
        if os.path.isfile(candidate):
            shutil.copy(candidate, os.path.join(workdir, "combine_extend_snp.py"))
            return True
    return False


def read_port_s(path):
    """Palace's port-S.csv as {frequency_GHz: {column: value}}, plus the column names."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    header = [h.strip() for h in rows[0]]
    data = {}
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        values = [float(x) for x in r]
        data[round(values[0], 9)] = dict(zip(header[1:], values[1:]))
    return header[1:], data


def compare(a, b, tol_db, tol_deg):
    """Largest differences between two port-S tables. Returns (max_db, max_deg, where, ok)."""
    max_db = max_deg = 0.0
    where = ("", None)
    for f in sorted(set(a) & set(b)):
        for col in a[f]:
            if col not in b[f]:
                continue
            d = abs(a[f][col] - b[f][col])
            if "(dB)" in col and d > max_db:
                max_db, where = d, (col, f)
            if "(deg" in col:
                d = min(d, 360.0 - d)
                if d > max_deg:
                    max_deg = d
    ok = max_db <= tol_db and max_deg <= tol_deg and set(a) == set(b)
    return max_db, max_deg, where, ok


def palace_version(log_text):
    m = re.search(r"(?:Git changeset ID|Palace version):\s*(\S+)", log_text)
    return m.group(1) if m else "unknown"


def ranks_used(log_text):
    m = re.search(r"Running with (\d+) MPI process", log_text)
    return int(m.group(1)) if m else None


def run_palace_once(run_palace, workdir, np_value, config, output_dir, timeout):
    """One Palace run through the wrapper. Returns (seconds, log_text, port_s_path or None)."""
    env = dict(os.environ, PALACE_NP=str(np_value))
    t0 = time.time()
    with open(os.path.join(workdir, f"palace_np{np_value}.log"), "w") as log:
        try:
            proc = subprocess.run([run_palace, config], cwd=workdir, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=timeout)
        except subprocess.TimeoutExpired:
            print(f"   run_palace did not finish within {timeout} s and was stopped (a hung run?)")
            return time.time() - t0, "", None
    seconds = time.time() - t0
    with open(os.path.join(workdir, f"palace_np{np_value}.log"), errors="replace") as f:
        text = f.read()
    port_s = os.path.join(workdir, output_dir, "port-S.csv")
    if proc.returncode != 0:
        print(f"   run_palace exited with code {proc.returncode}; last lines of the log:")
        for line in text.strip().splitlines()[-8:]:
            print("   | " + line)
    return seconds, text, (port_s if os.path.isfile(port_s) else None)


def convert_touchstone(workdir, python):
    """combine_snp from PATH, else the shipped combine_extend_snp.py. Returns (ok, how, message)."""
    combine = shutil.which("combine_snp")
    if combine:
        cmd, how = [combine], "combine_snp"
    elif os.path.isfile(os.path.join(workdir, "combine_extend_snp.py")):
        cmd, how = [python, os.path.join(workdir, "combine_extend_snp.py")], "python combine_extend_snp.py"
    else:
        cmd, how = [python, "-m", "gds2palace.scripts.combine_extend_snp"], "python -m gds2palace.scripts.combine_extend_snp"
    proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True)
    snp = sorted(os.path.relpath(os.path.join(root, f), workdir)
                 for root, _dirs, files in os.walk(workdir) for f in files if re.search(r"\.s\d+p$", f))
    if proc.returncode == 0 and snp:
        return True, how, ", ".join(snp)
    hint = ""
    if "skrf" in proc.stderr or "scikit" in proc.stderr.lower():
        hint = " (scikit-rf is not installed: pip install scikit-rf)"
    return False, how, (proc.stderr.strip().splitlines() or ["no Touchstone file written"])[-1] + hint


def main(argv=None):
    parser = argparse.ArgumentParser(description="Smoke test of the Palace installation used by gds2palace.")
    parser.add_argument("--test", action="store_true", help="run the test (the default; accepted for clarity)")
    parser.add_argument("--run-palace", default=None, help="the run_palace wrapper to use (default: the one on PATH)")
    parser.add_argument("--np", type=int, default=2, help="ranks for the second run (default 2)")
    parser.add_argument("--tol-db", type=float, default=TOL_DB, help=f"tolerance against stored values, dB (default {TOL_DB})")
    parser.add_argument("--tol-deg", type=float, default=TOL_DEG, help=f"tolerance against stored values, degrees (default {TOL_DEG})")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S,
                        help=f"seconds after which a Palace run is treated as hung (default {TIMEOUT_S})")
    parser.add_argument("--keep", action="store_true", help="keep the temporary run folder and print its path")
    parser.add_argument("--testdata", default=None, help="folder with config.json, mesh and expected port-S.csv (default: the shipped one)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    data = args.testdata or testdata_dir()
    if data is None:
        print("ERROR: the smoke test model was not found (gds2palace/testdata/palace_smoke). Is gds2palace installed?")
        return 2
    run_palace = args.run_palace or shutil.which("run_palace")
    if run_palace is None or not os.access(run_palace, os.X_OK):
        print("ERROR: no run_palace on PATH. Palace is started through this wrapper script, see scripts/README.md "
              "of gds2palace. Install Palace and write run_palace, or pass --run-palace PATH.")
        return 2

    with open(os.path.join(data, "config.json")) as f:
        config = json.load(f)
    output_dir = config["Problem"]["Output"]
    expected_path = os.path.join(data, "port-S.csv")
    expected_version = None
    if os.path.isfile(os.path.join(data, "expected.json")):
        with open(os.path.join(data, "expected.json")) as f:
            expected_version = json.load(f).get("palace_version")

    workdir = tempfile.mkdtemp(prefix="palace_smoke_")
    for name in os.listdir(data):
        if name.endswith((".json", ".msh")) and name != "port-S.csv":
            shutil.copy(os.path.join(data, name), workdir)
    copy_combine_script(workdir)

    print(f"Palace smoke test: {os.path.basename(data)} model, run_palace = {run_palace}")
    print(f"   run folder {workdir}")
    failed = []
    results = {}
    timings = {}
    ranks = {}
    version = "unknown"
    for np_value in (1, args.np):
        print(f"\n-- run with PALACE_NP={np_value}")
        seconds, text, port_s = run_palace_once(run_palace, workdir, np_value, "config.json", output_dir, args.timeout)
        version = palace_version(text)
        ranks[np_value] = ranks_used(text)
        timings[np_value] = seconds
        print(f"   Palace {version}, {ranks[np_value]} MPI processes, {seconds:.1f} s")
        if port_s is None:
            failed.append(f"run with PALACE_NP={np_value} wrote no port-S.csv")
            continue
        results[np_value] = read_port_s(port_s)
        saved = os.path.join(workdir, f"output_np{np_value}")
        shutil.copytree(os.path.join(workdir, output_dir), saved)
        if np_value != args.np:
            shutil.rmtree(os.path.join(workdir, output_dir))

    if len(results) == 2:
        if ranks[1] == ranks[args.np]:
            print(f"\n-- 1 rank against {args.np} ranks: not compared. The wrapper does not honour PALACE_NP "
                  f"(both runs used {ranks[1]} processes); it hard-codes the core count.")
        else:
            max_db, max_deg, where, ok = compare(results[1][1], results[args.np][1], RANKS_TOL_DB, RANKS_TOL_DEG)
            print(f"\n-- 1 rank against {args.np} ranks: max |diff| {max_db:.2e} dB, {max_deg:.2e} deg "
                  f"(limits {RANKS_TOL_DB:g} dB, {RANKS_TOL_DEG:g} deg): {'ok' if ok else 'FAILED'}")
            if not ok:
                failed.append("1 rank and 2 ranks disagree")

    last = results.get(args.np) or results.get(1)
    if last is not None:
        cols, table = last
        if os.path.isfile(expected_path):
            exp_cols, expected = read_port_s(expected_path)
            max_db, max_deg, where, ok = compare(expected, table, args.tol_db, args.tol_deg)
            same_version = expected_version is None or version == expected_version
            if ok:
                verdict = "ok"
            elif same_version:
                verdict = "FAILED"
            else:
                verdict = (f"differs; a version effect, not a failure: the stored values are from Palace "
                           f"{expected_version}, this is {version}")
            print(f"\n-- stored values (from Palace {expected_version or 'unknown'}): max |diff| {max_db:.2e} dB "
                  f"({where[0]} at {where[1]} GHz), {max_deg:.2e} deg (limits {args.tol_db:g} dB, {args.tol_deg:g} deg): {verdict}")
            if set(expected) != set(table):
                print(f"   frequencies differ: expected {sorted(expected)}, got {sorted(table)}")
            print("   f (GHz)      |S11| dB expected / got         |S21| dB expected / got")
            for f in sorted(table):
                e = expected.get(f, {})
                s11, s21 = "|S[1][1]| (dB)", "|S[2][1]| (dB)"
                print(f"   {f:8.3f}   {e.get(s11, float('nan')):10.4f} / {table[f].get(s11, float('nan')):10.4f}"
                      f"   {e.get(s21, float('nan')):10.4f} / {table[f].get(s21, float('nan')):10.4f}")
            if not ok and same_version:
                failed.append("S-parameters differ from the stored values")
        else:
            print("\n-- stored values: none in the test data, not compared")

        s11 = max(v.get("|S[1][1]| (dB)", -999) for v in table.values())
        s21 = min(v.get("|S[2][1]| (dB)", 999) for v in table.values())
        ok = s21 >= S21_MIN_DB and s11 <= S11_MAX_DB
        print(f"\n-- physics of the thru line: worst |S21| {s21:.3f} dB (limit {S21_MIN_DB} dB), "
              f"worst |S11| {s11:.2f} dB (limit {S11_MAX_DB} dB): {'ok' if ok else 'FAILED'}")
        if not ok:
            failed.append("the thru line does not look like a thru line")

        ok, how, message = convert_touchstone(workdir, sys.executable)
        print(f"\n-- Touchstone conversion with {how}: {'ok, ' + message if ok else 'FAILED: ' + message}")
        if not ok:
            failed.append("Touchstone conversion failed")

    print("\n-- run times: " + ", ".join(f"{n} rank{'s' if n != 1 else ''} {s:.1f} s" for n, s in timings.items())
          + " (the model solves in seconds on a workstation and may take a minute or more on a laptop or in WSL)")

    print()
    if failed:
        print("Palace smoke test FAILED: " + "; ".join(failed))
        print(f"   run folder kept: {workdir}")
        return 1
    print(f"Palace {version} is ready: {run_palace}")
    if args.keep:
        print(f"   run folder kept: {workdir}")
    else:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
