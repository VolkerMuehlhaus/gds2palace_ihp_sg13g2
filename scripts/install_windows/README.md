# Installing on Windows + WSL

← back to [scripts overview](../README.md)

## What to do

You need only the one file `install_gds2palace.bat`, no copy of this repository.

**1. Install Python** (3.9 or newer) from [python.org](https://www.python.org/downloads/windows/), if you don't have it. Tick "Add python.exe to PATH" in its installer.

**2. Install WSL with Ubuntu**, if you don't have it: Palace runs there. Open PowerShell as administrator, run `wsl --install`, restart the computer, then open the "Ubuntu" app once from the Start menu and choose a Linux user name and password. You can also skip this step: the installer then sets up the Windows part, tells you what is missing, and you run it again later.

**3. Download the installer and run it** in a Command Prompt (cmd), not by double-click: the window of a double-clicked script closes at the end, before you can read it.

```bat
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_windows/install_gds2palace.bat
install_gds2palace.bat
```

**4. Answer the questions.** Enter accepts the default shown in brackets: the Python venv in `%USERPROFILE%\venv\palace`, the launcher commands in `%USERPROFILE%\scripts`, and Palace installed in WSL now. For the WSL part, it may ask for your Linux password (sudo) to install Apptainer and missing packages there.

**5. Read the end of the output.** The script ends with a summary of what it installed. If WSL or a Linux distribution is missing, it says what to do; do it and run the script again.

**6. Open a new Command Prompt**, so that the new `PATH` takes effect, and start setupEM:

```bat
setupEM
```

In setupEM, **Simulator > Check Solver Installation** checks that Palace works in WSL.

You can run the installer again at any time, for example after installing WSL or to update. It keeps what is already installed. `install_gds2palace.bat --help` lists the options; any option skips the questions.

## What the script installs

**install_gds2palace.bat** is a one-shot installer for Windows - a thin `.bat` stub that just checks for Python and then runs **install_gds2palace.py**, where all the actual logic lives.  

The installation script installs setupEM and gds2palace **natively on Windows** in a Python venv, default `%USERPROFILE%\venv\palace`, so gds2palace and its graphical user interface setupEM run on Windows.

For the **Palace solver**, we need the Windows Subsystem for Linux (WSL), because Palace itself is not available on Windows. The installation script will handle this, install Palace to an existing WSL and configure the setupEM GUI to send simulation jobs to the solver that runs inside WSL.

If WSL or a Linux distro isn't installed yet, the installer prints exactly what to run and stops, rather than assuming WSL is already there. Once WSL is ready, it automatically runs **install_palace_wsl.sh** inside it to install Palace (prebuilt Apptainer container) plus the `run_palace`/`combine_snp` helper scripts, matching what setupEM's Windows->WSL hand-off expects to find on the WSL login shell's PATH

Run `install_gds2palace.bat --help` for all options, or run it with no options at all for an interactive wizard (asks for venv/scripts locations, KLayout integration, and whether to set up Palace now, defaults shown in brackets - any option at all skips the wizard). Safe to re-run.

The installer also generates a set of launcher `.bat` files (default `%USERPROFILE%\scripts`, added to your permanent user `PATH`) so none of these need the venv activated first or a full path typed out: `setupEM`, `setupThermal`, `stackupEditor`, `resultViewer`, `fieldViewer`, and Windows-side `run_palace`/`combine_snp` wrappers that forward into WSL against the current directory - the same way setupEM's own "Start Simulation" button does internally - so both work whether typed at a plain Windows prompt or from inside WSL.

It also creates an `activate_palace` command that activates the venv in your current terminal, for running gds2palace from command line rather than setupEM GUI. 

install_palace_wsl.sh can also be run by hand inside an existing WSL/Linux terminal (`bash install_palace_wsl.sh`) if you just want to (re)install the Palace side on its own.

## Requirements

**Before you run the installer script**, you need **Python 3.9+ installed**: the Python launcher `py`, or `python` on your PATH (tick "Add python.exe to PATH" in the python.org installer). This will be checked by the installer.

It is also recommended that you have already configured a WSL environment, so that the installer script can install Palace there. 

**On the WSL side**, you have the same `sudo` requirements as the [Linux installer](../install_linux/README.md) (for `curl`, Apptainer, etc., if any of those are missing inside that WSL distro), but this is usually not an issue, since the account `wsl --install` creates during first-run setup already has sudo access by default.

## What the script does, automatically 
It creates the Windows venv and installs setupEM/gds2palace into it; generates the launcher `.bat` files above and adds them to your PATH; optionally downloads the KLayout integration script (`--with-klayout`); and, once WSL is ready, installs Palace inside WSL as described below, plus generates `run_palace`/`combine_snp` there.

## AWS Palace solver
By default, this installation script also installs the Palace solver into WSL using an Apptainer container image.  

The script installs [Apptainer](https://apptainer.org/) via the Apptainer PPA (`sudo add-apt-repository ppa:apptainer/ppa`, on apt-based distros), then runs `apptainer pull` on a **prebuilt container image published by this repo's maintainer** at `oras://ghcr.io/volkermuehlhaus/palace_0200:latest` (Palace 0.20.0; `--palace-version 0181` pulls the previous image, Palace 0.18.1)  

This container image is saved to `~/palace_0200.sif` (exact name depends on Palace version) and reused on every re-run. It is not an official AWS Palace release artifact, since Palace's own CI doesn't publish a pullable image. 

If you wish to build a container image yourself, see [`doc/building-palace-apptainer.md`](../../doc/building-palace-apptainer.md) 

## After the installation

- The setupEM window includes a simple 3D viewer for field results. For a full-featured one, install [ParaView](https://www.paraview.org/).
- With `--with-klayout`, the installer adds the KLayout integration script, not KLayout itself.
