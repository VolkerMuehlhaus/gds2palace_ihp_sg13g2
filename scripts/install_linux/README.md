# Installing on Linux

← back to [scripts overview](../README.md)

## Do I need to clone/download this whole repository to install?

No. **install_gds2palace.sh** is fully self-contained and designed to be downloaded on its own, with **no repo checkout required**. It fetches everything else it needs: Python packages from PyPI and helper scripts from this repo's raw GitHub URLs. Simply download that one file and run it. It never needs any other file from this repo to be present locally.

The installation script pulls `setupEM`/`gds2palace` from PyPI, so you always get those from the public package index, not from any local checkout.

## Installing

**install_gds2palace.sh** is the Linux installer. It installs the gds2palace workflow and the Palace solver, with sudo where it has it and without sudo otherwise.

- For the Python part of the workflow, it creates a Python venv (default `~/venv/palace`) and installs setupEM with gds2palace, gds_prepare_for_EM, and scikit-rf. Without `python3-venv`, or with a system Python older than 3.10, and without sudo, it installs [uv](https://docs.astral.sh/uv/) into `~/.local/bin` and makes the venv with uv's own Python 3.12.
- It adds that venv's `bin/` to `PATH` via `~/.profile`, so `setupEM`, `run_palace` and `combine_snp` are all typeable directly in any new terminal afterward.
- It generates `run_palace`/`combine_snp` scripts to start Palace and postprocess results.
- It installs AWS Palace itself, see below: as a prebuilt Apptainer container, or as the pip package palace-solver.
- It checks the system libraries that the mesher (gmsh) and the setupEM window need and, if some are missing, prints the package names for the administrator (`python -m gds2palace.scripts.check_system_libs` does the same later).

If you run `install_gds2palace.sh` with no options, you will be guided through the installation options, asking for target directories etc. You can stop at any time and re-run again later, existing parts of the installation will be maintained.

You can also run `install_gds2palace.sh --help` for all command line options, if you prefer this.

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

## Left for you, to have a fully working setup

When the installation script is finished, these are the remaining steps:

- Open a **new** terminal (or `source ~/.profile`) after the script finishes, so the updated PATH takes effect.
- The setupEM GUI includes a simple 3D results viewer to visualize fields. You could install the optional [ParaView](https://www.paraview.org/) tool for a full-featured 3D results viewer.
- The installation script only installs the klayout *integration script*, not the KLayout tool itself.
- Check the Palace installation at any time with `python -m gds2palace.scripts.check_palace`.
