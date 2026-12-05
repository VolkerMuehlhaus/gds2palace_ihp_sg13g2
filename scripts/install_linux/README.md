# Installing on Linux

← back to [scripts overview](../README.md)

## What to do

You need only the one file `install_gds2palace.sh`, no copy of this repository.

**1. Download the script and run it**, in a terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh
bash install_gds2palace.sh
```

Without curl, download it with `wget` and the same URL.

**2. Answer the questions.** Enter accepts the default shown in brackets: the Python venv in `~/venv/palace` and the Palace solver installed now. If you have sudo, the script asks for your password to install missing system packages and Apptainer. If you don't, it installs Palace as a pip package instead (see [AWS Palace solver](#aws-palace-solver) below).

**3. Read the end of the output.** The script ends with `Setup complete` and a list of what it installed. If something is missing that only an administrator can install, it says so and prints the command to give them.

**4. Open a new terminal**, then:

```bash
setupEM                                       # start the user interface
python -m gds2palace.scripts.check_palace     # check that the Palace solver works
```

`check_palace` ends with `Palace <version> is ready`, or names what failed.

To use the venv in the terminal where you ran the installer, without opening a new one, activate it: `source ~/venv/palace/bin/activate`, or `source ~/venv/palace/bin/activate.csh` if your shell is tcsh or csh (common on RHEL servers; `echo $SHELL` tells).

You can run the script again at any time, for example after an administrator installed something or to update. It keeps what is already installed.

`bash install_gds2palace.sh --help` lists the options. Any option skips the questions; `--yes` accepts all defaults without asking.

## What the script installs

- A Python venv (default `~/venv/palace`) with setupEM, gds2palace, gds_prepare_for_EM and scikit-rf, all from PyPI. Without `python3-venv`, or with a system Python older than 3.10, and without sudo, it installs [uv](https://docs.astral.sh/uv/) into `~/.local/bin` and makes the venv with uv's own Python 3.12.
- That venv's `bin/` on your `PATH` via `~/.profile`, and via `~/.tcshrc` or `~/.cshrc` when your login shell is tcsh or csh, so `setupEM`, `run_palace` and `combine_snp` work in any new terminal without activating the venv.
- The `run_palace` and `combine_snp` scripts, which start Palace and convert its results to Touchstone files.
- The AWS Palace solver: as a prebuilt Apptainer container, or as the pip package palace-solver, see below.
- A check of the system libraries that the mesher (gmsh) and the setupEM window need. If some are missing, it prints the package names for the administrator (`python -m gds2palace.scripts.check_system_libs` does the same later).
- With `--with-klayout`, the KLayout integration script (not KLayout itself).

## Requirements

Nothing has to be installed first. With **working `sudo` access** on an apt-based system, the script installs what is missing with `apt-get`: `curl`, `python3-venv`, the Qt/XCB runtime libraries, and [Apptainer](https://apptainer.org/).

Without `sudo`, the script takes another route for each of these:

| Missing | Without sudo |
|---|---|
| `python3`, `python3-venv`, or Python older than 3.10 | uv, installed into `~/.local/bin`, provides Python 3.12 for the venv (needs `curl` or `wget` for the download) |
| `curl` | `wget` is used; without both, the optional helper downloads are skipped |
| Apptainer | Palace is installed as the pip package palace-solver, see below |
| X11/OpenGL libraries for the mesher (gmsh needs libGLU, libX11, libXrender and about seven more even without a window) | gds2palace cannot generate models here until an administrator installs them; the script prints the install command. Generate the models on your laptop and run Palace here meanwhile |
| Qt/XCB libraries for the setupEM window | the window cannot start here; the script prints the install command for the administrator. The solver and the headless workflow work anyway, and setupEM can run on your laptop with `run_palace_remote` |

## AWS Palace solver

**Default: the Apptainer container.** The script installs [Apptainer](https://apptainer.org/) via the Apptainer PPA (`sudo add-apt-repository ppa:apptainer/ppa`, on apt-based distros), then runs `apptainer pull` on a **prebuilt container image published by this repo's maintainer** at `oras://ghcr.io/volkermuehlhaus/palace_0200:latest` (Palace 0.20.0; `--palace-version 0181` pulls the previous image, Palace 0.18.1). The image is saved to `~/palace_0200.sif` (exact name depends on Palace version) and reused on every re-run. It is not an official AWS Palace release artifact, since Palace's own CI doesn't publish a pullable image. To build an image yourself, see [`doc/building-palace-apptainer.md`](../../doc/building-palace-apptainer.md).

**Fallback: the pip package.** When there is no sudo, when Apptainer cannot be installed, or when you decline its installation, the script says why and installs Palace as the PyPI package [palace-solver](https://github.com/benvial/palace-solver) instead (a third-party package: Palace with all its libraries and its own MPI, about 100 MB). It then runs `python -m gds2palace.scripts.install_palace`, which checks the machine (glibc 2.28 or newer, the system library `libatomic`), writes `run_palace`, and runs the smoke test `check_palace` (see [`../README.md`](../README.md)). The installation ends with `Palace <version> is ready` or names what is missing.

What you get with the pip package, and its limits:

- Palace as a pip package runs on one machine, with any number of its cores. The container has the same limit in practice.
- Its Palace version may differ from the container's (0.19.0 against 0.20.0 at the time of writing), so results can differ slightly from a colleague's; the smoke test reports such a difference as a version effect.
- About 5 to 10 % slower than a Palace built for the processor.
- It needs the system library `libatomic.so.1`. Debian and Ubuntu always have it. On RHEL 8 or 9 an administrator installs it with `sudo dnf install libatomic`.
- To switch to the container later: ask an administrator for Apptainer, then re-run the script with `--palace apptainer`.

`--palace pip` chooses the pip package on purpose, `--palace apptainer` (the default) the container.

## After the installation

- The setupEM window includes a simple 3D viewer for field results. For a full-featured one, install [ParaView](https://www.paraview.org/).
- To run the simulations on another Linux machine instead of this one, the script also saved `run_palace_remote.template` in the venv's `bin/`: edit USERNAME/SERVER/TARGETDIR in it and rename it to `run_palace`.
