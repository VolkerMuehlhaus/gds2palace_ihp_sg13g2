# Installing on Linux

← back to [scripts overview](../README.md)

One script, `install_gds2palace.sh`, sets up the complete EM simulation flow on this machine: gds2palace, its user interface setupEM, and the AWS Palace solver. You need only this one file, no copy of the repository, and you don't need sudo.

Afterwards you can:

- open **setupEM** from any terminal, set up a model from your GDSII layout and stackup, and simulate it with **Start Simulation**: Palace runs on this machine, with all its cores
- get the results as Touchstone files (`.sNp`) and view them in setupEM, as S-parameters and fields
- write model scripts in Python instead, with gds2palace, and run them the same way

Not included: Elmer FEM, for thermal models (see the [user's guide](../../doc/userguide_md_format/gds2palace_workflow_userguide.md)), KLayout and ParaView.

## Quick start

**1. Download the script and run it**, in a terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh
bash install_gds2palace.sh
```

Without curl, download it with `wget` and the same URL.

**2. Answer the questions.** Enter accepts the default shown in brackets: the Python venv in `~/venv/palace`, and Palace installed now. If you have sudo, the script asks for your password when it needs to install system packages.

**3. Read the end of the output.** The script ends with `Setup complete` and a list of what it installed. If something is missing that only an administrator can install, it says so and prints the command to give them.

**4. Open a new terminal**, then:

```bash
setupEM                                       # start the user interface
python -m gds2palace.scripts.check_palace     # check that the Palace solver works
```

`check_palace` ends with `Palace <version> is ready`, or names what failed.

To keep working in the terminal where you ran the script instead, activate the venv there. The command depends on your shell (`echo $SHELL` tells): many RHEL servers use tcsh or csh instead of Ubuntu's bash.

```bash
source ~/venv/palace/bin/activate         # bash, zsh (Ubuntu, Debian, most desktops)
source ~/venv/palace/bin/activate.csh     # tcsh, csh (common on RHEL servers)
```

You can run the script again at any time, for example after an administrator installed something, or to update. It keeps what is already installed. Any option skips the questions:

```bash
bash install_gds2palace.sh --help     # list all options
bash install_gds2palace.sh --yes      # no questions, all defaults
```

## With or without sudo

The script installs gds2palace and setupEM the same way in both cases, into a Python venv from PyPI. It differs in how it installs Palace:

| | With sudo | Without sudo |
|---|---|---|
| Palace comes as | an [Apptainer](https://apptainer.org/) container image | the pip package [palace-solver](https://github.com/benvial/palace-solver), inside the venv |
| Download | about 310 MB | about 100 MB |
| Palace version | 0.20.0 | 0.20.0 at the time of writing; the package is updated separately from the container |
| Speed | built for current x86 processors | about 5 to 10 % slower |
| Needs | Apptainer, which the script installs with sudo (apt-based systems) | glibc 2.28 or newer and the system library `libatomic.so.1` (Debian and Ubuntu always have it; on RHEL 8 or 9 an administrator installs it with `sudo dnf install libatomic`) |
| Runs on | one machine, with any number of its cores | the same |

The script chooses by itself: it uses the container when it has sudo and Apptainer can be installed, and the pip package when there is no sudo, when Apptainer can't be installed, or when you decline it. It says which one it chose and why. To choose yourself:

```bash
bash install_gds2palace.sh --palace apptainer   # Palace as the container (needs sudo or Apptainer)
bash install_gds2palace.sh --palace pip         # Palace as the pip package, also when you have sudo
```

The container image is built and published by this repository's maintainer (`oras://ghcr.io/volkermuehlhaus/palace_0200`); it is not an official AWS Palace release. To build one yourself, see [`doc/building-palace-apptainer.md`](../../doc/building-palace-apptainer.md). The pip package is a third-party package: Palace with all its libraries and its own MPI.

## Where things are

With the default venv `~/venv/palace`:

| What | Where |
|---|---|
| setupEM, gds2palace and their Python packages | `~/venv/palace` |
| `run_palace` (what models call to start Palace) and `combine_snp` (results to Touchstone) | `~/venv/palace/bin/`, short text files that show which Palace they start and with how many cores |
| The line that puts `~/venv/palace/bin` on your `PATH` | `~/.profile`, and `~/.tcshrc` or `~/.cshrc` when your login shell is tcsh or csh |
| Palace, with sudo (container) | `~/palace_0200.sif`, one file (the name follows `--palace-version`) |
| Palace, without sudo (pip package): the command `palace` | `~/venv/palace/bin/palace` |
| ... the Palace program and its own MPI | `~/venv/palace/lib/python3.*/site-packages/palace_solver/bin/` (`palace-real`, `mpiexec`) |
| ... its libraries | `~/venv/palace/lib/python3.*/site-packages/palace_solver.libs/` (about 300 MB) |
| uv and its Python 3.12, only if the script installed them (no sudo and no usable system Python) | `~/.local/bin/uv`, `~/.local/bin/uvx`, `~/.local/share/uv/` |
| Template for running Palace on another machine | `~/venv/palace/bin/run_palace_remote.template`: edit USERNAME/SERVER/TARGETDIR and rename it to `run_palace` |
| KLayout integration script (with `bash install_gds2palace.sh --with-klayout`) | `~/scripts/klayout_setupEM.py` |

## Updating

Run the script again. It updates setupEM, gds2palace when the new setupEM needs a newer one, and, without sudo, the pip package palace-solver. A container image of the same Palace version that is already there is kept. When the script brings a newer Palace version, `run_palace` uses the new image, and the script names the older images that are still in your home folder, so that you can delete them. To get the newest gds2palace in any case:

```bash
pip install -U gds2palace                             # in the venv
```

## Uninstalling

**Only the pip-installed Palace**, keeping gds2palace and setupEM:

```bash
pip uninstall palace-solver          # in the venv: removes palace and its libraries
rm ~/venv/palace/bin/run_palace      # it would start a Palace that is no longer there
```

**Everything the script installed:**

1. Delete the venv: `rm -rf ~/venv/palace`. This also removes a pip-installed Palace, `run_palace` and `combine_snp`.
2. Delete the container image, if there is one: `rm ~/palace_0200.sif`.
3. Remove the line with `venv/palace/bin` from `~/.profile`, and from `~/.tcshrc` or `~/.cshrc` if it is there.
4. If the script installed uv and you don't use it otherwise: `rm ~/.local/bin/uv ~/.local/bin/uvx` and `rm -rf ~/.local/share/uv`.

Apptainer and other system packages installed with sudo stay; remove them with your package manager if you want.

## FAQ

**I have no sudo. What works?**

Everything that runs in your home folder: gds2palace, setupEM and Palace as the pip package. What the script can't do without sudo, it replaces or reports:

| Missing | Without sudo |
|---|---|
| `python3`, `python3-venv`, or Python older than 3.10 | uv, installed into `~/.local/bin`, provides Python 3.12 for the venv (needs `curl` or `wget` for the download) |
| `curl` | `wget` is used; without both, the optional helper downloads are skipped |
| Apptainer | Palace is installed as the pip package palace-solver |
| X11/OpenGL libraries for the mesher (gmsh needs libGLU, libX11, libXrender and about seven more, even without a window) | gds2palace can't create models here until an administrator installs them; the script prints the install command. Meanwhile, create the models on your laptop and run Palace here |
| Qt/XCB libraries for the setupEM window | the window can't start here; the script prints the install command for the administrator. Palace and model scripts work anyway, and setupEM can run on your laptop and send the runs here with `run_palace_remote` |

`python -m gds2palace.scripts.check_system_libs` lists missing libraries at any time.

**"version `GLIBCXX_3.4.26' not found" on RHEL 8, Rocky 8 or AlmaLinux 8**

gmsh 5 needs a newer Linux. The script installs gmsh 4 there. If you installed before this was added, or without the script: `python -m pip install "gmsh<5"` in the venv.

**Activating the venv says `Bad : modifier in $` or `Badly placed ()'s`.**

Your shell is tcsh or csh (common on RHEL servers; `echo $SHELL` tells). Use `source ~/venv/palace/bin/activate.csh` instead of `activate`. You don't need to activate the venv in a new terminal anyway: the script puts it on your `PATH` in `~/.tcshrc` or `~/.cshrc`. If you installed before this was added, add the line yourself: `setenv PATH "$HOME/venv/palace/bin:${PATH}"`.

**Which Palace version do I have, and how many cores does it use?**

`check_palace` prints the version, and so do `pip show palace-solver` (pip package) and the name of the `.sif` file (container).

`run_palace` uses the number of cores of the machine (at least 4), set when the script wrote it. The environment variable `PALACE_NP` overrides it, and under Slurm it takes the cores of the job. How to set `PALACE_NP` depends on your shell:

| | bash, zsh | tcsh, csh |
|---|---|---|
| One run | `PALACE_NP=8 ./run_sim` | `env PALACE_NP=8 ./run_sim` (works in any shell) |
| This terminal | `export PALACE_NP=8` | `setenv PALACE_NP 8` |
| Always | the `export` line in `~/.profile` | the `setenv` line in `~/.tcshrc` or `~/.cshrc` |

The default is the number of real cores. With more processes than real cores, Palace from the container stops with "not enough slots available": hyper-threading doesn't count.

To change the default itself: `bash install_gds2palace.sh --np 8`. A container `run_palace` written before December 2026 ignores `PALACE_NP`: run the script again once to get a new one.

**Can I switch from the pip package to the container later, or back?**

Yes. Once an administrator has installed Apptainer, run the script again; it pulls the image and writes a new `run_palace`. Then remove the pip package:

```bash
bash install_gds2palace.sh --palace apptainer
pip uninstall palace-solver
```

The other way: `bash install_gds2palace.sh --palace pip`, then delete the image `~/palace_0200.sif` if you don't need it.
