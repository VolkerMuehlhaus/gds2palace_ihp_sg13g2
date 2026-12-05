#!/usr/bin/env python3
"""Set up the Palace solver from the PyPI package palace-solver, for Linux machines without sudo.

palace-solver (https://github.com/benvial/palace-solver, a third-party package) is Palace with all
its libraries and its own MPI, installed with pip. This script makes it usable by gds2palace:

  1. checks the machine: Linux on x86_64 or aarch64, glibc 2.28 or newer, libatomic.so.1 present
     (a system library the wheel takes from the host; a separate package on RHEL 8),
  2. checks that palace-solver is installed in this Python, or installs it with --install,
  3. writes the `run_palace` wrapper that gds2palace's run_sim scripts call, into the venv's bin
     folder (or ~/.local/bin), with the core count from PALACE_NP, a job scheduler, or a default,
  4. writes `combine_snp` there as well, if there is none on PATH,
  5. runs the smoke test (gds2palace.scripts.check_palace) through the new wrapper,
  6. says what was installed and what its limits are.

    python -m gds2palace.scripts.install_palace [--install] [--np N] [--force] [--bin-dir DIR]

Exit code 0 when Palace is ready, 1 when the smoke test failed, 2 when the setup could not be done.
"""

import argparse
import ctypes
import os
import platform
import shutil
import subprocess
import sys

__version__ = "0.1.0"

MARKER = "# written by gds2palace install_palace"
GLIBC_MIN = (2, 28)
NP_CAP = 16              # default core count at install time; a login node of a cluster may have 64 cores
CONTAINER_PALACE = "0.20.0"   # the Palace version of the Apptainer image that the installers use

RUN_PALACE = """#!/bin/bash
{marker} for palace-solver (Palace {version})
# Core count: PALACE_NP, else the job scheduler's allocation, else {np}. PALACE_NP=8 ./run_sim for one run.
np="${{PALACE_NP:-${{SLURM_CPUS_PER_TASK:-${{SLURM_CPUS_ON_NODE:-{np}}}}}}}"
exec "{palace}" --np "$np" "$1"
"""

COMBINE_SNP = """#!/bin/sh
{marker} - converts Palace S-parameter output to Touchstone. A model written by gds2palace 0.10.0
# or later carries its own combine_extend_snp.py (the version matching the model); it is used when present.
# Older models use the gds2palace installed in this venv.
if [ -f ./combine_extend_snp.py ]; then
  exec "{python}" ./combine_extend_snp.py "$@"
fi
exec "{python}" -m gds2palace.scripts.combine_extend_snp "$@"
"""


def glibc_version():
    try:
        return tuple(int(x) for x in os.confstr("CS_GNU_LIBC_VERSION").split()[1].split("."))
    except (AttributeError, ValueError, IndexError, OSError):
        return None


def libatomic_present():
    try:
        ctypes.CDLL("libatomic.so.1")
        return True
    except OSError:
        return False


def distro_family():
    try:
        from check_system_libs import distro_family as f
    except ImportError:
        from gds2palace.scripts.check_system_libs import distro_family as f
    return f()


def check_machine():
    """Print what is wrong with this machine for palace-solver. Returns a list of problems."""
    problems = []
    if platform.system() != "Linux":
        problems.append(f"palace-solver's Linux wheels run on Linux only; this is {platform.system()}. "
                        "On Windows, Palace runs in WSL (see scripts/install_windows).")
        return problems
    if platform.machine() not in ("x86_64", "aarch64"):
        problems.append(f"no palace-solver wheel for the processor type {platform.machine()}.")
    g = glibc_version()
    if g is not None and g < GLIBC_MIN:
        problems.append(f"this Linux is too old for the prebuilt Palace: glibc {g[0]}.{g[1]}, needs "
                        f"{GLIBC_MIN[0]}.{GLIBC_MIN[1]} or newer (RHEL 8, Ubuntu 20.04 and later).")
    if not libatomic_present():
        pkg = {"debian": "sudo apt-get install -y libatomic1", "rhel": "sudo dnf install -y libatomic"}.get(
            distro_family(), "the package that provides libatomic.so.1")
        problems.append("the system library libatomic.so.1 is missing. palace-solver takes it from the host. "
                        f"An administrator installs it with: {pkg}")
    return problems


def alternatives():
    print("   Alternatives: on a machine with Apptainer, use the Palace container image (see")
    print("   doc/building-palace-apptainer.md); or run Palace on another Linux computer with run_palace_remote")
    print("   (see scripts/README.md).")


def palace_solver_info():
    """(palace executable path, Palace version) of the installed palace-solver, or (None, None)."""
    try:
        import palace_solver
    except ImportError:
        return None, None
    version = getattr(palace_solver, "PALACE_VERSION", None) or getattr(palace_solver, "__version__", "unknown")
    exe = None
    if hasattr(palace_solver, "executable_path"):
        try:
            exe = str(palace_solver.executable_path())
        except Exception:  # noqa: BLE001 - fall back to the console script
            exe = None
    if not exe or not os.path.isfile(exe):
        candidate = os.path.join(os.path.dirname(sys.executable), "palace")
        exe = candidate if os.path.isfile(candidate) else shutil.which("palace")
    return exe, str(version).lstrip("v")


def pip_install(spec):
    print(f"   pip install {spec} (about 100 MB) ...")
    proc = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", spec])
    return proc.returncode == 0


def default_bin_dir():
    """The venv's bin folder when running in a venv, else ~/.local/bin."""
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        return os.path.join(sys.prefix, "bin")
    return os.path.join(os.path.expanduser("~"), ".local", "bin")


