# Create AWS Palace FEM Models from GDSII layout files

![Intro](./doc/png/gds2palace_banner.png)

The files provided here enable RFIC FEM simulation using AWS Palace from GDSII layouts created in [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) RFIC technology. 

Palace, is an open-source, parallel finite element code for full-wave 3D electromagnetic simulations. It can be scaled from single computer to large high performance simulation clusters and cloud-based computing.  
https://awslabs.github.io/palace/stable/  

In addition to AWS Palace, gds2palace can also generate models for [Elmer FEM](https://www.elmerfem.org/), as an additional workflow option for EM (S-parameter) simulation as well as steady-state thermal simulation. See [CHANGES.md](./doc/CHANGES.md) for this and other recent additions.

The gds2palace workflow in this repository is pre-configured for GDSII layout files in the [IHP SG13G2 Open PDK.](https://github.com/IHP-GmbH/IHP-Open-PDK)
Special thanks to IHP and the public funded German project FMD-QNC (16ME0831) https://www.elektronikforschung.de/projekte/fmd-qnc for financial support, which has contributed to this work.

# Quick install

One script installs everything you need: a Python environment with gds2palace and its user interface [setupEM](https://github.com/VolkerMuehlhaus/setupEM), the AWS Palace solver (a ready-made container image, or on Linux without sudo the pip package palace-solver), and the scripts that run a Palace model. No clone of this repository is needed.

- **Linux:** download and run `install_gds2palace.sh`, see [Installing on Linux](./scripts/install_linux/README.md).
- **Windows:** download and run `install_gds2palace.bat`, see [Installing on Windows + WSL](./scripts/install_windows/README.md). gds2palace and setupEM run on Windows, the Palace solver runs in WSL.

Then start `setupEM`, or run one of the model scripts in [workflow/](./workflow/).

If you only want the Python package, e.g. because Palace runs on another machine: `pip install gds2palace`, or `pip install setupEM` for the user interface with gds2palace.

gds2palace is one of several tools for EM simulation of IHP SG13G2 layouts (KLayout plug-in, user interface, openEMS workflow, layout clean-up, result plots, circuit models). For an overview, see [Which tool for what](./doc/toolchain_overview.md).

# Documentation
An extensive User's Guide for the gds2palace workflow is available in PDF format here:  
[gds2palace FEM workflow for IHP](./doc/gds2palace_workflow_userguide.pdf) 

The latest documentation is maintained in Markdown format here, and can be ahead of the PDF document above:  
[gds2palace_workflow_userguide.md](./doc/userguide_md_format/gds2palace_workflow_userguide.md)

An overview of the EM solver ecosystem (tools and utilities) for IHP SG13 can be found here:  
https://github.com/IHP-GmbH/IHP-Open-PDK/tree/main/ihp-sg13g2/libs.doc/doc

# System requirements
gds2palace itself runs on Linux, Windows and macOS. It creates model files for the AWS Palace FEM solver, which runs on Linux (on Windows: in WSL) and is installed by the install scripts above, or separately as described in chapter "Installing Palace".

At least 32 GB of RAM is recommended for this workflow, complex model might require 64 GB or more.  
In addition to Palace that is required for simulation of the output files, these Python modules are required to use the gds2palace workflow:

- gdstk (gds2palace 0.10 and older used gdspy)
- gmsh
- numpy
- shapely 2.0 or newer
- scikit-rf (for the script that converts Palace output to Touchstone SnP format, not installed with gds2palace)
- matplotlib and gdspy (only for the inductor synthesis and pcLab example scripts: `pip install gdspy`)

Two external tools are needed for parts of the workflow, but are not Python modules and must be installed separately:

- [ParaView](https://www.paraview.org/) — to view field-dump output (Palace/Elmer EM) and Elmer thermal result files.
- An MPI implementation — only needed for multi-process Elmer runs (`settings['ELMER_MPI_THREADS']`). Use OpenMPI or MPICH on Linux/macOS; on Windows, install [Microsoft MPI](https://learn.microsoft.com/en-us/message-passing-interface/microsoft-mpi).

Documentation assumes that you have created a Python venv named "palace" in ~/venv/palace and installed the modules there.

## Installing Palace

AWS Palace itself can be installed in multiple ways. For a smooth interaction with the gds2palace workflow, it is recommended to create some scripts that help running the model and convert the Palace results to SnP Touchstone files.

For development of this workflow, Palace was installed using the Singularity/Apptainer installation method. This was rather simple and straightforward, even with no knowledge about container usage. The resulting apptainer file palace.sif can be integrated very easily in a Linux system like the Ubuntu 24.04 system used here, and can then be moved to other Linux machines using simple copy of the container file. The script to start Palace from the apptainer is included in the scripts directory in this repository.

### Installing the Palace solver using **apptainer container manager**:

A detailed step-by-step guide is available here:
[building-palace-apptainer.md](./doc/building-palace-apptainer.md)

A pre-built container image for Palace 0.20.0 is also available, if you'd rather not build
anything yourself. It runs on all Intel processors since 2013 and all AMD processors since
2017. To download it into your home directory:

```
$ apptainer pull ~/palace_0200.sif oras://ghcr.io/volkermuehlhaus/palace_0200:latest
```

The example script [`scripts/run_palace`](./scripts/run_palace) starts `~/palace.sif`: set the file name there to the image you downloaded. The install scripts above do both steps for you.

### Installing the Palace solver as a **pip package** (Linux without sudo)

On a Linux machine where you have no sudo, such as a shared server or a cluster login node, Palace can be installed as the pip package [palace-solver](https://github.com/benvial/palace-solver), a third-party package with Palace, its libraries and its own MPI. The Linux install script takes this route by itself when it has no sudo. By hand, in the gds2palace venv (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.install_palace --install
```

This checks the machine, installs palace-solver, writes `run_palace` and runs the installation check below. It runs on one machine and is about 5 to 10 % slower than a Palace built for the processor; see "Installing AWS Palace" in the [user's guide](./doc/userguide_md_format/gds2palace_workflow_userguide.md) for its limits. On Windows, use Palace in WSL.

### Installing the Palace solver using **spack package manager**
Palace can also be created from source with a few simple commands. All tools required by the build process will be downloaded and installed automatically by spack, so you can sit and watch while your system builds the software.

A detailed step-by-step guide for compiling Palace using the **spack package manager for Linux**:
[building-palace-spack.md](./doc/building-palace-spack.md)  
Thread on compiling Palace using the **spack package manager for MacOS**:
[Spack install for MacOS outdated?](https://github.com/awslabs/palace/issues/581)  

You can use any of the installation methods described on the AWS Palace web site. The gds2palace workflow does not change, it only creates the input files for Palace and does not care how you installed Palace, or on what platform you run the actual Palace simulation from these model files. To start Palace from setupEM, a wrapper script **run_palace** is used, and this is where you point to your actual installation (even remote copy & remote simulation is possible). The install scripts write run_palace for you.

### Checking the installation

Before the first model on a new machine, check the solver installation (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.check_palace     # Palace, through run_palace and combine_snp
python -m gds2palace.scripts.check_elmer      # Elmer FEM, thermal and EM (--thermal-only for thermal use)
```

Each check solves a small model that ships with gds2palace, compares the results with stored values, and ends with `... is ready` or names what failed. If a model fails but the check passes, the problem is in the model, not in the installation. In setupEM 0.21.1 and newer, **Simulator > Check Solver Installation** runs the same checks. See [scripts/README.md](./scripts/README.md) for details.


# Workflow

The screenshot below shows the workflow: user input is the GDSII layout file and a Python script that configures the simulation model, pointing to the GDSII file and to the technology stackup file and defining simulation settings. 

![Workflow overview](./doc/png/workflow_overview.png)

For more details, please have a look at the detailed user's guide.
[gds2palace FEM workflow for IHP](./doc/gds2palace_workflow_userguide.pdf) 

combine_snp also writes a file with de-embedded results, using the port geometry in `port_information.json`. Ports on a port wall (gds2palace 0.10.0 and newer) are removed by calibration with line standards. At all other ports, an estimated port inductance is removed. Tube ports stay as they are.

# Minimum configuration

The screenshot below shows a minimum configuration, which consists of the XML technology stackup, the GDSII layout, one simulation model file (here named run_inductor_diffport.py)  and the gds2palace utility modules with all the “behind the scenes” code that you don’t need to modify.

![Minimum files](./doc/png/minimum_files.png)

If you install gds2palace as a Python module (pip install gds2palace), the gds2palace folder is located in the Python path and is not required in the model directory. The latest IHP stackup files from [XML_stackup/latest/IHP](XML_stackup/latest/IHP) are installed with the package: `utilities.get_stackup_path('SG13G2_FEM_200um.xml')` returns the full path of one, and `utilities.get_stackup_path()` prints the folder and the available files.

# Running gds2palace

The simulation model file (Python code) can be run on the command line. After reading and processing the input files, a 3D viewer comes up and shows the resulting 3D model. This viewer is the graphical interface of the gmsh meshing library, and provides many options for inspection of the model. At this point, the model is not meshed yet, so that we can see the raw geometries.

![premesh](./doc/png/premesh.png)

To see the structure of the 3D model, you can go to Tools > Visibility. In the screenshot, you can see that dielectric boxes (SiO2, Passive, AIR etc) have been added around the GDSII polygons, with an offset value in xy direction from the “margins” parameter in the model file. Around that, we have another layer of air on all six sides, using the same margins value.

Metals have been created as surfaces. All polygons on each layer are merged, if possible, and then each of the resulting polygons is created as a separate surface. To be more precise, all faces of each resulting polygon body (top, bottom and side walls) form one surface group, named after the layer and a number, e.g. TopMetal2_1.

You can also see two ports P1 and P2 created as surfaces. The outer simulation boundary is this example is a surface “Absorbing boundary” that is defined as absorbing boundary in the Palace config file. When we are done with inspecting the model (which is optional, no user action is required!), the gmsh viewer window can be closed to proceed with meshing.

After closing the gmsh geometry preview, the simulation model script will mesh these geometries, which can take a while and will show lots of status information on the command line. When meshing is completed, the gmsh 3D viewer will be displayed again, showing the overall mesh.

![meshed_all](./doc/png/meshed_all.png)

This is too complex to see anything, but we can now go to Tools > Visibility and select one or more groups to be displayed:  
![meshed_metals](./doc/png/meshed_metals.png)

SiO2 around the metals:  
![meshed_oxide](./doc/png/meshed_oxide.png)

When you are done with inspection of the model (which is optional, no user action is required!), the gmsh viewer window can be closed to finish model generation. The workflow code has now created the required file to start Palace: the simulation control file config.json and the mesh file.

![config](./doc/png/config.png)

To simplify running the solver, in addition to mesh file and config file, a script file was also created named “run_sim”.
This starts a script “run_palace” where you can define in detail how to run Palace. It is recommended that you place this run_palace script in your PATH, configured for the actual machine where you want to run Palace.

![run_sim](./doc/png/run_sim.png)

For workflow development and test, Palace was installed into an apptainer container, as documented in the Palace documentation in chapter “Build using Singularity/Apptainer”. The script “run_palace” in [scripts/](scripts/) starts Palace inside the palace.sif container, which is located in the user’s home directory, and passes one command line argument (the config.json file). The additional parameter -np 8 tells Palace to run with 8 MPI processes. This partitions the simulation domain into 8 pieces, each solved in a separate process, and then combines the results into one output directory. Adapt the container path and the number of processes to your machine.

![run_palace](./doc/png/run_palace.png)

Running Palace is not very spectacular, the simulation progress is shown in the terminal window. 

![palace_solver](./doc/png/palace_solver.png)

When “run_palace” is finished, Palace output files are created in the “output” directory below the simulation model directory. A simulation log file is stored in file `palace.json` and from Palace version 0.16 on, this also logs the required memory (total and per thread). S-parameters are in *.csv file format, which we need to convert now. 

![palace_output](./doc/png/palace_output.png)

To do that conversion, the run_sim script where we started simulation with “run_palace” executes another command “combine_snp”.
combine_snp is a script that searches for Palace s-parameter files (port-S.csv) and converts them to Touchstone file format, it is provided in the scripts folder of this repository.  

If the model was simulated for selected port excitations only, missing rows in the S-parameter file will be padded with zeros.

It should be noted that Palace frequency domain simulation cannot go down to 0 Hz. The workflow script replaces a 0 Hz start frequency by two low frequency points, 10 MHz and 20 MHz (higher for meshes finer than 0.5 µm, where the solver fails at 10 MHz), and the sweep starts at fstep. If simulation results include such low frequency data, combine_snp will create an additional S-Parameter file with suffix “_dc”, with a DC value extrapolated from the EM simulated data. Always check that DC extrapolated dataset carefully before use!

![snp_output](./doc/png/snp_output.png)

# Showcase 

As an example what is possible using this workflow, the screenshot below shows the simulation of a compact on-chip Butler matrix layout for 93 GHz created by Ardavan Rahimian for IHP OpenPDK  Tapeout July 2025. The design is available at https://github.com/IHP-GmbH/TO_July2025/tree/main/W_Band_Butler_Matrix_IC

Author of this design: https://ieeexplore.ieee.org/author/37535797800

For the simulation shown below, port 1 was excited at a frequency of 93 GHz. Simulation took ~ 4 minutes for that one excitation at one frequency. Visualization of results was done using Paraview.

![butler 1](./doc/png/butler1.png)

![butler 2](./doc/png/butler2.png)

![butler 3](./doc/png/butler3.png)

Current density at 93 Ghz:

![butler 4](./doc/png/butler4.png)

![butler 5](./doc/png/butler5.png)

# How to cite

If you use gds2palace in a publication, please cite it. The **Cite this repository** button on the GitHub repository page gives APA and BibTeX entries, generated from [CITATION.cff](./CITATION.cff).

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23984876.svg)](https://doi.org/10.5281/zenodo.23984876)

Each release of gds2palace is archived on Zenodo with its own DOI. The DOI above, 10.5281/zenodo.23984876, always resolves to the latest version; the record lists the DOIs of all versions, so you can cite the version you used.

Please also cite the [Palace](https://github.com/awslabs/palace) solver that computed your results.

# License

This project is licensed under the GNU General Public License v3.0 or later (GPL-3.0-or-later) - see [LICENSE](./LICENSE) for the full text.

