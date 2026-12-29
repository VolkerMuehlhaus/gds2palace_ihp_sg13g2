This directory contains installation scripts for installation on Linux and for a mixed installation with Windows + WSL (Windows Subsystem for Linux). It also contains some utility scripts that are required for a purely manual installation.

## Installing

- **[install_linux/](install_linux/README.md)** - one-shot installer for native Linux (or WSL2 used as a full Linux environment): one venv, one machine, Palace runs natively there too.
- **[install_windows/](install_windows/README.md)** - one-shot installer for Windows: setupEM/gds2palace run natively on Windows, AWS Palace itself runs inside WSL (Windows Subsystem for Linux).

Both installers are single downloadable files with **no repo checkout required** - see each subfolder's README for exactly what to download and run. Both pull `setupEM`/`gds2palace` from PyPI, so you always get those from the public package index, not from any local checkout.

___

## Utility scripts in this directory (already included by installer)

**combine_extend_snp.py** is a script to search for Palace S-parameter result files (port-S.csv) and Elmer results (scalar_results) and convert them to the standard Touchstone SnP file format. The script will start searching at the current directory, or at a folder given as its argument (`combine_extend_snp.py [folder]`, also `--help` and `--version`), and search through all directory levels below. If S-parameters include low frequency data, it will also run DC data extrapolation to provide a 0 Hz result, and save that into another file with suffix "_dc.snp"
If port geometry information is available, as created by the latest version of gds2palace, an additional file with de-embedded results is created (suffix "_deembedded"). Ports at a port wall (a box side set to 'PORTWALL') are removed by calibration, from the two standards per port wall that gds2palace writes and run_sim solves first; the other ports get an estimated port inductance, calculated from the port's size. Tube ports stay as they are: they stand for a conductor. The first lines of the file say which method was used at each port, and with port walls, a file "_deembedding.json" next to it lists the details. The standards' own results are not converted.

