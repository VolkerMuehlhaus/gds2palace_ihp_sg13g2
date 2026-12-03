This directory contains installation scripts for installation on Linux and for a mixed installation with Windows + WSL (Windows Subsystem for Linux). It also contains some utility scripts that are required for a purely manual installation.

## Installing

- **[install_linux/](install_linux/README.md)** - one-shot installer for native Linux (or WSL2 used as a full Linux environment): one venv, one machine, Palace runs natively there too.
- **[install_windows/](install_windows/README.md)** - one-shot installer for Windows: setupEM/gds2palace run natively on Windows, AWS Palace itself runs inside WSL (Windows Subsystem for Linux).

Both installers are single downloadable files with **no repo checkout required** - see each subfolder's README for exactly what to download and run. Both pull `setupEM`/`gds2palace` from PyPI, so you always get those from the public package index, not from any local checkout.

___

## Utility scripts in this directory (already included by installer)

**combine_extend_snp.py** is a script to search for Palace S-parameter result files (port-S.csv) and Elmer results (scalar_results) and convert them to the standard Touchstone SnP file format. The script will start searching at the current directory, or at a folder given as its argument (`combine_extend_snp.py [folder]`, also `--help` and `--version`), and search through all directory levels below. If S-parameters include low frequency data, it will also run DC data extrapolation to provide a 0 Hz result, and save that into another file with suffix "_dc.snp"
If port geometry information is available, as created by the latest version of gds2palace, an additional file with de-embedded results is created (suffix "_deembedded"). Ports at a port wall (a box side set to 'PORTWALL') are removed by calibration, from the two standards per port wall that gds2palace writes and run_sim solves first; the other ports get an estimated port inductance, calculated from the port's size. Tube ports stay as they are: they stand for a conductor. The first lines of the file say which method was used at each port, and a file "_deembedding.json" next to it lists the details. The standards' own results are not converted.

**combine_snp** is the shell script to run the combine_extend_snp.py Python script, if a Python venv named "palace" exists will all the Python libraries required for the gds2palace workflow, including scikit-rf. Please modify this as required for your environment.

Since gds2palace 0.10.0, every model's `_data` folder carries its own copy of `combine_extend_snp.py`, written by the gds2palace that built the model, and `combine_snp` runs that copy when it is there (older models: the copy in `~/scripts`). So the result conversion and port de-embedding always match the model, whatever is installed on the Linux side; only the wrapper itself must be current, and `run_sim` prints a warning when the wrapper would still run `~/scripts/combine_extend_snp.py`. The script prints its version and path as its first line.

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


---

**run_palace_shared** is run_palace for a Linux simulation server that several users share. Every run waits for a free slot, so that at most a set number of Palace runs (with a set number of MPI processes each) run at the same time, whoever starts them: setupEM, gds2palace_mcp, or run_palace in a terminal. A run that waits writes `[run_palace] waiting for a free Palace slot` to its log, with the users who run Palace at that moment; when it starts, `[run_palace] got Palace slot`. Each run runs as the user who started it.

The slots are `flock` locks. A slot is free again when its run ends, also when the run crashes or is killed; if only run_palace is killed, the slot stays taken until the Palace processes have ended too. Waiting runs take free slots one after the other, roughly in the order they arrived.

The administrator sets it up once (details in the head of the script):

- Set `SLOTS`, `NP` and `PALACE_SIF` in the script. `SLOTS` x `NP` should not be more than the physical cores, e.g. 16 cores: one slot with 16 processes, or two slots with 8.
- Install it as `/usr/local/bin/run_palace`, and create the lock files in `/var/lib/palace-queue` (`queue.lock` and one `slotN.lock` per slot, readable by all users).
- Users must not have their own run_palace earlier on their PATH: the installers write one to `~/venv/palace/bin`. Delete it there.

For gds2palace_mcp, such a simulation server is an ssh target with `shared = true`: the MCP server then checks that the simulation server's run_palace is this script, and reports runs as queued while they wait.


## Show simulation log / report

**palace_summary.py** prints a human-readable summary of AWS Palace solver results for a completed or in-progress run. 

-  degrees of freedom
- mesh size
- simulation time
- peak RAM
- adaptive-mesh-refinement error indicators 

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

**build_pypi_readme.py** regenerates `README_pypi.md` at the repo root from `README.md`, rewriting relative `./doc/...` links to absolute GitHub URLs so images render on the PyPI package page. Run this before `python -m build`, from the repo root: `python scripts/build_pypi_readme.py`