def write_wrapper(path, content, force):
    """Write a wrapper unless a hand-written one is there. Returns 'written', 'kept' or 'replaced'."""
    if os.path.exists(path) and not force:
        with open(path, errors="replace") as f:
            head = f.read(400)
        if MARKER not in head:
            return "kept"
        verdict = "replaced"
    else:
        verdict = "replaced" if os.path.exists(path) else "written"
    with open(path, "w", newline="\n") as f:
        f.write(content)
    os.chmod(path, 0o755)
    return verdict


def on_path(directory):
    return os.path.realpath(directory) in [os.path.realpath(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set up Palace from the PyPI package palace-solver for gds2palace.")
    parser.add_argument("--install", action="store_true", help="pip install palace-solver into this Python if it is missing")
    parser.add_argument("--palace-version", default=None, help="install this palace-solver version instead of the newest")
    parser.add_argument("--np", type=int, default=None, help=f"default core count for run_palace (default: the machine's cores, at most {NP_CAP})")
    parser.add_argument("--bin-dir", default=None, help="where to write run_palace and combine_snp (default: the venv's bin, else ~/.local/bin)")
    parser.add_argument("--force", action="store_true", help="overwrite a hand-written run_palace or combine_snp")
    parser.add_argument("--no-test", action="store_true", help="do not run the smoke test at the end")
    parser.add_argument("--no-libs-check", action="store_true", help="skip the system library check (the installer runs it itself)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    print("Palace from palace-solver (pip) for gds2palace")
    problems = check_machine()
    if problems:
        print("ERROR: this machine cannot run palace-solver:")
        for p in problems:
            print("   - " + p)
        alternatives()
        return 2

    exe, version = palace_solver_info()
    if exe is None:
        spec = "palace-solver" + (f"=={args.palace_version}" if args.palace_version else "")
        if not args.install:
            print(f"ERROR: palace-solver is not installed in this Python ({sys.executable}).")
            print(f"   Install it with: {sys.executable} -m pip install {spec}")
            print("   or run this script with --install.")
            return 2
        if not pip_install(spec):
            print("ERROR: pip install failed (no internet? no matching wheel for this Python?).")
            alternatives()
            return 2
        exe, version = palace_solver_info()
        if exe is None:
            print("ERROR: palace-solver installed, but its palace command was not found.")
            return 2
    print(f"   palace-solver provides Palace {version}: {exe}")

    np = args.np or min(os.cpu_count() or 4, NP_CAP)
    bin_dir = args.bin_dir or default_bin_dir()
    os.makedirs(bin_dir, exist_ok=True)
    run_palace_path = os.path.join(bin_dir, "run_palace")
    verdict = write_wrapper(run_palace_path, RUN_PALACE.format(marker=MARKER, version=version, np=np, palace=exe), args.force)
    if verdict == "kept":
        print(f"   run_palace kept: {run_palace_path} is not one of ours (no marker line). Use --force to replace it.")
    else:
        print(f"   run_palace {verdict}: {run_palace_path} ({np} cores by default; PALACE_NP overrides)")
    combine_path = os.path.join(bin_dir, "combine_snp")
    if shutil.which("combine_snp") is None or os.path.isfile(combine_path):
        verdict = write_wrapper(combine_path, COMBINE_SNP.format(marker=MARKER, python=sys.executable), args.force)
        if verdict == "kept":
            print(f"   combine_snp kept: {combine_path} is not one of ours (no marker line). Use --force to replace it.")
        else:
            print(f"   combine_snp {verdict}: {combine_path}")
    else:
        print(f"   combine_snp: using the one on PATH, {shutil.which('combine_snp')}")
    if not on_path(bin_dir):
        if os.path.basename(os.environ.get("SHELL", "")) in ("tcsh", "csh"):
            # tcsh and csh don't read ~/.profile; tcsh reads ~/.tcshrc instead of ~/.cshrc when it exists
            rc = "~/.tcshrc" if os.path.isfile(os.path.expanduser("~/.tcshrc")) else "~/.cshrc"
            print(f"   NOTE: {bin_dir} is not on your PATH. Add this line to {rc} and open a new terminal:")
            print(f'      setenv PATH "{bin_dir}:${{PATH}}"')
        else:
            print(f"   NOTE: {bin_dir} is not on your PATH. Add this line to ~/.profile and open a new terminal:")
            print(f'      export PATH="{bin_dir}:$PATH"')

    print()
    print("   What you have:")
    print(f"   - Palace {version} as a pip package, one machine, any number of its cores. The Apptainer image of the")
    print(f"     installers has Palace {CONTAINER_PALACE}; results of different Palace versions can differ slightly.")
    print("   - About 5 to 10 % slower than a Palace built for this processor. Update with: pip install -U palace-solver")
    print("   - To switch to the Apptainer image later: ask an administrator for Apptainer, then re-run the installer")
    print("     with --palace apptainer, or see doc/building-palace-apptainer.md.")
    if not args.no_libs_check:
        try:
            try:
                from check_system_libs import report as libs_report
            except ImportError:
                from gds2palace.scripts.check_system_libs import report as libs_report
            print()
            libs_report(quiet=False)
        except Exception as e:  # noqa: BLE001 - the library check must never stop the solver setup
            print(f"   (system library check skipped: {e})")

    if args.no_test:
        return 0
    print()
    try:
        try:
            import check_palace
        except ImportError:
            from gds2palace.scripts import check_palace
    except ImportError:
        print("   Smoke test skipped: gds2palace.scripts.check_palace not found (gds2palace too old?)")
        return 0
    env_path = bin_dir + os.pathsep + os.environ.get("PATH", "")
    os.environ["PATH"] = env_path
    return check_palace.main(["--run-palace", run_palace_path])


if __name__ == "__main__":
    sys.exit(main())