**combine_snp** is the shell script to run the combine_extend_snp.py Python script, if a Python venv named "palace" exists with gds2palace and scikit-rf installed (the Linux installer's venv has both). Please modify this as required for your environment.

Since gds2palace 0.10.0, every model's `_data` folder carries its own copy of `combine_extend_snp.py`, written by the gds2palace that built the model, and `combine_snp` runs that copy when it is there. Older models use the one of the gds2palace installed in the venv (`python -m gds2palace.scripts.combine_extend_snp`), so that one is updated with gds2palace; before December 2026, `combine_snp` used a copy in `~/scripts` instead. So the result conversion and port de-embedding always match the model, whatever is installed on the Linux side; only the wrapper itself must be current, and `run_sim` prints a warning when the wrapper would still run `~/scripts/combine_extend_snp.py`. Under WSL, the `combine_snp` of `install_palace_wsl.sh` keeps a downloaded copy for older models, because its small helper venv has no gds2palace. The script prints its version and path as its first line.

**run_palace** is the script that was used during development to run Palace from an apptainer (container) file ~/palace.sif, using 8 core parallel simulation. Please modify this as required for your environment.  

If you prefer to install and run Palace in a different way, no problem! The gds2palace workflow creates the input files for Palace, and it is entirely your choice how you run the simulator with these model files, local or on a sophisticated HPC cluster.

---

**run_palace_remote** is a script to run Palace model on a remote machine. This can be used instead of the "normal" run_sim that starts Palace locally. Just **rename the script to run_palace**, to replace the local simulation script. 

To connect the simulation server, the script must be configured once:

- Configure USERNAME, SERVER and TARGETDIR for your actual remote system
- Commands scp and ssh must be configured for passwordless authentication. This stores encryption keys on your system, see https://www.redhat.com/en/blog/passwordless-ssh

Similar to run_palace, this script takes one parameter: the Palace config file *config.json* 
Given the config.json model file, that entire directory (including mesh) is copied to the remote machine, simulated there by running the server's run_sim, and results are copied back when simulation is finished.

This script was successfully used to send simulation from setupEM + gds2palace on MacOS to an Ubuntu simulation server running Ubuntu 24.02.  On the remote system, script run_sim (no parameters) is executed to start Palace for model config.json in the current directory 


## Check the Palace installation

**check_palace.py** tests the Palace installation that gds2palace models use. It solves a small thru line that ships with the package (a 0.16 MB mesh, two frequencies) through `run_palace` and `combine_snp`, the same chain as a real model, and checks:

- the S-parameters against stored values from Palace 0.20.0; with another Palace version, a difference is reported as a version effect, not a failure;
- the physics of the line (S21 near 0 dB, S11 well below -30 dB) and the Touchstone conversion;
- 1 against 2 MPI ranks, if `run_palace` takes the number of ranks from `PALACE_NP` (a wrapper with a fixed `-np` skips this comparison and says so).

It prints the differences and the run times, and ends with `Palace <version> is ready` or names what failed. Run it before the first model on a new machine, and when a model fails: if the check passes, Palace works and the problem is in the model. It needs `run_palace` on PATH and scikit-rf. With the pip package (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.check_palace
```

Run it on the machine where `run_palace` is. The run takes seconds on a workstation and may take a minute or more on a laptop or in WSL. `--help` lists the options, e.g. `--run-palace` for another wrapper, `--testdata` for the folder of the test model when gds2palace is not installed there, and `--keep` to keep the run folder.

## Check the Elmer installation

**check_elmer.py** tests the Elmer FEM installation that gds2palace models use, with two small models that ship with the package. It finds ElmerGrid and ElmerSolver as gds2palace does (in `ELMER_HOME/bin`, else on PATH), converts each mesh with ElmerGrid and solves with ElmerSolver, the same chain as a real model, and checks:

- a thermal model (10 mW in a short TopMetal2 line, the chip backside at 300 K): the heat that leaves through the backside equals the input power, and the peak temperature matches the stored value;
- an EM model (the thru line of the Palace check): the S-parameters against stored values from Elmer 26.2, the physics of the line and the Touchstone conversion. gds2palace's Elmer EM recipes use the direct solver MUMPS; with an Elmer build without MUMPS this part fails, and the check says so;
- the EM model on 2 MPI processes against 1, when the MPI launcher that `run_elmer` uses is found (`mpiexec` on Windows, `mpirun` on Linux).

With another Elmer version, a difference from the stored values is reported as a version effect, not a failure. It prints the differences and the run times and ends with `Elmer <version> is ready for thermal and EM models`, or names what failed. Elmer runs natively on Windows and Linux, so run it where you run Elmer. It needs only the Python standard library (scikit-rf for the Touchstone step). With the pip package (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.check_elmer
```

`--thermal-only` skips the EM model, `--np 1` the MPI run; `--help` lists the other options.

## Show simulation log / report

**palace_summary.py** prints a human-readable summary of AWS Palace solver results for a completed or in-progress run. 

-  degrees of freedom
- mesh size
- simulation time
- peak RAM
- GMRES iterations per linear solve, on average
- adaptive-mesh-refinement error indicators 

gds2palace models usually need 10 to 40 GMRES iterations per solve. Above 100, palace_summary.py prints a warning: the preconditioner works poorly for that model, which costs run time, and solves that reach `settings['solver_maxits']` stop without convergence (`did NOT converge` in the Palace log). For a run without `ComplexCoarseSolve` (models from before gds2palace 0.8.0, or `settings['complex_coarse_solve'] = False`), the warning suggests turning it on, which is the usual remedy.

Run `palace_summary.py` with no arguments from inside the `<model>_data` directory that contains `config.json`, or pass a path as an argument. That path is searched recursively for every `<model>_data` directory (identified by containing a `config.json`).  

The model base name for each run is auto-derived from its directory name, or you can override by `--model-basename`. 

With `--plot`, it also saves a convergence chart (max delta-S vs. AMR iteration) as `convergence.png` in the directory of each run that used adaptive mesh refinement; this needs matplotlib.

palace_summary.py exits with a nonzero status if any run has no results yet, so it can be chained after `run_palace` in a script to detect whether simulation(s) actually finished.

## combine_extend_snp.py and palace_summary.py with the pip package

From gds2palace 0.9.2 on, `pip install gds2palace` also installs these two scripts, so a computer without a copy of this repository has them too, e.g. to convert or check results copied back from a Linux machine. They need scikit-rf, which gds2palace itself does not install: `pip install scikit-rf`.

```
python -m gds2palace.scripts.palace_summary [path]
python -m gds2palace.scripts.combine_extend_snp
```

As above, `combine_extend_snp` searches the current directory and its subdirectories for results. In Python, `utilities.get_scripts_dir()` returns the folder with both files.

## Elmer thermal results

**thermal_summary.py** prints the results of Elmer thermal models: minimum and maximum temperature, input power, and the heat flow through each constant-temperature boundary with its share of the input power (models from gds2palace 0.13.0 and newer). Give it a `<model>_data` directory, or a folder that it searches for Elmer thermal models; without an argument, it searches the current directory. It needs only the Python standard library, and exits with a nonzero status if a model has no results yet. With the pip package (gds2palace 0.13.0 and newer):

```
python -m gds2palace.scripts.thermal_summary [path]
```

## Other Utilities

**build_pypi_readme.py** regenerates `README_pypi.md`, the text of the PyPI page, at the repo root: the introduction of `README.md` and the latest entries of `doc/CHANGES.md`. Relative links and images become absolute GitHub URLs, because PyPI can't show them otherwise; it warns about a link to a file that does not exist. Run this before `python -m build`, from the repo root: `python scripts/build_pypi_readme.py`
