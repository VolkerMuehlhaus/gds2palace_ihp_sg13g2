# gds2palace FEM workflow for IHP User’s Guide 

Volker Mühlhaus,volker@muehlhaus.com
---
Document version: 2026-12-24

## Contents
[What's New](#whats-new)  
[About this workflow](#about-this-workflow)  
[Workflow](#workflow)  
[Required software and Python modules](#required-software-and-python-modules)  
&ensp;[Recommended installation of gds2palace as Python module](#recommended-installation-of-gds2palace-as-python-module)  
&ensp;[Alternative, no longer recommended: local gds2palace directory](#alternative-no-longer-recommended-local-gds2palace-directory)  
&ensp;[External tools (not Python modules)](#external-tools-not-python-modules)  
[Installing AWS Palace](#installing-aws-palace)  
&ensp;[Installing the Palace solver using Apptainer](#installing-the-palace-solver-using-apptainer)  
&ensp;[Installing the Palace solver as a pip package (without sudo)](#installing-the-palace-solver-as-a-pip-package-without-sudo)  
&ensp;[Installing the Palace solver using spack package manager](#installing-the-palace-solver-using-spack-package-manager)  
&ensp;[Running Palace (after installation)](#running-palace-after-installation)  
&ensp;[Checking the Palace installation](#checking-the-palace-installation)  
[Quick tour](#quick-tour)  
&ensp;[Simulation model: Input files](#simulation-model-input-files)  
&ensp;[Simulation model: Simulation control](#simulation-model-simulation-control)  
&ensp;[Simulation model: Ports](#simulation-model-ports)  
&ensp;[Running the model code to create Palace input files](#running-the-model-code-to-create-palace-input-files)  
&ensp;[Running Palace FEM simulation from our input files](#running-palace-fem-simulation-from-our-input-files)  
[Simulation model file in detail](#simulation-model-file-in-detail)  
&ensp;[Input files](#input-files)  
&ensp;[settings](#settings)  
&ensp;[Port configuration](#port-configuration)  
&ensp;[Filenames and flow control](#filenames-and-flow-control)  
[Examples](#examples)  
[Conductor loss modelling](#conductor-loss-modelling)  
[Dielectric loss modelling](#dielectric-loss-modelling)  
[Advanced topics](#advanced-topics)  
&ensp;[Adaptive mesh refinement at selected frequencies only](#adaptive-mesh-refinement-at-selected-frequencies-only)  
&ensp;[Using wave ports instead of lumped ports not supported](#using-wave-ports-instead-of-lumped-ports-not-supported)  
&ensp;[Using S-Parameter output, model extraction](#using-s-parameter-output-model-extraction)  
&ensp;[Lumped circuit model extraction](#lumped-circuit-model-extraction)  
&ensp;[Mathematical "black box" vector fit](#mathematical-black-box-vector-fit)  
[Using gds2palace with Elmer FEM for EM simulation](#using-gds2palace-with-elmer-fem-for-em-simulation)  
&ensp;[Installing Elmer FEM](#installing-elmer-fem)  
&ensp;[From a Palace model to an Elmer model](#from-a-palace-model-to-an-elmer-model)  
&ensp;[Frequency sweep](#frequency-sweep)  
&ensp;[Mesh order and solver method](#mesh-order-and-solver-method)  
&ensp;[Boundary conditions and current limitations](#boundary-conditions-and-current-limitations)  
&ensp;[Running the Elmer EM simulation and getting S-parameters](#running-the-elmer-em-simulation-and-getting-s-parameters)  
[Using gds2palace with Elmer FEM for thermal simulation](#using-gds2palace-with-elmer-fem-for-thermal-simulation)  
&ensp;[Stackup XML: thermal material properties](#stackup-xml-thermal-material-properties)  
&ensp;[Heat sources and constant-temperature boundaries](#heat-sources-and-constant-temperature-boundaries)  
&ensp;[Model script settings](#model-script-settings)  
&ensp;[Running ElmerSolver and viewing results](#running-elmersolver-and-viewing-results)  
&ensp;[Using setupThermal instead of writing Python code](#using-setupthermal-instead-of-writing-python-code)  
[Appendix](#appendix)  
&ensp;[Understanding volumes and surfaces created from GDSII](#understanding-volumes-and-surfaces-created-from-gdsii)  
&ensp;[Overlapping volumes: Priority](#overlapping-volumes-priority)  
&ensp;[Mapping of Volumes and Surfaces to Palace materials](#mapping-of-volumes-and-surfaces-to-palace-materials)  
&ensp;[Extended XML stackup format](#extended-xml-stackup-format)  
&ensp;[Software versions used in this document](#software-versions-used-in-this-document)  
&ensp;[List of examples](#list-of-examples)  



## What's New

This chapter gives a brief overview of the major features of the last months, newest first. For the complete, dated change log, see [`CHANGES.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/CHANGES.md) in the repository.

- **Stackups for 300 µm chip height** (gds2palace 0.17.0). The bundled IHP stackups now come for IHP's default chip height of 300 µm: new SG13G2 files next to the 200 µm ones, and `SG13CMOS5L_300um.xml` and `IntM4TM2_FEM_300um.xml` instead of `SG13CMOS5L_200um.xml` and `IntM4TM2_FEM_250um.xml`. **Scripts that use one of the two old names need a change.** See [`XML_stackup/latest/IHP/README.md`](../../XML_stackup/latest/IHP/README.md#changed-in-gds2palace-0170).
- **Assemblies of chips** (gds2palace 0.15.0 and 0.16.0). Each chip of an assembly is exactly as large as drawn, chips that are not in the layout are left out, and the thermal exports of the dies are placed in the assembly and merged into one thermal map. The latest stackups include IHP's IntM4TM2 interposer. See [`more_examples/chiplet_split_at_pillars`](../../more_examples/chiplet_split_at_pillars/README.md) and "[An assembly of dies](../thermal_whole_chip_models.md#an-assembly-of-dies)" in `thermal_whole_chip_models.md`.
- **Coarse device models in thermal simulations** (gds2palace 0.14.0). A whole chip meshed coarsely, with the temperature of each transistor from a correction. See "[Coarse device models](../thermal_whole_chip_models.md#coarse-device-models)" in `thermal_whole_chip_models.md`.
- **Fill factor correction for vias merged by gds_prepare_for_EM** (gds2palace 0.13.3), which stores each merged via's fill factor in the layout. See `settings['fill_factor_correction']` in "Conductor modelling".
- **Palace as a pip package and installation checks** (gds2palace 0.13.2). On Linux without sudo, Palace comes from the pip package palace-solver; `check_palace` and `check_elmer` solve a small model and say whether the solver is ready. See "Installing the Palace solver as a pip package (without sudo)" and "Checking the Palace installation".
- **Stackup XML: Priority, datatype per layer, allowed values, thermal conductivity per direction** (gds2palace 0.13.0). Overlapping volumes, e.g. mold compound around a die; a metal and a keepout on one GDS layer number; limits for stackup Variables; one thermal conductivity along the wafer and another one through it. See "Overlapping volumes: Priority" and "Extended XML stackup format" in the Appendix.
- **Thermal results: heat flux, temperature gradient and heat flow per boundary** (gds2palace 0.13.0). See "Running ElmerSolver and viewing results".
- **Tube ports** (gds2palace 0.12.0). A via port drawn with an area becomes the four side walls of that box, for a port that stands for a conductor such as a copper pillar between two chips. See "Port configuration".
- **Port walls** (gds2palace 0.10.0). Ports at the layout edge are removed from the result by calibration with line standards. See "Calibrated de-embedding at port walls".
- **Multielement ports** (gds2palace 0.9.3). Several shapes on one port layer form one port, e.g. the fingers of a transistor. See "Port configuration".
- **settings['conductor_model']** (gds2palace 0.9.0): `'surface'` (default, surface impedance), `'hybrid'` (surface impedance by local trace width, from gds2palace 0.18.0, experimental), `'solve_inside'` (conductors meshed as volumes) or `'solve_inside_skin'` (volumes with skin layers), for accurate Q and conductor loss. It replaces `settings['filled_metals']`. See "Choosing the conductor model" in chapter "Conductor loss modelling".
- **Elmer FEM as an additional solver**, for EM (S-parameters) and steady-state thermal simulation from the same layout, stackup and model script; **setupThermal** in setupEM builds thermal models without Python code. See chapters "Using gds2palace with Elmer FEM for EM simulation" and "... for thermal simulation".
- **Derived layers and reference-relative positions in the XML stackup.** A layer computed from other layers with boolean operations and resizing, e.g. SG13G2 resistors; a layer placed relative to the edge of another one. See "Extended XML stackup format" in the Appendix.

The XML stackup file format used by both Palace and Elmer models has grown to support these new features. See chapter "Extended XML stackup format" in the Appendix, and the full attribute reference in [`XML_stackup_format.md`](../XML_stackup_format/XML_stackup_format.md).

## About this workflow 
Palace, for **PA** rallel **LA** rge-scale **C** omputational **E** lectromagnetics, is an open-source, parallel finite element code for full-wave 3D electromagnetic simulations. It can be scaled from single computer to large high performance simulation clusters and cloud-based computing.  
<https://awslabs.github.io/palace/stable/>   
<https://aws.amazon.com/de/blogs/quantum-computing/aws-releases-open-source-software-palace-for-cloud-based-electromagnetics-simulations-of-quantum-computing-hardware/>  
The gds2palace workflow enables RFIC FEM simulation using Palace from GDSII layout files. 

## Workflow  
In this document, the status of the IHP workflow developed for AWS Palace FEM solver is documented.  
Two files must be provided by the user: the **layout in GDSII format** and a **simulation model script** in Python. This simulation script references the technology stackup file (XML format) and calls functions from the workflow code to create two output files for Palace: the **simulation mesh file** which is built from geometries and stackup, and the **simulation control file** in *.json format which defines material settings and simulation settings.  

Having these two files, the user can now run the FEM simulation in Palace. The simulation model script can start an external command to start simulation, or the user can run Palace on a platform of his choice. This way, the files for Palace can be created on any desktop computer, and the Palace simulation can be done on the same computer or on a very different system. This gives many options to scale Palace simulation power as needed, using the exact same Palace input data from our workflow.  


![Workflow overview: from GDSII layout, XML stackup and model script to Palace input files](./images/gds2palace_workflow_userguide.pdf-0003-09.png)


## Required software and Python modules 

The gds2palace Python workflow creates AWS Palace model files (mesh file + config file). To actually simulate these models, you need to have AWS Palace installed. Installing Palace is described below in chapter “Installing AWS Palace”. 

### All-in-one installation script for Linux

An installation script for Linux is available, which

- creates the Python venv for gds2palace and its user interface setupEM
- installs gds2palace, setupEM and all dependencies
- installs the AWS Palace solver as an Apptainer container image, and checks that it runs. Without sudo, or if Apptainer can't be installed, it installs Palace as the pip package palace-solver instead (see "Installing the Palace solver as a pip package" below). `--palace pip` or `--palace apptainer` chooses the route yourself.
- installs the scripts to run Palace models from gds2palace (run_palace, combine_snp)

See <https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/scripts/install_linux>

For Windows there is an installation script too. It installs gds2palace and setupEM on Windows and the AWS Palace solver in WSL (Windows Subsystem for Linux), and sets up setupEM to send its simulations there. See <https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/scripts/install_windows>

gds2palace is one of several tools for EM simulation of IHP SG13G2 layouts: a KLayout plug-in, the user interface setupEM, a workflow for openEMS, layout clean-up, result plots and circuit models. For an overview, see <https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/toolchain_overview.md>

### Manual installation

It is recommended to install gds2palace into a Python virtual environment. In this document, we assume Linux environment and install to a virtual environment `palace` that is located in the user’s home directory at `~/venv/palace` 

This is how to create that virtual environment: 

```
cd ~
python3 -m venv ~/venv/palace
```

### Recommended installation of gds2palace as Python module 

The easiest method to install the gds2palace Python workflow is to use the preconfigured package which automatically installs all dependencies (gdstk, gmsh, numpy, shapely). We activate the virtual environment and install to there:  

```
source ~/venv/palace/bin/activate
pip install --upgrade gds2palace
pip install scikit-rf
```

scikit-rf is not installed with gds2palace. It is needed by the scripts that postprocess the Palace results (`combine_snp`, `palace_summary.py`), so install it in the same venv.

That’s all we need to do for installing the gds2palace Python module. The latest IHP stackup files (SG13G2, SG13CMOS5L and the IntM4TM2 interposer, see [`XML_stackup/latest/IHP/README.md`](../../XML_stackup/latest/IHP/README.md)) ship with the package: `utilities.get_stackup_path('SG13G2_FEM_300um.xml')` returns the full path of one, and `utilities.get_stackup_path()` without an argument prints the folder and the available files. The number in the name is the total chip height: 300 µm is IHP's default, and the SG13G2 stackups also come for chips ordered at 200 µm. If you install gds2palace this way, you only need the gds2palace repository for the examples, the legacy stackup files and the documentation.  

To run a model script using gds2palace, you then activate the venv first:

```
source ~/venv/palace/bin/activate
```

As an alternative, it would also be possible to work with a local copy of the gds2palace directory, as described below. However, this is more complicated and no longer recommended! 

### Alternative, no longer recommended: local gds2palace directory 

It is possible to use a local directory with gds2palace module code. This directory can be downloaded from the gds2palace github repository and must always be copied to the directory where the *.py simulation model is located. The simulation model must then have a code line to include that local gds2palace directory in the Python path.  

In this case, Python module dependencies must be installed manually:  

```
source ~/venv/palace/bin/activate
pip install gdstk
pip install gmsh
pip install numpy
pip install "shapely>=2.0"
pip install scikit-rf
```

This virtual environment with installed dependencies can be used to run gds2palace and the scripts that postprocess the Palace simulation results. To activate this Python environment on the command line: 

```
source ~/venv/palace/bin/activate
```

### External tools (not Python modules)

Two more tools are needed for parts of the workflow, but are not installed via pip:

- [ParaView](https://www.paraview.org/) — to view field-dump output (Palace/Elmer EM) and Elmer thermal result files.
- An MPI implementation — only needed for multi-process Elmer runs (`settings['ELMER_MPI_THREADS']`, see chapter "Installing Elmer FEM"). Use OpenMPI or MPICH on Linux/macOS; on Windows, install [Microsoft MPI](https://learn.microsoft.com/en-us/message-passing-interface/microsoft-mpi).

## Installing AWS Palace 

To actually simulate the model created by gds2palace, you need to have AWS Palace installed. Different methods of installing Palace are described at <https://awslabs.github.io/palace/stable/install/>  but we have compiled the most relevant methods for gds2palace users below.  

### Installing the Palace solver using Apptainer 

For development of gds2palace, Palace was installed using the Singularity/Apptainer installation method. This was rather simple and straightforward, even with no knowledge about container usage. A step-by-step guide can be found here: [building-palace-apptainer.md](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/building-palace-apptainer.md)

A pre-built container image for Palace 0.20.0 is also available, if you'd rather not build anything yourself. It runs on all Intel processors since 2013 and all AMD processors since 2017. To download it into your current directory:  

```
$ apptainer pull palace_0200.sif oras://ghcr.io/volkermuehlhaus/palace_0200:latest
```

### Installing the Palace solver as a pip package (without sudo)

On a Linux machine where you have no sudo, such as a shared server or the login node of a cluster, Apptainer is often not available. Palace can then be installed as the pip package [palace-solver](https://github.com/benvial/palace-solver). It is a third-party package that contains Palace, its libraries and its own MPI (about 100 MB). The Linux installation script takes this route by itself when it has no sudo. To do it by hand, in the gds2palace venv (gds2palace 0.13.2 and newer):

```
source ~/venv/palace/bin/activate
python -m gds2palace.scripts.install_palace --install
```

The script checks the machine (glibc 2.28 or newer, the system library `libatomic`), installs palace-solver, and writes the `run_palace` script into the venv, plus `combine_snp` if there is none yet. At the end it runs the installation check described in "Checking the Palace installation" below.

Compared with the container:

- It runs on one machine, with any number of its cores. The container has the same limit in practice.
- Its Palace version can differ from the container's (both are Palace 0.20.0 at the time of writing), so results can differ slightly from a colleague's.
- It is about 5 to 10 % slower than a Palace built for the processor.
- It needs the system library `libatomic.so.1`. Debian and Ubuntu always have it; on RHEL 8 or 9, an administrator installs it with `sudo dnf install libatomic`.

Everything is installed inside the venv, nothing system-wide. `pip install -U palace-solver` updates it. To remove it, run `pip uninstall palace-solver` and delete `run_palace` in the venv's `bin` folder. Where the files are: see "Where things are" in the [Linux installation README](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/scripts/install_linux).

On Windows, use Palace in WSL, as the Windows installation script does.

### Installing the Palace solver using spack package manager 

Palace can also be created from source with a few simple commands. All tools required by the build process will be downloaded and installed automatically by spack, so you can sit and watch while your system builds the software.  
A step-by-step guide for compiling Palace using the **spack package manager for Linux** : [building-palace-spack.md](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/building-palace-spack.md)

### Running Palace (after installation) 

You can use any of the installation methods described on the AWS Palace web site. The gds2palace workflow does not change, it only creates the input files for Palace and does not care how you installed Palace, or on what platform you run the actual Palace simulation from these model files.  

To start Palace from setupEM, a wrapper script **run_palace** is used, and this is where you point to your actual installation (even remote copy & remote simulation is possible). The installation scripts write run_palace for you. If you installed Palace another way, take the run_palace script from the scripts folder in the gds2palace repository and adjust it to your path settings and number of processor cores.  

The run_palace that the installation scripts write (container or pip package) takes the number of processes from the environment variable `PALACE_NP`, else from the job scheduler (Slurm), else the default chosen at installation. For one run with 8 processes: `PALACE_NP=8 ./run_sim` in bash, or `env PALACE_NP=8 ./run_sim` in any shell, also tcsh. A container run_palace written before December 2026 has a fixed number: run the installation script again once to get the new one.

### Checking the Palace installation

Before the first model on a new machine, check the Palace installation itself (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.check_palace
```

The check solves a small thru line that ships with gds2palace. It uses run_palace and combine_snp, the same chain as a real model. It compares the S-parameters with stored values, checks the physics of the line, and prints the run times. It ends with `Palace <version> is ready`, or names what failed. With another Palace version than the stored one, a small difference is reported as a version effect, not as a failure.

Run it on the machine where run_palace is. It needs scikit-rf. The run takes seconds on a workstation and may take a minute or more on a laptop or in WSL. The check is also useful when a model fails: if the check passes, Palace works and the problem is in the model.

In setupEM (0.21.1 and newer), **Simulator > Check Solver Installation** runs the same check, on Windows inside WSL. On Linux without Palace, it offers to install the pip package.

## Quick tour 

This chapter will give a very brief overview of the workflow usage, without going into the details.  

To get started, we need a directory that contains:  
- GDSII layout file to be simulated  
- XML stackup file  
- Only if gds2palace is **not** installed as Python module: local copy of gds2palace directory  

In addition, we need the simulation model code in Python, which brings the workflow to life. Below are the most important code sections that need to be configured by the user.  

### Simulation model: Input files 

In this section, the user specifies the GDSII data source and the technology stackup file.  

```python
# ===================== input files and path settings =======================

gds_filename = "line_simple_viaport.gds"   # geometries
XML_filename = "SG13G2_nosub.xml"          # stackup

# preprocess GDSII for safe handling of cutouts/holes?
preprocess_gds = False
```


### Simulation model: Simulation control 

In this section, the user needs to specify frequency range and mesh settings.  There are additional optional settings that can be applied, as discussed later in this document.  

```python
settings['unit']   = 1e-6  # geometry is in microns
settings['margin'] = 50    # distance in microns from GDSII geometry boundary to simulation boundary

settings['fstart']  = 0e9
settings['fstop']   = 100e9
settings['fstep']   = 2.5e9

settings['refined_cellsize'] = 2  # mesh cell size in conductor region
settings['cells_per_wavelength'] = 10   # how many mesh cells per wavelength, must be 10 or more

settings['meshsize_max'] = 70  # microns, override cells_per_wavelength
settings['adaptive_mesh_iterations'] = 0
```

Users who are familiar with the IHP openEMS workflow will notice many similarities, although some implementation details are different.  

One important difference is that FEM simulates one frequency after another, so frequency settings have an effect on total simulation time. However, Palace is configured to use an adaptive frequency sweep, which will EM simulate only the minimum required number of frequencies across the band, and then create all other frequency points using interpolation. This adaptive sweep is enabled by default in our workflow.  

Another important difference is the use of “refined_cellsize” to create the mesh: the gmsh meshing engine will always create a mesh based on all geometry detail, no matter how small it is, and then apply an additional mesh refinement based on “refined_cellsize” along the metal edges.  

### Simulation model: Ports 

Additional important user input are the port definitions.  

Similar to the IHP openEMS workflow, **ports are created based on polygons from the GDSII file** , located on special layers that are not part of the IHP layer table. Each port needs to use a different source layer in the GDSII file.  

The port mapping defines the port number and port impedance, and then maps the port geometry from the special GDSII input layer (usually 201 and above) to actual IHP technology layers. For the vertical ports shown here, we have from_layername and to_layername. For in-plane ports, we would have target_layername instead. Finally, the port direction is required to specify vertical ports or in-plane ports and their direction/polarity.  


```python
simulation_ports = simulation_setup.all_simulation_ports()
# instead of in-plane port specified with target_layername,
# we here use via port specified with from_layername and to_layername
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
    from_layername='Metal1', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=2, voltage=1, port_Z0=50, source_layernum=202,
    from_layername='Metal1', to_layername='TopMetal2', direction='z'))
```


For this Palace workflow, the voltage parameter is not supported yet by the Palace solver. Palace only supports opposite polarity by reversing the port direction. **But here in our workflow, we use this voltage parameter to specify if a port is active: ports with voltage=0 will not be excited.**  

It must be noted that Palace behaves differently from other FEM solvers: to get the full S- matrix, we need to run all port excitations, one after another. This only happens if all port voltages are not zero. Only then, the full S-parameter output file can be created.  

**ATTENTION** : If any port excitation is zero, that “zero voltage” port will not be excited and that row in the S-parameter file will be padded with zeros. For example, if we simulate an 8-port circuit and only excite port 1, the S-parameter output will have valid results for S11, S21, … S81 but all other values will be zero. This can be useful to quickly simulate one specific path in the model.  

To get the full S-parameter file, all ports must be defined with non-zero voltage, so that all port excitations are simulated, one after another.  

**PORT SHAPE IN GDSII** : The workflow creates lumped ports in Palace, which need to be 2D sheets. This means that for vertical ports (via ports), you should draw a zero-width box in GDSII (a line), resulting in one vertical 2D sheet. A long, narrow box counts as a line too (short side up to 10 % of the long side): the sheet is then created along the left edge (xmin) of that box if it is taller than wide, else along its bottom edge (ymin), not along its center line.  

**TUBE PORT: A VIA PORT DRAWN WITH AN AREA** : If the short side of the via port shape is more than 10 % of its long side, the port becomes a tube: the four side walls of the shape's bounding box, as one Palace multielement port with the given Z0. Use this where the port stands for a real conductor with a cross section, e.g. a copper pillar or a bump between two chips that are simulated as separate models: draw the outline of that conductor. The port current then flows on the outline, as it does on the conductor, where a single sheet would squeeze it into a strip. `combine_snp` doesn't remove the inductance of a tube port in the `_deembedded` file, because it belongs to the conductor that the port stands for. Tube ports are supported for Palace only, not for Elmer. Before gds2palace 0.12.0, such a shape gave a single sheet along one edge. A complete example, two stacked chips simulated as two models joined at their copper pillars, is in [more_examples/chiplet_split_at_pillars](../../more_examples/chiplet_split_at_pillars/).  

**SEVERAL SHAPES ON ONE PORT LAYER** : Each shape becomes one element of the same port, and the elements are in parallel (a Palace multielement lumped port; the port impedance stays the given Z0). This is useful for a terminal that is spread over several strips, e.g. the source fingers of a multi-finger transistor: draw one line per finger on the same port layer. Multielement ports are supported for Palace only, not for Elmer.  

**Separate ports are not combined**: the workflow doesn't merge several ports into one port of the output file, e.g. two single-ended ports into one differential port. All ports with non-zero voltage are simulated one after another, resulting in n-port S-parameters; combine them afterwards in the circuit simulator or with scikit-rf. A single terminal spread over several shapes is one port: draw the shapes on the same port layer (see above).  

### Running the model code to create Palace input files 

The simulation model file (Python code) can be run on the command line. After reading and processing the input files, a 3D viewer comes up and shows the resulting 3D model. This viewer is the graphical interface of the gmsh meshing library, and provides many options for inspection of the model. At this point, the model is not meshed yet, so that we can see the raw geometries. 


![gmsh preview of the raw model geometry, before meshing](./images/gds2palace_workflow_userguide.pdf-0008-02.png)


To see the structure of the 3D model, you can go to Tools > Visibility.  

In the screenshot, you can see that dielectric boxes (SiO2, Passive, AIR etc) have been added around the GDSII polygons, with an offset value in xy direction from the “margins” parameter in the model file. Around that, we have another layer of air on all six sides, using the same margins value.  

Metals have been created as surfaces. All polygons on each layer are merged, if possible, and then each of the resulting polygons is created as a separate surface. To be more precise, all faces of each resulting polygon body (top, bottom and side walls) form one surface group, named after the layer and a number, e.g. TopMetal2_1. 

You can also see two ports P1 and P2 created as surfaces. The outer simulation boundary is this example is a surface “Absorbing boundary” that is defined as absorbing boundary in the Palace config file.  

When we are done with inspecting the model (which is optional, no user action is required!), the gmsh viewer window can be closed to proceed with meshing. After closing the gmsh geometry preview, the simulation model script will mesh these geometries, which can take a while and will show lots of status information on the command line. With gmsh 5 (gds2palace 0.18.0 and newer), meshing uses up to 8 processor cores.  

When meshing is completed, the gmsh 3D viewer will be displayed again, showing the overall mesh.  


![gmsh view of the complete mesh](./images/gds2palace_workflow_userguide.pdf-0009-02.png)


This is too complex to see anything, but we can now go to Tools > Visibility and select one or more groups to be displayed:  


![Mesh on the conductor surfaces and ports, selected in Tools > Visibility](./images/gds2palace_workflow_userguide.pdf-0009-04.png)


This shows the mesh at the conductor surfaces of Metal1, TopMetal1 and the vertical ports. We can also display the meshed oxide, which has a lot of detail because the metal layers reside inside this volume. The metals have been “cut out” from the dielectric layer, and we see the mesh refinement around the conductor edges.  


![Mesh of the SiO2 volume, with the metals cut out and refined mesh at the conductor edges](./images/gds2palace_workflow_userguide.pdf-0010-01.png)

When you are done with inspection of the model (which is optional, no user action is required!), the gmsh viewer window can be closed to finish model generation. The workflow code has now created the required file to start Palace: the simulation control file config.json and the mesh file.  


```json
{
    "Problem": {
        "Type": "Driven",
        "Verbose": 2,
        "Output": "output/palace_line_viaport"
    },
    "Model": {
        "Mesh": "palace_line_viaport.msh",
        "L0": 1e-06,
        "Refinement": { ... }
    },
    "Solver": {
        "Linear": {
            "Type": "Default",
            "KSPType": "GMRES",
            "Tol": 1e-06,
            "MaxIts": 400,
            "ComplexCoarseSolve": true,
            "EstimatorTol": 0.01
        },
        "Order": 2,
        "Device": "CPU",
        "Driven": {
            "Samples": [
                {
                    "Type": "Linear",
                    "MinFreq": 2.5,
                    "MaxFreq": 100.0,
                    "FreqStep": 2.5,
                    "SaveStep": 0
                },
                {
                    "Type": "Point",
                    "Freq": [0.01, 0.02],
                    "SaveStep": 0
                }
            ],
            "AdaptiveTol": 0.02
        }
            ...
```


### Running Palace FEM simulation from our input files 

To simplify running the solver, in addition to mesh file and config file, a script file was also created named *run_sim*.  


```bash
#!/bin/bash
run_palace config.json
combine_snp
```

(The `run_sim` of a model with port walls first solves the calibration standards, and since gds2palace 0.10.0 the `_data` folder also holds a copy of `combine_extend_snp.py`, the result script matching this gds2palace, which `combine_snp` runs when present.)


This starts a script *run_palace* where you can define in detail how to run Palace. It is recommended that you place this run_palace script in your PATH, configured for the actual machine where you want to run Palace. The installation scripts do this for you.  

For workflow development and test, Palace was installed into an apptainer container, as documented in the Palace documentation in chapter “**Build using Singularity/Apptainer**”.  

The script *run_palace* was then configured to start Palace inside the palace.sif container, which is located in the user’s home directory, and passes one command line argument (the config.json file). The additional parameter _-np 8_ tells Palace to run 8 MPI processes. This partitions the simulation domain into 8 pieces, each solved in a separate process, and the results are combined into one output directory.  


```bash
#!/bin/bash
apptainer exec ~/palace.sif palace -np 8 $1
```


Running Palace is not very spectacular, the simulation progress is shown in the terminal window.  


![Palace simulation progress in the terminal window](./images/gds2palace_workflow_userguide.pdf-0011-08.png)


When *run_palace* is finished, Palace output files are created in the *output* directory below the simulation model directory. S-parameters are in *.csv file format, which we need to convert now.  


![Palace output files](./images/gds2palace_workflow_userguide.pdf-0012-01.png)


To do that conversion, the run_sim script where we started simulation with “run_palace” executes another command *combine_snp*.  

*combine_snp*  is a script that searches for Palace s-parameter files (port-S.csv) and converts them to Touchstone file format. If the model was simulated for selected port excitations only, missing rows in the S-parameter file will be padded with zeros. 

It should be noted that Palace frequency domain simulation cannot go down to 0 Hz. For a 0 Hz start frequency, the workflow script starts the sweep at fstep instead and adds two single frequency points, 10 MHz and 20 MHz, as in the config file above. On a mesh with a refined cell size below 0.5 µm, these two points move up in proportion (e.g. 50 and 100 MHz at 0.1 µm), because there the solver fails at lower frequencies. 

If simulation results include such low frequency data, combine_snp will create an additional S-Parameter file with suffix “_dc”, with a DC value extrapolated from the EM simulated data.[^combine-snp] Always check that DC extrapolated dataset carefully before use! 


![Output files after combine_snp: Touchstone file and DC-extrapolated Touchstone file](./images/gds2palace_workflow_userguide.pdf-0012-06.png)


Two result scripts ship with the pip package (both need scikit-rf): `python -m gds2palace.scripts.combine_extend_snp [folder]` does what `combine_snp` does, and `python -m gds2palace.scripts.palace_summary [folder]` prints the degrees of freedom, solve time, peak RAM and adaptive mesh refinement error of every Palace run below a folder (`--plot` adds a convergence chart for runs with adaptive mesh refinement, needs matplotlib). In a clone of the repository, they are `scripts/combine_extend_snp.py` and `scripts/palace_summary.py`; both have `--help`.

This ends our quick tour of using the gds2palace workflow. There are many additional settings available, which will be described in detail in the next chapters. 

[^combine-snp]: combine_snp is a Python script created for this workflow. DC extrapolation in this script is powered by Python library scikit-rf. 

## Simulation model file in detail 

### Input files 

Typical simulation models require two input files: GDSII geometries and XML stackup. 


```python
# ===================== input files and path settings =======================

gds_filename = "BM_Ardavan_Rahimian_with_ports.gds"   # geometries
XML_filename = "SG13G2_nosub.xml"          # stackup
```


Two settings are available to control processing of the GDSII geometries: 


```python
# preprocess GDSII for safe handling of cutouts/holes?
preprocess_gds = False

# merge via polygons with distance less than .. microns, set to 0 to disable via merging.
merge_polygon_size = 0
```


**preprocess_gds** is no longer needed: layouts with cutouts (holes) or other self-intersecting polygon boundaries are now handled automatically. If an older model script still sets it to True, the GDSII reader ignores it and prints a note. Earlier versions needed it, otherwise meshing of layouts with holes failed with errors like “Exception: Curve loop is not closed”. 

**merge_polygon_size** applies to layers which are declared as _Type=”via”_ in the XML stackup file. 

When enabled with a non-zero value, the code will merge polygons on these layers with the given distance. This is how it works: in the GDSII reader, polygons on this layer will be oversized by half the given value, then all overlapping polygons on that layer will be merged, then undersized by half the given value. 

For via arrays that are oriented along the xy-axis, this will give the resulting bounding box if the maximum via spacing is no larger than the given value. 

Merging turns the gaps between the vias into solid via material, so the merged polygon contains more via metal than the real via array. By default, it still gets the full via conductivity from the XML stackup, which overestimates the conductivity of the via array: in the IHP stackup files, via conductivity is calculated from the resistance per via in the process specification, so it describes a single via, not a via array. With settings['fill_factor_correction'] = True (see [settings](#settings)), the conductivity of each merged via polygon is multiplied by its fill factor (original via area / merged polygon area).  

If the via arrays were already merged before, e.g. with gds_prepare_for_EM or setupEM's Simplify GDS, the original vias are not in the file. gds_prepare_for_EM 1.10.0 and newer stores the fill factor of each merged via polygon in the GDSII file, as a property with the value fill_factor=0.1770, and gds2palace 0.13.3 and newer uses it for the correction, with or without merge_polygon_size. Vias merged by an older gds_prepare_for_EM arrive as solid polygons with fill factor 1.0, and their conductivity is not corrected; gds2palace prints a note.  

#### Reading the layout: gds_reader.read_gds()

The model script reads the layout with `gds_reader.read_gds()`. It reads only the layer numbers in its layer list, so the port layers (`simulation_ports.portlayers`) and, for thermal models, the marker layers (`thermal_objects.layers`) must be added to that list first. A stackup layer with a `Datatype` in the XML stackup is read from that GDS datatype, whatever `purposelist` says (gds2palace 0.13.0 and newer); all other layers are read from the datatypes in `purposelist`, which can be left out for datatype 0. `read_gds()` prints a note when the layout has shapes on a stackup layer's number that are not read. Besides the layer list, the datatypes (`purposelist`, `[0]` for IHP drawing data), `metals_list` and `merge_polygon_size`, it has these optional parameters:  

| Parameter | Default | Meaning |
|---|---|---|
| `cellname` | `""` | Cell to read. Empty: the design cell, i.e. the top-level cell with the largest bounding box, never KLayout's `$$$CONTEXT_INFO$$$` (gds2palace 0.11.0 and newer; before, the first top-level cell). The hierarchy below the cell is flattened. |
| `gds_boundary_layers` | `[]` | Layers that set the xy size of dielectrics with a GDS boundary in the stackup. Pass `dielectrics_list.get_boundary_layers()`. |
| `mirror` | `False` | Mirror the layout about the y axis (x becomes -x). |
| `offset_x`, `offset_y` | `0` | Shift the layout, after mirroring. |
| `layernumber_offset` | `0` | Added to every layer number of this file, to read two layouts into one model without mixing their layers. |

`mirror`, the offsets and `layernumber_offset` are used to combine two chips in one model, e.g. a die flipped onto an interposer: see [`more_examples/chiplet_split_at_pillars`](../../more_examples/chiplet_split_at_pillars/README.md).  

### settings ###

settings for meshing and simulation control are implemented as a Python dictionary, which is passed to the simulation_setup.create_palace function. Some settings are required, other are optional with a meaningful default value.  

These settings are always required:  

**settings['margin']:** Oversize of dielectrics from bounding box of drawing in xy plane. Can be a single value (all sides) or a list of 4 values [margin_xmin, margin_xmax, margin_ymin, margin_ymax]. All values must be 0 or more. It is not added to a dielectric whose outline is drawn in the layout (`Boundary` in the stackup file).  
**settings['refined_cellsize']:** Target mesh size at polygon edges  
**settings['fstart']** and **settings['fstop']:** Start and stop frequency in Hz. They can be left out if the model has only discrete frequencies (fpoint or fdump, see below).  

These are usually set too, but have a default:  

**settings['unit']:** Unit of values in mesh, default 1E-6 (microns)  
**settings['fstep']:** Frequency step in Hz for output, not all of them need to be EM simulated due to adaptive frequency sweep. Default is 1/100 of the span from fstart to fstop.  

All other settings are optional, grouped here by what they control.  

#### Frequencies

Discrete frequencies can be used in addition to fstart/fstop and fstep, or instead of fstart/fstop and fstep:  

**settings['fpoint']:** Discrete frequency/frequencies, values enclosed in [ ]. Example: settings['fpoint']=[10e9, 15e9]  
**settings['fdump']:** Same as fpoint, but Palace is configured to write a field dump for Paraview at this frequency/these frequencies. Example: settings['fdump']=[10e9]  
**settings['adaptive_sweep']:** Enable adaptive frequency sweep, default is True  

#### Mesh size and accuracy

**settings['cells_per_wavelength']:** Calculated at highest frequency,value must be 10 or more, default is 10  
**settings['meshsize_max']:** Maximum mesh size limit, in addition to cells, default is 70  
**settings['refined_cellsize_override']:** Optional per-layer override of refined_cellsize,example: settings['refined_cellsize_override']=[['Metal3',10],['Metal2',2]]  
**settings['stacked_edge_refinement']:** Elmer thermal models only: mesh size at metal edges that several layers share on one line, where a coarse mesh can leave elements of zero volume. Default True (5 µm), a number sets the size in drawing units, False or 0 turns it off  
**settings['mesh_random_seed']:** Random seed of gmsh's 3D meshing (whole number, default 1). If meshing fails or leaves elements of zero volume, gds2palace meshes again with the next two seeds by itself. Set it only when gds2palace says so, after gmsh crashed during 3D meshing  
**settings['substrate_refinement']:** Extra mesh refinement into substrate, usually not required, default is False  
**settings['order']:** Order of basis function for FEM solver (order 2 is more accurate,order 1 is only for quick & dirty results). Default is 2  

#### Adaptive mesh refinement

**settings['adaptive_mesh_iterations']:** Iterations for adaptive mesh refinement, often not required when using fine initial mesh, default is 0  
**settings['adaptive_mesh_conformal']:** Use conformal AMR refinement instead of Palace's default nonconformal (hanging-node) refinement, default is False  
**settings['amr_tol']:** Target relative error for adaptive mesh refinement: refinement stops once the error estimate is below this value. Only used with adaptive_mesh_iterations > 0, default is 0.01  
**settings['amr_max_dof']:** Maximum number of unknowns for adaptive mesh refinement: refinement stops once the model reaches this size. Only used with adaptive_mesh_iterations > 0, default is 2e6  
**settings['save_adaptive_mesh']:** Save mesh file from adaptive iteration for possible re-use, default is False  

#### Linear solver (Palace)

**settings['complex_coarse_solve']:** Keep the default True. With False, Palace saves RAM, but some models don't converge at some frequencies and get wrong S-parameters there, which can't be predicted from the settings. Set it to False only if a model doesn't fit into memory, and then check the Palace output for `did NOT converge`  
**settings['solver_maxits']:** Iteration limit of Palace's linear solver per frequency. If it is reached, Palace logs `did NOT converge` and the S-parameters at that frequency are unreliable. Default is 400  
**settings['solver_tol']:** Relative residual tolerance of Palace's linear solver. Default is 1e-6, enough for most models. A smaller value such as 1e-8 makes the result more exact and the run longer: worth it for the small loss of short lines with a coarse skin-layer mesh, and when the Palace log says that the adaptive sweep did not reproduce the lowest frequency point (`still does not`). See the [FAQ](../FAQ.md#when-should-i-make-settingssolver_tol-smaller-than-its-default-1e-6)  

#### Simulation boundary

**settings['boundary']:** List with 6 values for boundary at xmin,xmax,ymin,ymax,zmin,zmax. Values can be ABC/PML, PEC or PMC, and PORTWALL on xmin, xmax, ymin or ymax for calibrated ports at the layout edge (see "Calibrated de-embedding at port walls"). Default: ['ABC','ABC','ABC','ABC','ABC','ABC']  
**settings['air_around']:** Air between the dielectrics and the simulation boundary: one value, or 6 values [xmin, xmax, ymin, ymax, zmin, zmax]. Default is the same as margin. 0 puts the boundary directly at the stack on that side, e.g. a backside ground plane as the boundary.  

#### Conductor modelling

**settings['conductor_model']:** The conductor model. Errors, run times and what they mean for typical designs: see "Choosing the conductor model" in chapter "Conductor loss modelling". Default is 'surface'

- `'surface'`: a surface impedance on all conductor faces, the conductors are hollow. The fastest model, and accurate for inductance, coupling, resonances, match and balance. Its loss is less accurate: the peak Q of coils on TopMetal1/TopMetal2 with 2-8 µm traces is 18-30 % too high, and thin layers with current on one face get up to twice their loss.
- `'hybrid'` (Palace only, experimental): hollow conductors too, but the surface impedance fits the local width of each trace. Thin layers and planes are meshed inside. Somewhat slower than `'surface'`, with a much better Q and loss: a good choice for coils, transformers and baluns while designing. Slower where thick metal is a ground plane, because that is meshed inside. Not for coplanar lines with a narrow gap.
- `'solve_inside'`: the conductors are meshed as volumes with their bulk conductivity. This gives the right loss at low frequency, where the skin depth is not small compared to the conductor cross section. At high frequency, the loss is a few percent too high at a 2 µm mesh. Use it for Q and loss while designing. Needs more RAM and simulation time than the surface model.
- `'solve_inside_skin'`: like `'solve_inside'`, plus thin layers along all faces of each conductor (top, bottom and side walls). The mesh then has thin cells next to the conductor surface, where the skin effect puts the current, while the cell size along the surface stays at `refined_cellsize`. Use it for final numbers of Q and loss.

There is nothing to set for the skin layers: gds2palace chooses their depths from each layer's conductivity at the highest simulation frequency, and the model script prints them. Layers that would gain little get none: vias, sheet and PEC layers, and layers thinner than 4 skin depths at the highest frequency (in SG13G2: Metal1-Metal5 below about 700 GHz, TopMetal1 below about 35 GHz, TopMetal2 below about 15 GHz). So in a low GHz simulation, `'solve_inside_skin'` builds the same model as `'solve_inside'`. Elmer thermal models always use solid conductor volumes, whatever this setting is.

Scripts from gds2palace before 0.9.0 use **settings['filled_metals']** instead. It still works: `True` is the same as `'solve_inside'`, `False` the same as `'surface'`, and the model script prints a note. If both settings are given with different meanings, the script stops with an error.

**settings['fill_factor_correction']:** Only with merge_polygon_size > 0, or for vias merged before that store their fill factor (gds_prepare_for_EM 1.10.0 and newer). Merging a via array fills the gaps between the vias with via material, which overstates the via conductance. True scales the conductivity of each merged via by its fill factor (via area / merged area), so it conducts like the original array. Applies to EM and thermal models. Default is False  

**settings['temperature']:** Temperature of the model in °C, for materials with temperature coefficients in the stackup (`TC1`, `TC2`, stackup format 4.0): their conductivity and sheet resistance are taken at this temperature. Outside the valid range given in the stackup, the log shows a warning. Without the setting, the values of the stackup are used as they are. EM models only  

#### Script control and output files

**settings['no_gui']:** Run script without showing gmsh user interface, useful for automated processing, default is False. On Linux without a display (no DISPLAY or WAYLAND_DISPLAY, e.g. over ssh or in a container), the gmsh user interface is always skipped.  
**settings['no_preview']:** don't show unmeshed geometry, immediately show meshed model, default is False  
**settings['preview_only']:** Only show the unmeshed geometry in gmsh, then stop without generating a mesh, default is False  
**settings['save_gmsh_unrolled']:** Also save gmsh geometry file without meshing, for later inspection, default is False  
**settings['config_suffix']:** Text appended to the names of the generated config.json and port_information.json files, e.g. '_fine' gives config_fine.json, default is '' (no suffix)  

#### Model data set by the script

The model script also passes the stackup and layout data in the settings dictionary. These are not options: the script sets them after reading the XML stackup and the GDSII file.  

**settings['materials_list'], settings['dielectrics_list'], settings['metals_list']:** Stackup data, as returned by stackup_reader.read_substrate()  
**settings['allpolygons']:** Layout polygons, as returned by gds_reader.read_gds()  
**settings['simulation_ports']:** Port definitions, created with simulation_setup.all_simulation_ports()  
**settings['sim_path']:** Output directory for the generated model files  
**settings['model_basename']:** Base name of the generated model files, e.g. the mesh file model_basename.msh  

### Port configuration ###

Similar to the IHP openEMS workflow, **ports are created based on polygons from the GDSII file** , located on special layers that are not part of the IHP layer table. Each port needs to use a different source layer in the GDSII file.  

The port mapping defines the port number and port impedance, and then maps the port geometry from the special GDSII input layer (usually 201 and above) to actual IHP technology layers. For the vertical ports shown here, we have from_layername and to_layername. For in-plane ports, we would have target_layername instead. Finally, the port direction is required to specify vertical ports or in-plane ports and their direction/polarity.  


```python
simulation_ports = simulation_setup.all_simulation_ports()
# instead of in-plane port specified with target_layername,
# we here use via port specified with from_layername and to_layername
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
    from_layername='Metal1', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=2, voltage=1, port_Z0=50, source_layernum=202,
    from_layername='Metal1', to_layername='TopMetal2', direction='z'))
```


For this Palace workflow, the voltage parameter is not supported yet by the Palace solver. Palace only supports opposite polarity by reversing the port direction. **But here in our workflow, we use this voltage parameter to specify if a port is active: ports with voltage=0 will not be excited.**  

It must be noted that Palace behaves differently from other FEM solvers: to get the full S- matrix, we need to run all port excitations, one after another. This only happens if all port voltages are not zero. Only then, the full S-parameter output file can be created.  

**ATTENTION** : If any port excitation is zero, that “zero voltage” port will not be excited and that row in the S-parameter file will be padded with zeros. For example, if we simulate an 8-port circuit and only excite port 1, the S-parameter output will have valid results for S11, S21, … S81 but all other values will be zero. This can be useful to quickly simulate one specific path in the model.  

To get the full S-parameter file, all ports must be defined with non-zero voltage, so that all port excitations are simulated, one after another.  

**PORT SHAPE IN GDSII** : The workflow creates lumped ports in Palace, which need to be 2D sheets. This means that for vertical ports (via ports), you should draw a zero-width box in GDSII (a line), resulting in one vertical 2D sheet. A long, narrow box counts as a line too (short side up to 10 % of the long side): the sheet is then created along the left edge (xmin) of that box if it is taller than wide, else along its bottom edge (ymin), not along its center line.  

**TUBE PORT: A VIA PORT DRAWN WITH AN AREA** : If the short side of the via port shape is more than 10 % of its long side, the port becomes a tube: the four side walls of the shape's bounding box, as one Palace multielement port with the given Z0. Use this where the port stands for a real conductor with a cross section, e.g. a copper pillar or a bump between two chips that are simulated as separate models: draw the outline of that conductor. The port current then flows on the outline, as it does on the conductor, where a single sheet would squeeze it into a strip. `combine_snp` doesn't remove the inductance of a tube port in the `_deembedded` file, because it belongs to the conductor that the port stands for. Tube ports are supported for Palace only, not for Elmer. Before gds2palace 0.12.0, such a shape gave a single sheet along one edge. A complete example, two stacked chips simulated as two models joined at their copper pillars, is in [more_examples/chiplet_split_at_pillars](../../more_examples/chiplet_split_at_pillars/).  

**SEVERAL SHAPES ON ONE PORT LAYER** : Each shape becomes one element of the same port, and the elements are in parallel (a Palace multielement lumped port; the port impedance stays the given Z0). This is useful for a terminal that is spread over several strips, e.g. the source fingers of a multi-finger transistor: draw one line per finger on the same port layer. Multielement ports are supported for Palace only, not for Elmer.  

**Separate ports are not combined**: the workflow doesn't merge several ports into one port of the output file, e.g. two single-ended ports into one differential port. All ports with non-zero voltage are simulated one after another, resulting in n-port S-parameters; combine them afterwards in the circuit simulator or with scikit-rf. A single terminal spread over several shapes is one port: draw the shapes on the same port layer (see above).  

**Port parasitics in results:** A lumped port is a small sheet with a physical size, so it adds a little capacitance and inductance to the result. Other 3D volume meshing EM tools behave the same for lumped ports. For ports at the layout edge, gds2palace removes them by calibration, see "Calibrated de-embedding at port walls" below. For other ports, `combine_snp` removes an estimated port inductance, calculated from the port's size.

### Calibrated de-embedding at port walls ###

#### Why a port needs calibration

A lumped port drives the line through a small sheet. Its field fringes around the sheet, so the port adds a capacitance to ground and a short piece of inductance. Both depend on the line and the stackup. A formula can only estimate them: for a via port in the de-embedding study, the estimated inductance was about 45 % too low.

A calibration measures the port instead. The same port drives short lines of known length, the standards. Two of them, of length L and 2 L, differ only by a piece of line, and comparing them leaves the port alone. This method is called double delay. It was invented by James C. Rautio to remove the box wall ports of planar EM solvers,[^rautio-1991] and described in full by James C. Rautio and Vladimir I. Okhmatovski, as a special case of an extended short-open calibration.[^rautio-okhmatovski-2005] gds2palace implements it as described there; the credit for the method goes to the authors. In the study, it removed the port 30 to 100 times better than the estimate.

[^rautio-1991]: J. C. Rautio, "A de-embedding algorithm for electromagnetics," International Journal of Microwave and Millimeter-Wave Computer-Aided Engineering, vol. 1, no. 3, pp. 282–287, July 1991.

[^rautio-okhmatovski-2005]: J. C. Rautio and V. I. Okhmatovski, "Unification of double-delay and SOC electromagnetic deembedding," IEEE Transactions on Microwave Theory and Techniques, vol. 53, no. 9, pp. 2892–2898, September 2005, <https://doi.org/10.1109/TMTT.2005.854250>. A step-by-step example is in `more_examples/calibrated_boxwall_ports`.

#### Port walls

gds2palace calibrates the ports on a port wall. A port wall is a box side set to `'PORTWALL'` in `settings['boundary']`: a PEC wall right at the layout edge, where the lines leave the layout. The PEC wall is the ports' ground.

```python
settings['boundary'] = ['PORTWALL', 'ABC', 'ABC', 'ABC', 'ABC', 'ABC']   # xmin is a port wall
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
    target_layername='TopMetal2', direction='x'))
```

A port wall has no dielectric oversize and no air, so the tool sets both to 0 on that side, whatever `settings['margin']` and `settings['air_around']` say there, and logs it. It also sets the direction of each port on the wall to point into the layout, so that both ports of a pair have the same polarity. Every port on a port wall must be excited (voltage 1), because the calibration needs the full S-matrix.

![Gap port at the port wall, side view](./images/portwall_sideview.png)

The port in side view, cut through a line. The line stops a small gap before the PEC wall, and the port is a sheet across that gap at the bottom of the line, so the PEC wall is the port's ground. Left: a strip over the SUBGND plate, which touches the wall. Right: a GSSG line on silicon without a plate; its ground strips run beside the line and touch the wall.

#### What to draw

1. Draw the line to the layout edge.
2. Draw the port polygon on the layout edge, over the end of the line. Its depth into the layout is the gap between the PEC wall and the line, and the tool cuts it out of the line. A zero-width line along the edge is fine too: the tool then cuts a gap of D/32 (D is defined below). The polygon's width doesn't matter, the port takes the line's width. One port per line: a polygon that also covers a ground strip or a second line is an error.
3. Ground metal must reach the layout edge next to the lines: ground strips beside them, or a ground plane under them. Without it, the model is not written. Over bare silicon, the return current has no fixed path near the wall, and the port's capacitance then grows with the length of the standards instead of settling.

![What to draw and what gds2palace makes of it, top view](./images/portwall_topview.png)

Top view at the port wall, as drawn (left) and as modelled (right). Top: a GSSG pair with port rectangles 1 µm deep and wider than the lines; the model keeps the 1 µm gap and makes each port as wide as its line. Bottom: a strip over the SUBGND plate, drawn to the edge with a zero-width port line along the edge; the tool cuts a gap of D/32. The x axis is stretched to show the gap.

All ports on one port wall are calibrated together, so the coupling between the two ports of a pair is removed too. The lines must cross the wall at a right angle and keep their cross-section for a while: the tool stops with an error when the cross-section changes within D/4 of the wall, unless the port wall is moved outward (`port_wall_extension`) far enough that the extended feed gives the standards those D/4 of straight line: then metal close to the layout edge, e.g. the outer turn of a coil, belongs to the device next to the reference plane and is accepted. That looks at the metal within D of the lines, the port's region; a pad frame or a slot in a ground plane farther away that ends or closes near the wall is only noted, since the standards extrude the cross-section at the wall there while the layout differs. A stacked line, e.g. TopMetal1 and TopMetal2 joined by a via array, is cut on all its layers, and the via array becomes a solid via bar in the standards.

A via port on a port wall, e.g. from a layout tool's export, can't stay a via port: its sheet would lie in the PEC wall. It is used as a gap port instead, when one end of the via port is the line at the port (one piece of metal about as wide as the port) and the other end is not (a ground plane, or no metal at all). The port then sits on the line's metal and points from ground to the line, like every wall port, and the log says so for each port, also when this reverses the via port's drawn polarity. If both ends or neither end is a line, the model is not written: draw an in-plane port on the line instead.

#### The standards

For each port wall, the tool writes two standards into the model's `_data` folder: the layout's cross-section at the wall, extruded to thru lines of length L and 2 L. They use the model's stackup, conductor model and mesh settings, because each mesh has its own small line error, and the calibration only removes it when model and standards share it. They are solved at the model's own frequencies: its sweep (adaptive or not) and its points; the model's field dump frequencies are solved as plain points, without dumps. So the calibration has the port and the line at every frequency of the model, without interpolation, and a line needs only a few samples of an adaptive sweep. The points between fstop/100 and fstop/20 are used for the line's inductance and capacitance only if they agree with the point at fstop/20; otherwise `combine_snp` prints a note and uses them for the resistance only. The model's lowest frequency is there for the feed line's resistance: a thin line's resistance stays at its DC value at low frequency, and a reference plane shift must remove that, not an extrapolated value. Both ends of a line have the same cross-section, so two such port walls share one pair of standards.

The length follows from the size of the cross-section at the cut:

**D = the span of the lines + 2 × the distance to the nearest ground metal**

That is w + 2h for a strip over a plate, and the inner ground-to-ground spacing for coplanar lines. The port's fringing field settles over a few D, so L = 4 D. Longer standards are worse, not better: L and 2 L are meshed separately, and their small difference in phase grows with length. So L is also kept below a fifth of the guided wavelength at the highest frequency, but not below 2 D. The log then gives the frequency up to which the calibration is fully valid. With L = 4 D, this limits D to about a twentieth of the guided wavelength, for lines with an effective index of about 2, like TopMetal2 lines on SG13G2, about 75 µm at 100 GHz. A cut where the ground is close to the lines, like a GSG pad feed, is always fine.

![How D is calculated](./images/portwall_D.png)

**Several lines on one port wall.** All ports on a wall are calibrated together, and the standards always carry the whole cross-section, so the coupling between the lines is removed in any case. D only sets the gap and the length of the standards, and for that only lines that are coupled count together: two neighbouring lines whose spacing is less than twice their distance to ground form one group, and D is that of the largest group. A differential pair is one group, as before. Lines far apart against their distance to ground, such as the resonator arms of a filter cut by a split region, each have their own D, so a wide cut no longer gets long standards and a low frequency limit. The log names the groups when there is more than one.

D in the cross-section at the port wall, as gds2palace calculates it. With a plate under the lines, the distance to ground is the height h above the plate: D = w + 2 h for one strip, the span of both lines + 2 h for a pair. With ground strips beside the lines, it is the gap to the ground strips, so D is the inner ground-to-ground spacing. gds2palace takes the nearest ground metal that reaches the wall, in any direction, and prints D in the log and in the setupEM Ports tab.

These rules come from a study with nine cross-sections from 14 µm to 2 mm, on chip and on a PCB: `test_data/port_deembedding_study`.

`run_sim` solves the standards before the model, and skips a standard whose result is still there for the same mesh and settings.

#### Results

`combine_snp` writes `<model>_deembedded.sNp` as before. Its first lines say what was done at each port, e.g. `!port 1: calibrated at port wall xmin, reference plane at the wall`, or `!port 3: estimated port inductance 2.1 pH` for a port inside the layout. The file `<model>_deembedding.json` next to it lists the port's elements, the line at each port wall (Z0, n_eff and loss per mm per mode), the frequency up to which the calibration is valid, and warnings.

Check the line: if its Z0 and n_eff are not what you expect for the line you drew, the calibration isn't right either. The script warns "calibration doubtful" when the port's capacitance is negative, the line's n_eff is outside the possible range, or the port loses more power than it stores.

#### Reference plane shift

`settings['reference_plane_shift'] = {'xmin': 60}` moves the reference plane 60 µm into the layout along the feed, using the line from the standards. The shift must stay within the part of the feed that has the wall's cross-section.

The shift is exact only if the feed is the standards' line, including how its ground is connected at the far end. In the standards, the ground strips reach a PEC wall at both ends, so a current can circulate through them. Ground strips that end open before the device make the feed a different line, by an amount that depends on the geometry. One example: in the de-embedding study's GSSG feed (TopMetal2 lines 10 µm wide and 10 µm apart, ground strips 40 µm wide at 10 µm), the feed's inductance per length was about 8 % higher than the standards' line.

#### Moving the port wall outward

A device close to the port wall sits in the port's fringe field, and the PEC wall mirrors its field. When the layout can't be cut further out, `settings['port_wall_extension'] = {'ymin': 'auto'}` moves the port wall outward instead: the feed is extended by the cross-section at the wall, the port moves to the new wall, and the reference plane is shifted back to the layout edge. The result is at the layout edge as before, but the device is further from the wall. `'auto'` extends until the device is at least D and half its own size away from the wall; a number extends by that length. A reference plane shift still counts from the layout edge.  

The extended feed is a copy of the cross-section at the wall, so it is exactly the standards' line where the return current flows the same way, e.g. in a plane under the lines. With ground strips beside the lines that end open before the device, the extended feed is not the standards' line, and the error grows with the length of the extension; how large it is depends on the geometry (see the example under "Reference plane shift"). The setupEM preview shades the extension, which is not in the drawing.  

#### Warnings and notes while the model is written

The port wall lines in the log end with `Note:` lines (good to know) and `WARNING:` lines (the result is less accurate unless you act).

Notes:

- **"the device is ... from the port wall, less than D = ... (a small error)"**: the device sits in the port's fringe field. Keep the device at least D away from the port wall, or move the port wall outward (above).
- **"the device is ... from the port wall, less than half its size (...): the wall mirrors it slightly"**: a PEC wall acts as a mirror for the device's field. Keep the device at least half its own size away from the wall, or move the port wall outward. The device's size is measured along the wall, without the ground metal that reaches the wall.
- **"standards shortened from 4 D = ... to ..., to stay short against the guided wavelength"**: D is large compared to the wavelength. Cut where the ground is closer to the lines.
- **"vias at the cut (...) are solid bars in the standards"**: the standards replace a via array at the cut by a solid via bar. This was not tested in the study.

Warnings:

- **"the calibration is valid up to about ... GHz (estimate); above, it is less accurate"** and **"D = ... is more than a tenth of the guided wavelength at the highest frequency"**: the port is too wide for the highest frequency. Cut where the ground is closer to the lines.
- **"port walls ... and ... are ... apart, less than 2 D"**: two opposite port walls are so close that the coupling between their ports is not removed.
- **"the standards' length ... is more than a fifth of the guided wavelength"** or **"... is less than 2 D"**: only with a `deembedding_length` set by hand, which is then outside the range of the automatic rule.

If the cross-section changes within D/4 of the wall (a line at an angle, a taper, other metal close to the wall), the model is not written: the standards need a straight section there.

#### Settings

**settings['boundary']:** `'PORTWALL'` on a side makes it a port wall (xmin, xmax, ymin or ymax).
**settings['reference_plane_shift']:** Dictionary with a distance per port wall, e.g. `{'xmin': 60}`, in drawing units, positive into the layout. Default: no shift
**settings['port_wall_extension']:** Dictionary per port wall, e.g. `{'ymin': 'auto'}`: `'auto'` or a length in drawing units by which the port wall is moved outward, the feed extended by the cross-section at the wall. Default: none  
**settings['wall_extension']:** Dictionary per side that is not a port wall, e.g. `{'xmax': 2000}`: a length in drawing units by which the layout's cross-section at that edge (the metal layers that reach it) is continued outward. For the pieces of a split region, where another piece has a port wall with an extension on that side. Default: none  
**settings['deembedding_length']:** The length L of the shorter standard, in drawing units. Default: 4 D, shortened to a fifth of the guided wavelength at the highest frequency, at least 2 D
**settings['deembedding']:** `'none'` writes no de-embedded file. Default: calibrated at port walls, estimated port inductance at the other ports

Limits: coupling between different ports on different walls is not removed. Port walls are for Palace; Elmer doesn't support them yet.

### Filenames and flow control ###

If you want to have additional control over the names of files and directories that are created by the workflow, have a look at this section at the beginning of the simulation model file: 


```python
# get path for this simulation file
script_path = utilities.get_script_path(__file__)

# use script filename as model basename
model_basename = utilities.get_basename(__file__)

# set and create directory for simulation output
sim_path = utilities.create_sim_path (script_path,model_basename)
print('Simulation data directory: ', sim_path)

# change path to models script path
modelDir = os.path.dirname(os.path.abspath(__file__))
os.chdir(modelDir)
```


For example, if you want the customize the model name, to reflect settings used for meshing, you can define these values as variables and append that to the model_basename variable. 


```python
mesh  = 5  # define here, so that we can add this information to output filenames
order = 3  # define here, so that we can add this information to output filenames

XML_filename = "SG13G2_nosub.xml"          # stackup

# preprocess GDSII for safe handling of cutouts/holes?
preprocess_gds = False

# merge via polygons with distance less than .. microns, set to 0 to disable via merging.
merge_polygon_size = 0

# get path for this simulation file
script_path = utilities.get_script_path(__file__)

# use script filename as model basename, with parameters for suffix
model_basename = utilities.get_basename(__file__) + '_mesh' + str(mesh) + '_order' + str(order)

# set and create directory for simulation output
sim_path = utilities.create_sim_path (script_path,model_basename)
print('Simulation data directory: ', sim_path)

# change path to models script path
modelDir = os.path.dirname(os.path.abspath(__file__))
os.chdir(modelDir)

# ======================== simulation settings ================================

settings = {}

settings['unit']   = 1e-6  # geometry is in microns
settings['margin'] = 50    # distance in microns from GDSII geometry boundary to simulation boundary

settings['fstart']  = 0e9
settings['fstop']   = 100e9
settings['fstep']   = 2.5e9

settings['refined_cellsize'] = mesh  # mesh cell size in conductor region
settings['cells_per_wavelength'] = 10   # how many mesh cells per wavelength, must be 10 or more

settings['meshsize_max'] = 70  # microns, override cells_per_wavelength
settings['adaptive_mesh_iterations'] = 0
settings['order'] = order
```


If you want the script to create the Palace files without showing the mesh in gmsh 3D viewer, this is also possible. 

You can use the optional **settings['no_gui']** and either set this to _True_ (always run without graphical user interface) or you can check for an optional command line parameter passed to the simulation model script. 


```python
settings['no_gui'] = ('nogui' in sys.argv)  # check if nogui specified on command line
```


In this case, running the model as 

```
python mymodel.py
```

would run with 3D mesh viewer, or running the model as 

```
python mymodel.py nogui
```

would run without the 3D viewer. Maybe this gives some idea what customization is possible. 

## Examples 

This chapter gives examples on configuration settings, especially mesh control, and their results. 

### Single microstrip line 

The first testcase for meshing is a microstrip line with TopMetal2 over Metal1 ground. Width is 15 µm to achieve 50 Ohm line impedance, length is 880µm.  
This model is simulated with mesh configurations that vary 2 mesh parameters:  
- **'refined_cellsize'** defines the mesh resolution along the conductor edges 
- **'order** ' defines the order of basis functions, i.e. the degrees of freedom for field variation within one cell 

By default, we want to simulate with an order=2, which is a good trade-off between accuracy and speed. However, in this simple example, we will check how these two values can be configured for accurate results, and what this does to simulation time. 

**The basic idea is this:** if we have a higher order of basis functions, the fields can be modelled more accurately within each mesh cell, so we need less mesh cells ? larger value of refined_cellsize. 

If we use first order basis functions, we need higher mesh density to accurately model the field distribution.  
Mesh on conductors at **'refined_cellsize'** = 5: 


![Mesh on the conductors with refined_cellsize = 5](./images/gds2palace_workflow_userguide.pdf-0019-11.png)


Mesh on conductors at **'refined_cellsize'** = 2:  


![Mesh on the conductors with refined_cellsize = 2](./images/gds2palace_workflow_userguide.pdf-0020-00.png)


These two mesh densities are now simulated with different order of basis function.  


![Microstrip line: S11 for different mesh size and basis function order](./images/gds2palace_workflow_userguide.pdf-0020-02.png)


The clear outlier in this return loss plot is the pink curve, simulated with mesh order = 1 at 2µm refined cellsize. This result is different from the other curves obtained with higher mesh order. Our default simulation would be the blue curve, obtained with refined_cellsize = 2µm and order = 2.  
Going to a larger value of refined_cellsize = 5µm (less mesh density at the edges) at order = 2 gives slightly different results, shown by the red curve.  

If we combine the larger refined_cellsize = 5µm with higher order = 3, to give each cell more degrees of freedom, we get similar results as our baseline (default) simulation: the green and blue curve are visually identical for S11. For S21 transmission, we get a similar result: these two are almost identical.  


![Microstrip line: S21 magnitude for different mesh size and basis function order](./images/gds2palace_workflow_userguide.pdf-0021-00.png)


For phase of S21 we also have similar results: the order = 1 result is a clear outlier, but all other results are very close.  


![Microstrip line: S21 phase for different mesh size and basis function order](./images/gds2palace_workflow_userguide.pdf-0021-02.png)


Conclusion: refined_cellsize=2 at order=2 is a good starting point, and for this example we don’t need to go any further. Decreasing the mesh resolution to refined_cellsize=5 at order=2 is possible if we can accept some small change in results.  Let’s look at simulation times for these 4 different meshing approaches:  

**Simulation time total, Degrees of freedom (from log)**  
refined_cellsize=2, order=2: 733s, DOF 1640126  
refined_cellsize=2, order=1: 64s, DOF 321999  
refined_cellsize=5, order=2: 282s, DOF 699658  
refined_cellsize=5, order=3: 1967s, DOF 1982661  



All simulations were done using adaptive frequency sweep and required 10 discrete frequencies to be EM simulated. Total time in the table also includes interpolation to the specified sweep range.  It can be seen that refined_cellsize=2, order=2 is the best choice for accurate data, we get results that are visually identical to refined_cellsize=5, order=3 at less simulation time (733 s total vs. 1967 s total).  

In the next chapter, we will go from that baseline setting, and investigate the use of adaptive mesh refinement.  

### Balun 140-170 GHz 

This testcase is a balun from the phase shifter project by Rupok Das, published for the OPDK July 2025 tapeout:  

- <https://github.com/IHP-GmbH/TO_July2025/tree/main/FMD_QNC_D_Band_Phase_Shifter> 


![Balun 140-170 GHz: layout](./images/gds2palace_workflow_userguide.pdf-0023-03.png)



![Balun 140-170 GHz: layout with port numbers](./images/gds2palace_workflow_userguide.pdf-0023-04.png)


Line width is 7µm with TopMetal2 over Metal3 ground, gap width is 2µm. 


![Balun 140-170 GHz: model geometry in gmsh](./images/gds2palace_workflow_userguide.pdf-0023-06.png)


The critical dimension in this design is the 2µm wide gap between the coupler traces, the solver needs to model the field distribution in that gap with sufficient accuracy. 


![Balun 140-170 GHz: mesh on the conductor surfaces](./images/gds2palace_workflow_userguide.pdf-0024-01.png)



![Balun 140-170 GHz: mesh of the SiO2 volume](./images/gds2palace_workflow_userguide.pdf-0024-02.png)


We will first look at results from refined_cellsize=5 and refined_cellsize=2, both with order=2, over the frequency band 100 to 200 GHz, with all 3 port excitations simulated for full S- parameter data. 


![Balun: S11 for refined_cellsize = 5 and 2](./images/gds2palace_workflow_userguide.pdf-0025-01.png)



![Balun: S21 and S31 for refined_cellsize = 5 and 2](./images/gds2palace_workflow_userguide.pdf-0025-02.png)


There is quite a difference in S11 and S21,S31 results, and we can assume that the finer mesh gives more accurate results … but how far are we off from convergence? We could now simulate with an ever smaller refined_meshsize = 1, or we can use adaptive mesh refinement now. This will run the simulation starting with an initial mesh size, and then refine the mesh in the most relevant regions.  

By default, adaptive mesh refinement in Palace uses data from all simulation frequencies and all port excitations, which means a significant increase in overall simulation time because a full simulation is used during mesh refinement. The excerpt below shows settings from the Palace configuration file for an adaptive sweep with maximum of 2 adaptive mesh refinements, with up to 2 million degrees of freedom.  


```json
"Model": {
    "Mesh": "palace_balun_mesh5_AMR.msh",
    "L0": 1e-06,
    "Refinement": {
        "UniformLevels": 0,
        "Tol": 0.01,
        "MaxIts": 2,
        "MaxSize": 2000000.0,
        "Nonconformal": true,
        "UpdateFraction": 0.7,
        "SaveAdaptMesh": false
    }
},
"Solver": {
    "Driven": {
        "Samples": [
            {
                "Type": "Linear",
                "MinFreq": 100.0,
                "MaxFreq": 200.0,
                "FreqStep": 1.0,
                "SaveStep": 0
            }
        ],
        "AdaptiveTol": 0.02
    },
```


Note for experts: We could decide to create an adaptive mesh refinement at one target frequency, or a few selected target frequencies, and then store that refined mesh for the final full frequency sweep. This is the approach chosen by many commercial FEM solvers, where the user needs to decide what frequencies are used for AMR.  

However, that is not implemented in this gds2gmsh workflow. The present implementation of adaptive mesh refinement in gds2gmsh workflow does each refinement step at all frequencies and for all port excitations, to provide a safe and reliable mesh refinement. In this case, the refined mesh exists in memory only and is not stored to disk.  

Below is the result from an adaptive mesh refinement with 2 refinement steps, based on an initial mesh with refined_cellsize=5. This result is very close to the results obtained with a (fixed) mesh created from refined_cellsize=2, so both models come to similar results from different (initial) mesh.  


![Balun: S11 with adaptive mesh refinement, compared to the fixed meshes](./images/gds2palace_workflow_userguide.pdf-0026-05.png)



![Balun: S21 and S31 with adaptive mesh refinement, compared to the fixed meshes](./images/gds2palace_workflow_userguide.pdf-0027-00.png)


Here is the overview of simulation times and mesh size for full sweep over all 3 port excitations: 

**Simulation time total, Degrees of freedom (from log)**  
refined_cellsize=2: 580s (13 freq), DOF 836878  
refined_cellsize=5: 218s (13 freq), DOF 353056  
refined_cellsize=5 + AMR 2x: 1132s (13 freq), DOF 353056, 402138,710236   

We could now spend more time to double check result with an adaptive mesh refinement starting from an initial mesh that is even finer, and to save time, that could be done at one or few frequencies only. Below is the result for 3 selected frequencies with 2 mesh refinements starting from 2µm:  


![Balun: S21 and S31 with adaptive mesh refinement from the finer initial mesh, at selected frequencies](./images/gds2palace_workflow_userguide.pdf-0027-04.png)



![Balun: S11 with adaptive mesh refinement from the finer initial mesh, at selected frequencies](./images/gds2palace_workflow_userguide.pdf-0028-00.png)


This gives an idea where a converged result would be located in frequency, at approximately 150 GHz resonance instead of 145 GHz calculated with coarser mesh. Here is the overview of simulation times and mesh size for 3 frequencies (not full sweep!) over all 3 port excitations: 

**Simulation time total, Degrees of freedom (from log)**  
refined_cellsize=2 + AMR 2x: 1346s (3 freq), DOF 804166, 961866, 1742956  


## Conductor loss modelling 

gds2palace has four conductor models, chosen with `settings['conductor_model']`:

- `'surface'`, the default: the conductors are hollow bodies with a surface impedance on all faces. Like many RF FEM solvers, this model doesn't mesh the inside of the conductors, which at high frequency would need sub-micron cells near the surface for the skin effect. It is the fastest model.
- `'hybrid'`: hollow bodies too, but with a surface impedance that fits the local width of each trace. Thin layers and planes are meshed inside.
- `'solve_inside'`: the conductors are meshed as volumes with their bulk conductivity.
- `'solve_inside_skin'`: volumes, plus thin layers along all faces for the skin effect.

The surface model has two errors in the conductor loss: one at low frequency, described first, and one at high frequency, described in "Accuracy at high frequency". The other models avoid both. "Choosing the conductor model" below sums up the errors and run times of all models.


![Metals modelled as hollow bodies with surface impedance Zs on all sides](./images/gds2palace_workflow_userguide.pdf-0029-02.png)


The surface impedance can be calculated easily when physical metal dimensions are much larger than skin depth. However, at low frequency and in the transition between skin effect regime and low frequency, we also need to consider conductor dimensions.  

### Limits of conductor loss calculation 

With the surface model, gds2palace creates the faces of each conductor and defines them as a conductor sheet with conductivity and thickness in the Palace config.json file. Thickness in this case is the value defined for that metal in the XML stackup file, e.g. 3µm thickness for TopMetal2.  

The code in Palace does not know anything about the aspect ratio of the conductor, and uses a surface impedance calculation that is accurate for wide sheets, where we have a conductor that is much wider than the conductor height. Summing up the surface impedance mapped to top and bottom side of a thin sheet, the resulting impedance would be accurate down to DC where it is limited by physical conductor cross section, as long as both faces carry the same current. A thin layer with current on one face only, such as a ground plane under a line, gets up to twice its loss, see "Accuracy at high frequency".  

However, in our RFIC use case, we might have conductor aspect ratio that reaches almost square shape, and we need to account for side wall currents, not only for closely spaced coupled lines.  

Mapping the surface impedance (as calculated internally by Palace from conductor thickness) onto all surfaces, i.e. side walls as well as top and bottom, will lead to an overestimate of available conductor cross section at low frequency:  

The Palace calculation [^palace-zs] of Zs is exact when applied to top and bottom side only, with the same current on both. If we apply this value to all sides, the extreme case at DC will over-estimate the conductor cross section by factor (width+thickness)/width.  


![Surface impedance for a thin sheet (left) and a conductor with near-square cross section (right)](./images/gds2palace_workflow_userguide.pdf-0029-10.png)


[^palace-zs]: <https://github.com/awslabs/palace/blob/main/palace/models/surfaceconductivityoperator.cpp> 

The other models of `settings['conductor_model']` (`'hybrid'`, `'solve_inside'`, `'solve_inside_skin'`) do not have this error, see "Choosing the conductor model" below.

### Accuracy at high frequency

At high frequency, the current flows in a thin layer at the surface of a conductor. This is the skin effect. In TopMetal2, the skin depth is about 0.9 µm at 10 GHz and 0.3 µm at 100 GHz, much less than the 3 µm metal thickness. The conductor models of `settings['conductor_model']` handle the skin effect in different ways, and each has its own error. This section explains these errors, so that you can choose the right model for your design.

#### Surface impedance (`'surface'`, the default)

The surface model does not mesh the inside of a conductor. Instead, each face gets a surface impedance that describes the skin effect. This impedance is exact for a wide, flat sheet. Real conductors are not wide sheets, and this causes two errors.

**Too little loss in thick conductors.** At the edges and corners of a trace, the current crowds into the corners. A surface impedance per face cannot describe this. So the loss of TopMetal1 and TopMetal2 traces is too low, not only at low frequency (see "Limits of conductor loss calculation"), but also at mm-wave frequencies. For TopMetal2 lines, the resistance is still about 10-20 % too low at 50-150 GHz. For coils with 2-8 µm traces on the top metals, the peak Q is about 20-30 % too high, and below the peak even more. Coils with wider traces were not tested. Their error is probably smaller, because the side walls and edges carry a smaller part of the current.

**Too much loss in thin layers with current on one face.** A ground plane under a line carries its current only on the face toward the line. The same is true for the plates of a MIM capacitor. The surface model assumes that both faces of a conductor share the current. The face that carries all the current then gets twice the real sheet resistance. This matters for layers thinner than about two skin depths: in SG13G2, Metal1-Metal5 and the MIM plates up to 150 GHz. The loss of such a layer can double. For the line example `palace_line_viaport.py` below, the line resistance is 20-40 % too high, and the 880 µm line shows up to 0.08 dB too much insertion loss. The subsection "Palace's External option" explains the details.

The two errors have opposite signs. On a given structure, they can add up or cancel. So a surface model result does not tell you whether the loss is too high or too low.

#### Surface impedance by trace width (`'hybrid'`)

`'hybrid'` keeps the main advantage of the surface model: the inside of a thick conductor is not meshed. It corrects both errors, each in its own way.

`'hybrid'` is new in gds2palace 0.18.0 and **experimental**. It was checked on the structures of the conductor model study (`more_examples/conductor_models`): lines, coils, transformers and baluns. Its rules and limits may still change with more experience, and the default stays `'surface'`. Check a result that matters against `'solve_inside_skin'`.

**Thick traces.** The surface impedance is not that of a flat sheet, but that of a trace with this width and thickness. All four faces together then have the resistance of the real trace: at low frequency that of its cross section, at high frequency with the current crowding at the edges. The values come from a table that was calculated in 2D for one single trace. The table is written in ratios (width to thickness, thickness to skin depth), so it is valid for every non-magnetic metal and every thickness, not only for the SG13G2 stackup. gds2palace finds the width from the layout, at every place: a pad and the trace that leaves it get different impedances. The model script prints the widths.

![How the hybrid model treats thick traces, thin layers and planes](./images/hybrid_conductor_model.png)

**Thin layers.** In a ground plane under a line, the current is on one face, and in a MIM capacitor it goes through the plate. No surface impedance of a hollow conductor can describe this. So layers thinner than 2.5 skin depths at the highest simulation frequency are meshed inside, as with `'solve_inside'`. They have few cells across their thickness, so this costs little.

**Thick planes.** A thick layer can also be a plane with its current on one face, e.g. TopMetal1 as the ground of a TopMetal2 line. gds2palace looks for metal that is more than three times wider than its distance to other metal above or below it, and runs along that metal. Such a layer is meshed inside with skin layers, as with `'solve_inside_skin'`. The model script says which layer and why. This is the part of `'hybrid'` that costs: where most of the thick metal is planes, mesh and run time are close to those of `'solve_inside_skin'`.

**What it does not see.** The impedance is that of a single trace, without neighbours. Where current is pulled to one side by metal next to it on the same layer, the loss is too low: for a coplanar line with a 3 µm gap in the conductor model study, by up to 19 % at low frequency. The turns of the coils in the conductor model study, 2-5 µm apart, were fine. For coplanar lines with a narrow gap, use `'solve_inside_skin'`. The model script prints a note when it finds a trace with much wider metal close beside it (at least 3 times wider, closer than the width of the trace), and when it finds metal just below the limit for a plane (2 to 3 times wider than the distance), which stays hollow with a less accurate loss.

**Range.** The table covers widths up to 500 times the thickness, so it also fits thick copper on a board (35 µm: up to 17 mm wide). It ends at 100 skin depths: a layer that is thicker than that at the highest simulation frequency (35 µm copper above 36 GHz) is meshed inside with skin layers, and the model script says so. The metal is taken as smooth: the extra loss of rough copper is not included, as with the other conductor models.

`'hybrid'` needs Palace 0.18 or newer. Elmer has no such boundary condition: the model script stops with an error.

#### Conductors meshed as volumes (`'solve_inside'`)

With `'solve_inside'`, gds2palace meshes the conductors as volumes with their bulk conductivity. The solver then computes the current inside the metal, including the current crowding at edges and corners. At low frequency, this model is exact.

At high frequency, the mesh must resolve the skin effect. What matters is the cell size normal to the conductor surface. With a 2 µm mesh, the 3 µm thick TopMetal2 gets about two cells through its thickness. The second order elements follow the current decay into the metal quite well, but they leave some current too deep in the metal. The loss is then a few percent too high, up to about 10 % at 100 GHz. A finer mesh reduces this error. But it also refines the mesh along the whole conductor surface, which makes the model much larger.

#### Volumes with skin layers (`'solve_inside_skin'`)

`'solve_inside_skin'` adds thin layers along all faces of the conductors. The mesh cells in these layers are thin normal to the surface, where the current changes fast. Along the surface, they keep the normal cell size. This is the same idea as a skin depth based mesh operation in HFSS.

The depths of the skin layers follow from the skin depth at the highest simulation frequency. You don't need to set them. Thin layers like Metal1-Metal5 get no skin layers: they would gain little, but their very thin skin layers would cost much solver time.

For a single-turn TopMetal2 inductor up to 100 GHz, skin layers with a 2 µm mesh came within about 1 % of a fully converged model, in a ninth of its run time. Without skin layers, the 2 µm mesh gave a Q about 8 % too low. The surface model gave a Q about 22 % too high.

![Single-turn inductor: differential resistance of the conductor models, relative to 'solve_inside' at a 0.125 µm mesh](./images/skin_layers_inductor_R.png)

The line example `palace_line_viaport.py` is a 15 µm wide TopMetal2 line over a Metal1 ground plane. Its line resistance, from two line lengths, is compared here with a 2D calculation. With skin layers, the model is within a few percent of the 2D result up to 100 GHz. The surface model is 20-40 % too high, because of the thin Metal1 ground plane.

In S21, the 880 µm example line has an insertion loss of 0.1-0.5 dB between 1 and 100 GHz. Compared with the most accurate run, the surface model adds up to 0.08 dB to that, and `'solve_inside'` up to 0.03 dB. With skin layers, the difference is below 0.01 dB.

![palace_line_viaport.py: line resistance of the conductor models, relative to a 2D calculation](./images/skin_layers_viaport_line_R.png)

#### Choosing the conductor model

For most designs, the choice is simple:

| purpose | `settings['conductor_model']` |
|---|---|
| resonance frequencies, inductance, coupling, match and balance | `'surface'`, the fastest |
| Q and insertion loss during design | `'hybrid'`, a few percent pessimistic at a 2 µm mesh |
| Q and insertion loss, final numbers | `'solve_inside_skin'` |
| loss of coplanar lines with a narrow gap | `'solve_inside_skin'` |
| Q and loss with Elmer | `'solve_inside'` or `'solve_inside_skin'` |

The table below sums up the four models. The errors are for a 2 µm mesh, compared with `'solve_inside_skin'` at 1 µm. They come from step 4 of the mesh convergence studies in `more_examples/mesh_convergence`, with five SG13G2 structures. The errors of `'hybrid'` and the run times of the coils and baluns are from the conductor model study in `more_examples/conductor_models`, which ran all models on one machine, one run at a time. On straight lines, the volume models cost less: 1.0-1.1x and 1.4-2.0x.

| | `'surface'` (default) | `'hybrid'` | `'solve_inside'` | `'solve_inside_skin'` |
|---|---|---|---|---|
| Model | surface impedance on all conductor faces | surface impedance by trace width, thin layers and planes as volumes | conductors meshed as volumes | volumes with thin layers along the faces for the skin effect |
| In HFSS | impedance boundary (Solve Inside off) | – | Solve Inside | Solve Inside with a skin depth based mesh operation |
| Before gds2palace 0.9.0 | `filled_metals = False` | not available | `filled_metals = True` | not available |
| Peak Q of coils on TopMetal1/2 | 18-30 % too high | 1-3 % too low | 4-8 % too low | 2-3 % too low |
| Insertion loss (baluns) | 0.02-0.15 dB too low | 0.07-0.09 dB too high | 0.03-0.15 dB too high | up to 0.05 dB too high |
| Unknowns at the same mesh | 1x | up to 1.1x | about 1.2x | 1.75-2.5x |
| Run time at the same mesh | 1x | 0.6-1.6x (more with thick ground planes) | 1.15-1.9x | 1.8-4.2x |

The Q errors are for the peak Q of coils with 2-8 µm traces. Below the peak, the surface model is even more optimistic: 24-37 % at half the peak frequency. Coils with wider traces were not tested. Their error is probably smaller, because the side walls and edges carry a smaller part of the current.

What the errors mean for typical designs, with the same mesh and reference (without `'hybrid'`, which is newer than these runs). For the line, the line resistance R' is compared with the 2D calculation, and the attenuation in dB/mm with the most accurate run (skin layers also in the Metal1 ground plane).

| Design | Figure of merit | `surface` | `solve_inside` | `solve_inside_skin` |
|---|---|---|---|---|
| LC VCO tank, coil on TopMetal1/TopMetal2 with 2-8 µm traces | coil Q at its peak; phase noise ~ 1/Q² where the coil sets the tank Q | Q +18…+30 %: phase noise 1.4-2.3 dB too optimistic | Q -4…-8 %: phase noise 0.35-0.7 dB pessimistic | Q -2…-3 % |
| LNA input match, baluns, matching networks | insertion loss, adds 1:1 to the noise figure of an LNA | 0.02-0.14 dB too optimistic | 0.03-0.15 dB pessimistic | up to 0.05 dB pessimistic |
| MIM capacitor in a tank or matching network | series resistance, capacitor Q | series R about 2x (`palace_rfcmim.py`, 10 MHz: 1.88 instead of 0.87 Ω), capacitor Q about half | right | right |
| TopMetal2 line over a Metal1 ground plane (`palace_line_viaport.py`) | attenuation (dB/mm), line resistance R' | up to 0.09 dB/mm too lossy (+9…+39 %); R' +21…+41 % | up to 0.03 dB/mm too lossy (+8 %); R' up to +11 % | within 0.01 dB/mm (+1 %); R' -0.5…+6.4 % |
| any structure | inductance, coupling, SRF, match, amplitude and phase balance | all models within about 1 % of each other | | |

Some notes on these numbers:

- **Loss errors in dB hide the relative error.** 0.05 dB on a balun with 1.2 dB insertion loss is 4 % of its loss. At a PA output, 0.1 dB is 2.3 % of the output power.
- **The reference is a converged simulation, not a measurement.** Compared with a measurement, the stackup matters as much as the conductor model. In the L6n2 inductor study (`more_examples/measured_vs_simulated/more_accurate_models_L6n2_v3`), a volume model with the planar stackup had a Q 8 % below the measured one. With the conformal passivation over TopMetal2, it came within 3-5 % in Q and within 2 % in SRF.
- **Sweeping far beyond your band is fine.** The skin layers are sized for the highest frequency. On a 30 GHz transformer, skin layers sized for 200 GHz changed Q by only 1 %.
- **Skin layers don't replace a fine enough mesh.** The cell size must not exceed the smallest gap or trace width, for every conductor model. With traces 2 µm apart, `'solve_inside_skin'` at a 4-5 µm mesh was worse than `'solve_inside'` at 2 µm.

#### Palace's External option

This subsection explains why the surface model doubles the loss of thin layers with current on one face.

Palace's `Conductivity` boundary uses the surface impedance Zs = (γ/σ)·coth(γh/2) for a conductor of thickness h. At DC, this is 2/(σh), twice the sheet resistance of the layer. This is meant for a conductor with two faces in the mesh. A thin sheet inside the model is an example: Palace splits it into two faces, each face gets this Zs, and the two faces in parallel give the right sheet resistance 1/(σh).

The option `"External": true` doubles h. Then Zs tends to 1/(σh), the full sheet resistance on one face. This is meant for a conductor with only one face in the mesh, such as a metal wall that forms the outer boundary of the model.

gds2palace models each conductor as a hollow body with all its faces in the mesh, and does not set `External`, except for a conductor at the simulation boundary (see below). This is exact when both faces carry the same current, for example a Metal1 line at low frequency. It makes no difference for conductors much thicker than the skin depth: with or without `External`, Zs is then nearly the same. For a ground plane with current on one face, it doubles the loss.

Setting `External` by hand on a ground plane would fix that case. But it would halve the loss of conductors that carry current on both faces, and gds2palace puts all faces of a conductor in one group. So no setting of the surface model is right for all conductors. Meshing the thin layers as volumes is the better fix: a thin layer is only one or two cells thick, so this costs little, and the current in it is then right. `'hybrid'` and the volume models `'solve_inside'` and `'solve_inside_skin'` do this.

#### Conductors at the simulation boundary

With `margin` and `air_around` both 0 on a side, a conductor can reach the simulation boundary. In the `'surface'` model the conductor is hollow, so its face on the boundary has no mesh on either side. gds2palace leaves this face out of the model. What this means for the loss depends on which face it is.

**A side wall or end face (x and y sides).** The top and bottom faces remain and share the current as before, so Zs stays the same. For a line 5 µm wide and 0.49 µm thick along the boundary, R at low frequency is 4 % below `'solve_inside'`. A line away from the boundary is 8 % below it, because it has one more side wall.

**A top or bottom face (z sides).** One main face is left, and it carries all the current. gds2palace sets `External` on this conductor. For a thin ground plane as the outer wall of the model, the loss is then about 15 % too high, compared with about 2 times too high without `External`.

**A sheet resistor.** Rs is the sheet resistance itself, for one face or two, so `External` plays no role. With a `PMC` boundary, the resistance is correct when an edge of the sheet is on the boundary, and when the sheet lies in the top or bottom boundary plane. With a `PEC` boundary, a sheet that ends on the boundary is a correct resistor to that wall. An absorbing boundary is different, see below.

**An absorbing boundary right at a conductor changes the result, in every conductor model.** At low frequency it acts as a resistive sheet between the conductor and its surroundings. Keep some air between a conductor and an absorbing boundary, unless you have checked that this doesn't matter for your structure.

## Dielectric loss modelling 

### Silicon substrate

The silicon below the oxide is not an insulator. In the XML stackup files it is a material with `Type="Semiconductor"` and a conductivity: in the latest SG13G2 files 2 S/m for the substrate and 5 S/m for the EPI layer on top of it, both with a permittivity of 11.9. gds2palace passes this conductivity to Palace, see "Mapping of Volumes and Surfaces to Palace materials" in the Appendix.

The silicon adds loss wherever the fields of a structure reach into it. The electric field drives a current through the conducting silicon, and the changing magnetic field of a coil induces eddy currents in it. A ground plane between the structure and the silicon, e.g. on Metal1 or the SUBGND sheet, keeps the fields out of the silicon. The line below has such a ground plane, so its models leave the substrate out.

### The line measurement

The 15 µm wide TopMetal2 line over a Metal1 ground plane (`palace_line_viaport.py`, `palace_line_noGDS.py`) was measured by IHP in 2014 with two lengths, 880 µm and 2580 µm, up to 110 GHz. The GSG pads were de-embedded from the measurement, which leaves some ripple in the data.

The simulations use `conductor_model = 'solve_inside_skin'`, the most accurate conductor model (see "Choosing the conductor model"), with `refined_cellsize` 2 and `order` 2, and the stackup `SG13G2_nosub.xml` of the examples. The models have ideal via ports at the line ends, where the measurement has pads.

![S21 of the 880 µm and 2580 µm lines, measured and simulated](./images/dielectric_loss_line_S21.png)

Pads and ports affect both lengths in the same way. The difference between the two lengths is 1700 µm of line, and its loss is the loss of the line itself. It follows from the transfer matrices of both lengths, as in a multiline calibration, for the measurement and for the simulation alike. The figure below shows this attenuation per mm. It compares the line without pads and ports, so it is the better comparison.

![Attenuation of the line from the 880 µm and 2580 µm lines, measured and simulated](./images/dielectric_loss_line_alpha.png)

### Lossless SiO2

In the supplied XML stackup files, SiO2 is lossless. With this stackup, the simulated attenuation agrees with the measurement from 3 to 10 GHz, within about 5 %. Below 3 GHz, the measured attenuation is higher, by up to 0.03 dB/mm (17 % at 1 GHz). There, all loss is conductor loss, so the metal of the measured wafer may differ in thickness or conductivity from the stackup; this measurement can't tell. Above 10 GHz, the measured loss grows faster with frequency. At 20 GHz, the simulation is 14 % low, at 100 GHz 30 % (0.55 instead of 0.78 dB/mm).

The surface model (`'surface'`, dotted) seems to agree better between 20 and 40 GHz. This is an error cancellation. The surface model doubles the loss of the thin Metal1 ground plane (see "Accuracy at high frequency"), and in this range the extra loss happens to replace the missing loss. Earlier editions of this guide used the surface model and found agreement up to 40 GHz.

A loss that grows faster with frequency than the conductor loss points to dielectric loss. With the skin effect, conductor loss grows about with the square root of frequency. The loss of a dielectric with a constant loss tangent grows in proportion to frequency.

### SiO2 with a loss tangent

The loss tangent of the SiO2 in this process is not known. A paper by IHP authors on the SG25H technologies found values around 0.01:  
_Korndörfer F, F Sischka Optimization of the Substrate Parameters for EM-simulators MOSAK/ESSDERC/ESSCIRC Workshop (Munich) 14 Sep., 2007_  
- <https://www.mos-ak.org/munich_2007/posters/P05_MOS-AK_Korndoerfer.pdf> 

With a loss tangent of 0.01 in all SiO2 layers, the simulation closes about 60 % of the gap. With 0.015, it agrees with the measured attenuation within about 5 % from 20 to 80 GHz. Between 80 and 100 GHz, the measured attenuation stays flat for a while, and the simulation is up to 12 % above it; at 100-110 GHz, it is within about 10 % again. In S21, 0.015 follows the 2580 µm line up to 40 GHz. Above, both measured lines have more loss, the 880 µm line most; S21 includes the pads and their de-embedding.

### Conclusion regarding dielectric losses 

Some dielectric loss seems to be real: a loss tangent of about 0.015 in SiO2 explains most of the measured line loss from 20 to 110 GHz. This value is fitted to one line on one wafer, measured in 2014. It is not a process value, and the measurement can't tell dielectric loss from other losses that grow with frequency. So the supplied XML stackup files stay lossless.

To see how much dielectric loss matters for your design, set `DielectricLossTangent` of the SiO2 material in a copy of the XML stackup file, e.g. to 0.015, and compare the result with the lossless one. Palace uses the loss tangent; the Elmer EM output leaves it out, with a warning.

## Advanced topics 

### Adaptive mesh refinement at selected frequencies only 

By default, adaptive mesh refinement in Palace uses data from all simulation frequencies and all port excitations, which means a significant increase in overall simulation time because a full simulation is used during mesh refinement. To do a two-step approach where the adaptive mesh refinement used only a limited set of frequencies, you could run the gds2palace workflow with those frequencies only, and change the config.json file to **store the resulting mesh data to disk** , by setting SaveAdaptMesh to true.  


```json
"Model": {
    "Mesh": "palace_balun_mesh2_AMR.msh",
    "L0": 1e-06,
    "Refinement": {
        "UniformLevels": 0,
        "Tol": 0.01,
        "MaxIts": 2,
        "MaxSize": 2000000.0,
        "Nonconformal": true,
        "UpdateFraction": 0.7,
        "SaveAdaptMesh": false
    }
},
```


Adaptive frequency sweep would be **disabled** by removing the "AdaptiveTol" line in the frequency block. 

After running Palace with this config file, you will find a refined mesh file in the output folder. Note that the final mesh refinement result is **not** located in the “iteration_nn” folder, the results of adaptive sweep can be found one level above (!) in the parent folder.  You would then create another config.json file with the full frequency range and adaptive frequency sweep enabled, with the Mesh setting pointing to that adaptive mesh file created by the AMR before.  

### Using wave ports instead of lumped ports not supported 

This gds2palace workflow creates lumped ports. The Palace solver also supports wave ports, but they are not implemented here: in Palace 0.18, two wave ports can't share one face, which a differential pair needs, and the line's mode index changes with frequency on silicon. To remove the port parasitics, use calibrated ports at a port wall instead, see "Calibrated de-embedding at port walls". 

## Using S-Parameter output, model extraction 

S-Parameters are an accurate wideband description of the simulation results, but can be difficult to use in time domain circuits simulators. In this chapter, we will look at some possible solutions. 

### Lumped circuit model extraction 

For a limited range of devices, we can use straightforward calculation of the equivalent lumped circuit model. Such a calculation is available here, based on simple narrowband calculation: 

<https://github.com/VolkerMuehlhaus/lumpedmodel>  

Currently, these devices are supported:  
- Untapped inductors (2-port)  
- MIM capacitor (2-port)  
- Transmission line model (RLGC, 2-port data)  

These tools are provided as Python scripts. The user needs to specify a target frequency, the fit result is then plotted along with the input data to show the quality of the model fit. For sure, there are other extraction tools available elsewhere that might cover more use cases.  

### Mathematical “black box” vector fit 

Another approach is to do vector fitting of arbitrary n-port data. One possible implementation is available here, using the vector fit in scikit-rf library: 
<https://github.com/VolkerMuehlhaus/lumpedmodel/tree/main/vector_fit> 


![Vector fit of S-parameter data](./images/gds2palace_workflow_userguide.pdf-0041-14.png)


## Using gds2palace with Elmer FEM for EM simulation

[Elmer FEM](https://www.elmerfem.org/) is an open-source multiphysics FEM solver. In addition to the AWS Palace output described so far in this guide, gds2palace can create input files for Elmer's electromagnetic (`VectorHelmholtz`) solver, producing S-parameters from the same layout, stackup and port model already used for Palace.

### Installing Elmer FEM

Elmer FEM is not distributed with gds2palace and must be installed separately, see <https://www.elmerfem.org/>. gds2palace needs to find two Elmer command-line tools: `ElmerGrid` (mesh conversion) and `ElmerSolver` (the solver itself).

- **Windows:** set the environment variable `ELMER_HOME` to your Elmer install directory. gds2palace looks for `%ELMER_HOME%\bin\ElmerGrid.exe`.
- **Linux/macOS:** make sure `ElmerGrid` and `ElmerSolver` are available on your `PATH`.

If you use `settings['ELMER_MPI_THREADS']` to run Elmer across multiple processes, you also need an MPI implementation installed (see "External tools (not Python modules)" above) — on Windows this is Microsoft MPI, providing the `mpiexec`/`mpirun` launcher the generated `run_elmer` script uses.

Before the first Elmer model on a machine, check the Elmer installation (gds2palace 0.13.2 and newer):

```
python -m gds2palace.scripts.check_elmer
```

The check solves a small thermal model and a small EM model that ship with gds2palace. It finds ElmerGrid and ElmerSolver the same way as gds2palace does, and compares the results with stored values. It also tells whether your Elmer build has the MUMPS solver, which Elmer EM models need (see the notes on `settings['iterative']` below). For thermal models only, add `--thermal-only`. In setupEM (0.21.1 and newer), **Simulator > Check Solver Installation** runs this check when Elmer is the selected solver; setupThermal has **Tools > Check Elmer Installation**.

### From a Palace model to an Elmer model

An Elmer EM model uses the same **GDSII layout**, **XML stackup file**, **settings dictionary** and **port definitions** already described in chapter "Simulation model file in detail". The only change needed at the end of the model script is which output function is called:

```python
# Palace output
config_name, data_dir = simulation_setup.create_palace (excite_ports, settings)
utilities.create_run_script(sim_path)
```

becomes

```python
# Elmer FEM output
config_name, data_dir = simulation_setup.create_elmer (excite_ports, settings)
utilities.create_elmer_run_script(sim_path, settings)
```

Everything else in the model script — `gds_filename`, `XML_filename`, `settings['unit']`, `settings['margin']`, `settings['refined_cellsize']`, and port definitions via `simulation_setup.all_simulation_ports()` / `simulation_setup.simulation_port(...)` — stays exactly the same as for a Palace model.

**Important difference in how ports are excited:** Palace runs one solver pass per active port excitation (controlled by each port's `voltage` and the `excite_ports` list) to build up the full S-matrix, and ports with `voltage=0` are skipped to save simulation time. Elmer's EM solver instead uses a *constraint modes* ("scanning") analysis that solves for **all** ports defined in the model in a single run. This means:

- Every port you define in `simulation_ports` appears in the resulting Elmer S-matrix, regardless of its `voltage` setting.
- There is no equivalent to the Palace "excite only port 1" trick to save time — with Elmer, you get the full n-port S-matrix or nothing.
- Depending on port count and mesh size, a full n-port Elmer run can be faster or slower than n separate Palace excitation runs; this depends on the specific model.

### Frequency sweep

`settings['fstart']`, `settings['fstop']`, `settings['fstep']`, `settings['fpoint']` and `settings['fdump']` are read the same way as for Palace and written to a plain frequency list (`frequencies.dat`) for Elmer. Note that Palace's adaptive frequency sweep interpolation (`settings['adaptive_sweep']`) has no Elmer equivalent — Elmer solves at every frequency you list, so simulation time scales directly with the number of frequency points.

### Mesh order and solver method

```python
settings['order'] = 2          # 1 = linear, 2 = quadratic (recommended), default 2
settings['iterative'] = False  # True = iterative linear solver, False = direct solver (default)
```

- `settings['order']` selects the basis function order, same setting as used for Palace. Elmer supports order 1 (linear) and order 2 (quadratic); order 3 runs as order 2, with a warning.
- `settings['iterative']` selects between Elmer's direct solver (MUMPS, default, robust for small/medium models) and an iterative solver, which can be more memory-efficient for large models. Both use MUMPS, which the Elmer Windows build doesn't have: on Windows, `ElmerSolver` stops with "MUMPS solver has not been installed". Run Elmer EM models with an Elmer build that has MUMPS, e.g. on Linux or in WSL.
- `settings['ELMER_MPI_THREADS']` (optional) enables MPI-parallel solving: gds2palace partitions the mesh with `ElmerGrid` for the given number of MPI processes, and the generated `run_elmer` script (see below) uses `mpirun` to start `ElmerSolver` (`mpiexec` on Windows).

```python
settings['ELMER_MPI_THREADS'] = 8   # partition mesh and solve using 8 MPI processes
```

### Boundary conditions and current limitations

`settings['boundary']` (the six-sided outer simulation boundary, values ABC/PML/PEC/PMC) is read the same way as for Palace, including PMC. An absorbing boundary is of first order in Elmer and of second order in Palace.

A few other Palace features are not yet available in the Elmer EM flow:

- The **dielectric loss tangent** (`DielectricLossTangent`) is left out, with a warning, so the dielectrics are lossless.
- The conductor model **`'hybrid'`** is Palace only.
- **Multielement ports** (several shapes on one port layer), **tube ports** (a via port shape with area) and **port walls** are Palace only.
- The **surface conductor model** (the default) gets the impedance of a thick conductor in Elmer, without the metal thickness. Use `'solve_inside'` when the conductor loss matters.
- **FEM order 3** runs as order 2, with a warning.

All differences are listed in [EM model limitations with Elmer FEM output](../EM_model_limitations_Elmer.md).

### Running the Elmer EM simulation and getting S-parameters

`utilities.create_elmer_run_script(sim_path, settings)` writes a `run_elmer` script into the model output directory, next to the generated Elmer input files (`physics.sif`, `case.sif`, `frequencies.dat`, `mesh/`, `ELMERSOLVER_STARTINFO`):

```bash
#!/bin/bash
ElmerSolver
combine_snp
```

or, if `settings['ELMER_MPI_THREADS']` is set to more than 1:

```bash
#!/bin/bash
mpirun -np 8 ElmerSolver case.sif
combine_snp
```

Run it from the model output directory:

```
cd <model>_data
./run_elmer
```

On Windows, gds2palace writes `run_elmer.bat` instead, with `mpiexec -n 8 ElmerSolver case.sif` for MPI (MS-MPI has `mpiexec`, not `mpirun`). Run it as `run_elmer.bat` in the model output directory.

`ElmerSolver` finds `case.sif` automatically via `ELMERSOLVER_STARTINFO`. The same `combine_snp` postprocessing script already used for Palace results also recognizes Elmer's `scalar_results` output and converts it to Touchstone (`.sNp`) format, so downstream use of Elmer S-parameters is identical to Palace results.


## Using gds2palace with Elmer FEM for thermal simulation

In addition to EM simulation, gds2palace can generate input for Elmer's steady-state Heat Equation solver, producing a 3D temperature field from user-defined heat sources and constant-temperature boundaries. This shares the same GDSII + XML stackup pipeline as the EM flows, but does not use frequencies or ports.

Elmer FEM must be installed as described above (`ElmerGrid` and `ElmerSolver` on `PATH`, or `ELMER_HOME` set on Windows).

A complete, extensively documented worked example (model script, stackup XML, and GDSII layout) is available at [`more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md`](../../more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md) — this chapter summarizes the key points. Whole chips (meshing, coarse device models, dies in an assembly) are described in [`doc/thermal_whole_chip_models.md`](../thermal_whole_chip_models.md).

### Stackup XML: thermal material properties

For a thermal run, every `<Material>` needs a thermal conductivity. Only steady-state conductivity is evaluated so far; electrical parameters (used for S-parameter simulation) are not needed for a thermal-only model, though the same stackup file can be reused for both EM and thermal simulation.

```xml
<Material Name="TopMetal2" Type="Conductor" Conductivity="30300000.0"
          Density="2700" ThermalConductivity="237" Color="ff8000"/>
```

- `Density` (kg/m³) is written through to Elmer but not used by the steady-state solver.
- `ThermalConductivity` is a single value in W/(m·K), for materials whose conductivity doesn't change meaningfully with temperature.
- `ThermalConductivityTable` points to a `<Table>` instead, for temperature-dependent conductivity (e.g. silicon substrate):

```xml
<Material Name="HighResSubstrate" Type="Semiconductor" Conductivity="0.025"
          ThermalConductivityTable="SiliconThermalCond" Density="2329"/>
...
<Tables>
  <Table Name="SiliconThermalCond">
    <Point Temperature="280" Value="163.00"/>
    <Point Temperature="290" Value="155.20"/>
  </Table>
</Tables>
```

The point temperatures of this table are in kelvin. With `<Table TemperatureUnit="C">` (stackup format 4.0, gds2palace 0.18.0) they are in °C; a table without `TemperatureUnit` is always in kelvin.

- `ThermalConductivity.xy` and `ThermalConductivity.z` give one value for the lateral directions (x and y) and one for the vertical direction (z), for materials that conduct heat better along the wafer than through it, e.g. a laminate (gds2palace 0.13.0 and newer). `ThermalConductivityTable.xy` and `.z` do the same with tables. The plain `ThermalConductivity` stays the value for all directions and is used for a direction without its own value. Elmer gets them as a diagonal tensor, `Heat Conductivity(3)`.

```xml
<Material Name="Laminate" Type="Dielectric"
          ThermalConductivity.xy="1.0" ThermalConductivity.z="0.3"/>
```

gds2palace writes this straight through as an Elmer temperature-dependent material table — no manual `.sif` editing needed. See chapter "Extended XML stackup format" in the Appendix and [`XML_stackup_format.md`](../XML_stackup_format/XML_stackup_format.md) for the full attribute reference.

### Heat sources and constant-temperature boundaries

Instead of ports, a thermal model declares where heat enters and leaves through `thermal_objects`, using ordinary marker polygons drawn on dedicated GDSII layers:

```python
thermal_objects = simulation_setup.all_thermal_objects()
thermal_objects.add_heatsource(simulation_setup.heatsource(
    power=0.65, source_layernum=201, target_layername='TFR'))
thermal_objects.add_consttemp(simulation_setup.constanttemp(
    temp=298, source_layernum=202, target_layername='BACKSIDEGND'))
```

- `source_layernum` is a GDSII layer number you draw purely as an xy footprint marker; it does not set a z-position. Each heat source and each boundary needs its own layer number, also where two of them have the same outline (e.g. a boundary on top and one at the back of the chip): a layer used twice stops the model setup with a message.
- `target_layername` is the name of an existing `<Layer>` from the stackup XML — its z-range becomes the 3D volume the source/boundary is applied to.
- `heatsource(power, ...)` dissipates `power` Watts as a volumetric heat source over that volume. In the example above, 0.65 W is applied to the `TFR` resistor layer via marker layer 201. If the marker layer has several polygons, `power` is the total for all of them, not the power per polygon.
- `constanttemp(temp, ...)` fixes that volume's temperature (Kelvin), acting as a heat sink/reference boundary. In the example above, layer 202 pins the `BACKSIDEGND` layer to 298 K (25 °C), a typical backside heatsink boundary.

The marker layers must be in the layer list that `read_gds()` reads, like port layers in an EM model: add `layernumbers.extend(thermal_objects.layers)` before calling `read_gds()`, or the marker polygons are not read.

The target layer for a heat source must be a volume (`Zmax` larger than `Zmin`). In the latest IHP stackups, use `HEAT_TRANSISTOR` for transistors and `HEAT_RESISTOR` for resistors as targets: see "Thermal-only layers" in [`XML_stackup/latest/IHP/README.md`](../../XML_stackup/latest/IHP/README.md). The target layer for a constant-temperature boundary is usually a zero-thickness sheet layer (`Zmax = Zmin`) — if it has finite thickness instead, two boundaries are created, one at each face.

The reserved material `PEC` has no thermal properties. In a thermal model, PEC sheets are ignored (as a target of a constant-temperature boundary, they only give its z position), and PEC volumes get the thermal conductivity of copper.

### Model script settings

```python
settings['unit']              = 1e-6   # geometry is in microns
settings['margin']            = 100    # air margin around the layout, in microns
settings['refined_cellsize']  = 5      # extra-fine mesh near heat sources
settings['meshsize_max']      = 100    # coarsest mesh size, in microns
settings['elmer_thermal']     = True   # selects the thermal flow instead of EM/Palace
settings['thermal_objects']   = thermal_objects
```

`settings['no_gui'] = True` skips the interactive gmsh mesh preview, useful for unattended/batch runs. Then create the model:

```python
config_name, data_dir = simulation_setup.create_elmer_thermal (settings)
```

Note there is no `excite_ports` argument here — a thermal run has no ports.

The thermal solve is iterative by default (BiCGStabl with an ILU3 preconditioner). If Elmer stops with `Too many iterations were needed`, set `settings['iterative'] = False` for the direct solver (UMFPACK); both give the same temperatures. This is the opposite default to Elmer EM models, where `iterative` is `False`. Why the thermal matrix is hard to solve: see "Optional: linear solver" in [`Elmer_Thermal_Workflow.md`](../../more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md).

### Running ElmerSolver and viewing results

The example script creates its output with `utilities.create_sim_path(..., dirname='elmer_model')`, so it goes to `elmer_model/<model>_data/` next to the script. That folder contains the gmsh mesh, the Elmer-native `mesh/` folder (from `ElmerGrid`), `case.sif` (materials, body/volume definitions, the heat source as a volumetric Body Force, and the constant-temperature Boundary Condition), and `ELMERSOLVER_STARTINFO`. It's worth a quick look at `case.sif` before solving, especially the first time you use a new stackup — it's plain text and easy to sanity-check.

```
cd elmer_model/<model>_data
ElmerSolver
```

Results appear in the same directory:

- `thermal_results_t0001.vtu` — full 3D temperature field, open in ParaView.
- `thermal_results.dat` — quick min/max temperature summary (plain text).
- `thermal_heatflow.dat` — the heat flow through each constant-temperature boundary, in W; Elmer writes heat that leaves the model as a negative number (gds2palace 0.13.0 and newer).

If `settings['ELMER_MPI_THREADS']` is set to more than 1, gds2palace also partitions the mesh for you; run `ElmerSolver_mpi` with your MPI launcher of choice instead of the single-threaded `ElmerSolver`. The `.vtu` result is then one file per process, tied together by `thermal_results_t0001.pvtu`; the `.dat` files are summed over the processes.

`python -m gds2palace.scripts.thermal_summary <path>` prints the min/max temperature and a table of the heat flow per boundary, with its share of the input power. The heat flow adds up to the input power on any mesh (it comes from the residual of the FEM equations), so it shows where the heat goes, not whether the mesh is fine enough.

**settings['heat_flux_output']:** also write the heat flux (W/m²) and the temperature gradient (K/m) to the result file, for viewing in ParaView. Default is False. See "Heat flux and temperature gradient" in [`Elmer_Thermal_Workflow.md`](../../more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md).


### Using setupThermal instead of writing Python code

[setupThermal](https://github.com/VolkerMuehlhaus/setupEM) is a desktop GUI (part of the `setupEM` project) that drives this same flow without writing a Python model script by hand: pick the layout/stackup files, add heat sources and constant-temperature boundaries in a table (GDSII source layer, target stackup layer name, and power in W or temperature in K), then generate and run the model, or launch `ElmerSolver` directly from the app with output streamed to an on-screen log. The **Model** tab shows the generated Python code, so you can inspect or export it if you'd rather take over from there manually.


## Appendix 

### Understanding volumes and surfaces created from GDSII 

The workflow creates different types of geometry: volumes and surfaces. This depends on the mapping in the XML stackup file. 

**Geometries from GDSII layers** are defined in the “Layers” section of the XML file : 
- Type=”conductor” is used for all regular metal layers. With the default `conductor_model = 'surface'`, they are represented in the mesh by **“Surface”** objects on all boundaries (top, bottom, side walls). In other words, these metals are represented by hollow shells and not by solid volumes. With `'solve_inside'` or `'solve_inside_skin'`, they are **“Volume”** objects instead, and with `'hybrid'` only the thin layers and those with a plane, see "Conductor loss modelling".  
- Type=”sheet” is used for metal layers that have no physical height in the model, they are represented as one flat **“Surface** ” only. A sheet uses a Resistor material or the reserved material `PEC`, see "Mapping of Volumes and Surfaces to Palace materials".  
- Type=”via” is used for via layers, these are represented in the mesh by **“Volume”** objects.  

**Important: Conductor layers must never be stacked directly, they must be separated by a via layer!** 

Extract from an XML stackup file, showing layer mappings with conductor, via and sheet types. It uses absolute z positions, as the legacy files do; the latest files position layers relative to each other (see "Extended XML stackup format"). The ground layers SUBGND and BACKSIDEGND are sheets of the reserved material `PEC`, as in the latest files: 


```xml
  </Dielectrics>
  <Layers>
    <Substrate Offset="183.75"/>
    <Layer Name="Activ" Type="conductor" Zmin="0.0000" Zmax="0.4000" Material="Activ" Layer="1"/>
    <Layer Name="Metal1" Type="conductor" Zmin="1.0400" Zmax="1.4600" Material="Metal1" Layer="8"/>
    <Layer Name="Metal2" Type="conductor" Zmin="2.0000" Zmax="2.4900" Material="Metal2" Layer="10"/>
    <Layer Name="Metal3" Type="conductor" Zmin="3.0300" Zmax="3.5200" Material="Metal3" Layer="30"/>
    <Layer Name="Metal4" Type="conductor" Zmin="4.0600" Zmax="4.5500" Material="Metal4" Layer="50"/>
    <Layer Name="Metal5" Type="conductor" Zmin="5.0900" Zmax="5.5800" Material="Metal5" Layer="67"/>
    <Layer Name="TopMetal1" Type="conductor" Zmin="6.4303" Zmax="8.4303" Material="TopMetal1" Layer="126"/>
    <Layer Name="TopMetal2" Type="conductor" Zmin="11.2303" Zmax="14.2303" Material="TopMetal2" Layer="134"/>
    <Layer Name="TopVia2" Type="via" Zmin="8.4303" Zmax="11.2303" Material="TopVia2" Layer="133"/>
    <Layer Name="TopVia1" Type="via" Zmin="5.5800" Zmax="6.4303" Material="TopVia1" Layer="125"/>
    <Layer Name="Via4" Type="via" Zmin="4.5500" Zmax="5.0900" Material="Via4" Layer="66"/>
    <Layer Name="Via3" Type="via" Zmin="3.5200" Zmax="4.0600" Material="Via3" Layer="49"/>
    <Layer Name="Via2" Type="via" Zmin="2.4900" Zmax="3.0300" Material="Via2" Layer="29"/>
    <Layer Name="Via1" Type="via" Zmin="1.4600" Zmax="2.0000" Material="Via1" Layer="19"/>
    <Layer Name="Cont" Type="via" Zmin="0.4000" Zmax="1.0400" Material="Cont" Layer="6"/>
    <Layer Name="SUBGND" Type="sheet" Zmin="0" Zmax="0" Material="PEC" Layer="250"/>
    <Layer Name="BACKSIDEGND" Type="sheet" Zmin="-183.75" Zmax="-183.75" Material="PEC" Layer="251"/>
    <Layer Name="MIM" Type="conductor" Zmin="5.6043" Zmax="5.7540" Material="MIM" Layer="36"/>
    <Layer Name="Vmim" Type="via" Zmin="5.7540" Zmax="6.4303" Material="Vmim" Layer="129"/>
    <Layer Name="LBE" Type="dielectric" Zmin="-183.75" Zmax="0" Material="Air" Layer="157"/>
  </Layers>
</ELayers>
</Stackup>
```


Resulting mesh with surface and volume objects: 


![Resulting mesh with surface and volume objects](./images/gds2palace_workflow_userguide.pdf-0043-00.png)


**Dielectrics:** There are additional materials in the stackup that are not drawn in the GDSII file, such as substrate or oxide or passivation. These are created as **“Volume”** objects in the mesh.  
Dielectrics are defined in the <Dielectrics> section of the XML file, and usually cover the entire drawing area (bounding box of GDSII drawing) plus an additional “margin” that is defined in the simulation model code.  


```xml
</Materials>
<ELayers LengthUnit="um">
  <Dielectrics>
    <Dielectric Name="AIR" Material="AIR" Thickness="200.0000"/>
    <Dielectric Name="Passive" Material="Passive" Thickness="0.4000"/>
    <Dielectric Name="SiO2" Material="SiO2" Thickness="15.7303"/>
    <Dielectric Name="EPI" Material="EPI" Thickness="3.7500"/>
    <Dielectric Name="Substrate" Material="Substrate" Thickness="180.0000"/>
  </Dielectrics>
  <Layers>
    <Substrate Offset="183.75"/>
    <Layer Name="Activ" Type="conductor" Zmin="0.0000" Zmax="0.4000" Material="Activ" Layer="1"/>
    ...
```


As an option, the size of these dielectric layers can be defined by an optional parameter **Boundary** which sets the size of the dielectric from the bounding box of that layer in the GDSII file. The dielectric is then exactly as large as this outline: `settings['margin']` is not added.  


```xml
</Materials>
<ELayers LengthUnit="um">
  <Dielectrics>
    <Dielectric Name="iAIR" Material="AIR" Thickness="50.0000" Boundary="1039"/>
    <Dielectric Name="iSubstrate" Material="Substrate" Thickness="80.0000" Boundary="1039"/>
    <Dielectric Name="iSiO2" Material="SiO2" Thickness="12.27" Boundary="1039"/>
    <Dielectric Name="iPassive" Material="Passive" Thickness="0.4000" Boundary="1039"/>
    <Dielectric Name="Underfill" Material="Underfill" Thickness="46.2" Boundary="1039"/>
    <Dielectric Name="Passive" Material="Passive" Thickness="0.4000" Boundary="39"/>
    <Dielectric Name="SiO2" Material="SiO2" Thickness="15.7303" Boundary="39"/>
    <Dielectric Name="EPI" Material="EPI" Thickness="3.7500" Boundary="39"/>
    <Dielectric Name="Substrate" Material="Substrate" Thickness="180.0000" Boundary="39"/>
    <Dielectric Name="AIR" Material="AIR" Thickness="50.0000" Boundary="39"/>
  </Dielectrics>
  <Layers>
    <Substrate Offset="233.75"/>
    <Layer Name="Activ" Type="conductor" Zmin="0.0000" Zmax="0.4000" Material="Activ" Layer="1"/>
    ...
```


### Overlapping volumes: Priority

The model is built from volumes: the dielectric boxes from the `<Dielectrics>` section and the
shapes drawn on the GDSII layers. Two volumes can overlap, e.g. a mold compound box around a
die, or a via drawn into its landing pad. Each point of an overlap can have only one material.
`Priority` on a `<Dielectric>` or `<Layer>` decides which (gds2palace 0.13.0 and newer, stackup
`schemaVersion="3.2"`): the volume with the higher Priority keeps the overlap, and the overlap
is cut out of the other one. Priority is a whole number, negative values are allowed, and
without it a volume has Priority 0.

Priority compares volumes in two groups only: dielectrics (the `<Dielectric>`s and the drawn
dielectric layers, `Type="dielectric"`) among themselves, and metals (conductor and via layers)
among themselves. A metal always wins over a dielectric. At equal Priority, the order from
before Priority existed decides, so a stackup without Priority gives the same model as before:

| Overlap | Winner at equal Priority |
|---|---|
| a conductor or via and any dielectric | the conductor or via (always) |
| a drawn dielectric layer and a `<Dielectric>` | the drawn dielectric layer |
| a conductor and a via | the conductor |
| two `<Dielectric>`s | none: the model setup stops with an error that names both |

So you need Priority in two cases: when two `<Dielectric>`s overlap, and when this order gives
the wrong material for your structure. The figures below are cross-sections through the models
gds2palace builds; the left panel shows the volumes as written, the others the model.

**a. A die in mold compound.** The mold is one box over the whole package, the die a smaller box
inside it. With `Priority="-1"` on the mold, the die keeps its full volume and the mold fills the
space around and above it. No cut-out is computed by hand. Without the Priority, the model setup
stops, because two `<Dielectric>`s overlap with the same Priority. The complete stackup is
[`05_priority_and_directional_k_schemaVersion3.2.xml`](../../more_examples/XML_stackup_format_examples/05_priority_and_directional_k_schemaVersion3.2.xml),
with the layout `layout/05_die_in_mold.gds` in the same folder.

```xml
<Dielectric Name="Mold" Material="Mold" Zmin="0" Zmax="=mold_thickness" Boundary="301" Priority="-1"/>
<Dielectric Name="Die" Material="Silicon" Zmin="0" Zmax="=die_thickness" Boundary="302"/>
```

![A die in mold compound: the mold has Priority -1, the die keeps the overlap](./images/priority_a_mold.png)

**b. Copper pillars in underfill.** The underfill fills the gap between die and interposer, the
pillars are a conductor layer in the same z range. A metal always wins over a dielectric, so the
pillars cut through the underfill. No Priority is needed.

![Copper pillars in underfill: the metal wins without a Priority](./images/priority_b_pillars.png)

**c. An air cavity in the substrate.** A local backside etch is a drawn dielectric layer with
material `AIR` inside the substrate `<Dielectric>`. A drawn dielectric layer wins at equal
Priority, so the cavity replaces the substrate where it is drawn. No Priority is needed. The
right panel shows what the rule means: with `Priority="-1"` on the cavity, the substrate keeps
the overlap and the cavity is gone.

![An air cavity in the substrate: the drawn layer wins at equal Priority](./images/priority_c_cavity.png)

**d. An underfill fillet drawn larger than the die.** Here the built-in order is wrong. The
underfill is a drawn dielectric layer from the interposer up to the fillet height, wider than
the die, and the die starts inside that z range. At equal Priority the underfill replaces the
bottom of the die. With `Priority="-1"` on the underfill, the die stays complete, and the
underfill fills only the gap below it and the fillet around it.

```xml
<Layer Name="Underfill" Type="dielectric" Material="Underfill" Layer="160" Zmin="100" Zmax="200" Priority="-1"/>
```

![An underfill fillet drawn larger than the die: Priority -1 on the underfill keeps the die complete](./images/priority_d_fillet.png)

**e. A via drawn into its landing pad.** At equal Priority the pad fills the overlap, which is
right when the via ends at the pad. If the via material should reach its full height, e.g. a
tungsten plug in an aluminium pad in a thermal model, give the via `Priority="1"`. This matters
where both are volumes: in thermal models, and in EM models with `conductor_model`
`'solve_inside'` or `'solve_inside_skin'`.

```xml
<Layer Name="Via" Type="via" Material="Tungsten" Layer="31" Zmin="5" Zmax="12" Priority="1"/>
```

![A via drawn into its landing pad: Priority 1 on the via gives it the overlap](./images/priority_e_via.png)

**What Priority can't do.** A dielectric never wins over a metal, whatever its Priority. Two
conductor layers that touch or overlap still stop an EM model: put a via layer between them.
A sheet (`Zmin` equal to `Zmax`) is not a volume, so Priority has no effect on it.

The model setup prints a line for each overlap of `<Dielectric>`s and who keeps it. A dielectric
completely inside one with a higher Priority is left out of the model. The full rules are in
"Priority: overlapping volumes" in [`XML_stackup_format.md`](../XML_stackup_format/XML_stackup_format.md).
In setupEM's Stackup Editor, Priority is a column on the Dielectric Stack and Layers tabs.

### Mapping of Volumes and Surfaces to Palace materials 

Palace offers a wide range of options to assign material properties to volumes and surfaces. Our workflow creates that mapping in the Palace control file (config.json), as described below:  

**Via layers** (Type=”via”) are created as volumes, and the conductivity defined in the XML stackup is assigned to these volumes. In the Palace configuration file excerpts below, "Attributes" is the number of the physical volume or surface in the mesh.  


```json
"Domains": {
    "Materials": [
        {
            "Attributes": [
                9
            ],
            "Permittivity": 1.0,
            "Conductivity": [
                314300.0,
                314300.0,
                3143000.0
            ]
        },
```


To account for the z-directed nature of via arrays, which allows current flow predominantly in z direction, the conductivity from XML is only assigned to z-direction, and the value in xydirection is reduced by a factor of 10. This avoids issues with “unreal” currents flowing on the side walls of merged via polygons after via array merging.  

With settings['fill_factor_correction'] = True, the conductivity of merged via polygons is additionally multiplied by their fill factor, in all directions. Via polygons on the same layer with different fill factors then get separate materials, in physical groups named after the layer and the fill factor, e.g. TopVia2_x0.49. The same applies to Elmer output: Elmer EM scales the (scalar) electrical conductivity, Elmer thermal the heat conductivity, and the Elmer bodies are named after these physical groups.  

**Metal layers** (Type=”conductor”) are created as hollow elements surrounded by surfaces, with surface impedance to define metal loss (default `conductor_model = 'surface'`). The conductivity and thickness are obtained from the XML file. With `'solve_inside'` or `'solve_inside_skin'`, they are volumes with the conductivity of the XML file instead, like the vias.  


```json
"Boundaries": {
    "Conductivity": [
        {
            "Attributes": [
                27
            ],
            "Conductivity": 21640000.0,
            "Thickness": 0.41999999999999993
        },
```


All faces, top, bottom and side walls, get the same conductivity and thickness. This is exact for top and bottom of wide conductors with the same current on both faces, down to low frequency where the skin depth is larger than the physical conductor height. On the side walls, it over-estimates the conductor cross section at low frequency, see "Limits of conductor loss calculation". A thin layer with current on one face only gets up to twice its loss, see "Palace's External option". A conductor whose top or bottom face is on the simulation boundary gets `"External": true`, see "Conductors at the simulation boundary".  

**Metal sheet layers** (Type=”sheet”) are created as a single, flat surface. Their position in the stackup should be defined with Zmin=Zmax for better readability, but actually the Zmax value is ignored here.  
 

```xml
<Layer Name="MIM" Type="conductor" Zmin="5.6043" Zmax="5.7540" Material="MIM" Layer="36"/>
<Layer Name="Vmim" Type="via" Zmin="5.7540" Zmax="6.4303" Material="Vmim" Layer="129"/>
<Layer Name="LBE" Type="dielectric" Zmin="-183.75" Zmax="0" Material="Brick" Layer="157"/>
<Layer Name="ResistorA" Type="sheet" Zmin="22.0" Zmax="22.0" Material="ResA" Layer="220"/>
<Layer Name="ResistorB" Type="sheet" Zmin="15.0" Zmax="15.0" Material="ResB" Layer="221"/>
```


A sheet layer uses a Type=”Resistor” material definition in the XML file, with fixed sheet resistance in Ohm/square, or the reserved material `PEC` (see below). A sheet with a Type=”Conductor” material stops the model script with an error. 


```xml
<Material Name="Vmim" Type="Conductor" Permittivity="1" DielectricLossTangent="0" Conductivity="2191000.0" Color="ffe6bf"/>
<Material Name="MIM" Type="Conductor" Permittivity="1" DielectricLossTangent="0" Conductivity="500000.0" Color="e6ffbf"/>
<Material Name="LBE" Type="Dielectric" Permittivity="1.0" DielectricLossTangent="0.0" Conductivity="0" Color="d0d0d0"/>
<Material Name="ResA" Type="Resistor" Rs="3.5e-1" Color="d0d0d0"/>
<Material Name="ResB" Type="Resistor" Rs="1.1" Color="d0d0d0"/>
```


In the Palace config file, this results in an Impedance boundary with Rs value mapped to the surface.  


```json
"Impedance": [
    {
        "Attributes": [
            37,
            38
        ],
        "Rs": 0.35
    },
    {
        "Attributes": [
            39
        ],
        "Rs": 1.1
    }
],
```

**Accuracy of IHP SG13G2 PDK resistors as sheets.** The SG13G2 stackups build the resistor sheets `RSIL`, `RPPD` and `RHIGH` from the drawn poly, salicide block and implant layers. The sheet has the drawn size and the nominal sheet resistance. The PDK computes the resistance differently. Its pcells and SPICE models use R = Rsh · l / (w + Δw) + 2 · rz / w, with two corrections:

- **A width offset Δw.** The PDK uses an effective width that differs from the drawn one: rhigh 0.04 µm narrower, rsil and rppd 0.01 µm and 0.006 µm wider. This changes the width only, not the length.
- **An end resistance rz** at each end, between the silicided contact head and the resistor body: rsil 4.5 Ω·µm, rppd 35 Ω·µm, rhigh 80 Ω·µm. No drawn sheet carries it. In the EM model, only the contacts (`Cont`) add some resistance there.

Both corrections are fixed amounts, so physically small resistors are affected most: narrow ones by the width offset, short ones by the end resistance. Palace simulations of PDK resistor cells as drawn, each between two via ports, at 10 MHz:

| Resistor (w × l) | PDK value | Palace | Error |
| --- | --- | --- | --- |
| rhigh 0.655 µm × 1.245 µm | 2997 Ω | 2599 Ω | −13 % |
| rppd 1 µm × 1.665 µm | 500 Ω | 442 Ω | −12 % |
| rhigh 0.5 µm × 4.29 µm | 13.0 kΩ | 11.7 kΩ | −10 % |
| rhigh 2 µm × 1.325 µm | 999 Ω | 906 Ω | −9 % |
| rsil 0.5 µm × 2.33 µm | 50.0 Ω | 48.9 Ω | −2 % |
| rsil 2 µm × 13.06 µm | 50.0 Ω | 49.9 Ω | −0.2 % |

rhigh and rppd come out about 10 % low. rsil is close, because its contacts in the EM model happen to make up for most of its end resistance. If the exact value of an rhigh or rppd resistor matters, leave the resistor out of the EM model: put ports at its two Metal1 heads and connect the PDK resistor model there in the circuit simulator.

**The reserved material `PEC`** (`Material="PEC"`, no `<Material>` entry needed) is an ideal conductor. In the latest IHP stackups, the sheets SUBGND, BACKSIDEGND and REF_FOR_TRANSISTOR use it. A PEC sheet, and with the surface model a PEC conductor, goes into Palace's `PEC` boundary, together with the PEC sides of the simulation box. Palace has no ideal conductor volume, so a PEC via layer, and a PEC conductor with `'solve_inside'` or `'solve_inside_skin'`, is a volume with a conductivity of 1e10 S/m instead (a via layer again with a tenth of it in x and y).

**Dielectrics and semiconductors** (the `<Dielectrics>` stack and Type=”dielectric” layers) are volumes with the permittivity of their material. A material with `DielectricLossTangent` above 0 gets that loss tangent. Otherwise it gets its `Conductivity`, which is how the silicon is lossy: in the latest SG13G2 stackups, the substrate (`Type="Semiconductor"`) has 2 S/m and the EPI layer 5 S/m. A material with both a loss tangent and a conductivity gets only the loss tangent.


```json
"Materials": [
    {
        "Attributes": [
            3
        ],
        "Permittivity": 11.9,
        "Conductivity": 2.0
    },
    {
        "Attributes": [
            5
        ],
        "Permittivity": 4.1,
        "LossTan": 0.01
    },
```


### Extended XML stackup format

The XML stackup format has grown beyond the basic dielectric stack and conductor/via layer mapping described above. The current major additions, all optional and backward-compatible with older stackup files, are:

- **Derived layers** — a layer's geometry can be computed from other layers via boolean operations (`AND`/`OR`/`XOR`/`NOT`) and resizing, instead of only being read directly from GDSII. Used, for example, to derive on-chip resistor geometry from existing process layers.
- **Reference-relative positioning** — a `<Layer>` or `<Dielectric>` can be positioned as an offset from the top or bottom edge of another named layer/dielectric, instead of requiring an absolute Zmin/Zmax.
- **Thermal material properties** — `Density`, `ThermalConductivity` and `ThermalConductivityTable` on `<Material>`, plus a `<Tables>` block for temperature-dependent conductivity, used by the Elmer thermal flow described in chapter "Using gds2palace with Elmer FEM for thermal simulation".
- **Thermal conductivity per direction** — `ThermalConductivity.xy`/`.z` and `ThermalConductivityTable.xy`/`.z` on `<Material>`, see chapter "Stackup XML: thermal material properties".
- **Datatype** — on `<Layer>`: the GDS datatype the layer is read from, see "Datatype" in the format reference.
- **Priority** — on `<Dielectric>` and `<Layer>`: where volumes overlap, the higher Priority keeps the overlap, see "Overlapping volumes: Priority" above.
- **Variables** — a `<Variables>` block defines named values, and any attribute value that starts with `=` is an expression of them, e.g. `Thickness="=total_thickness-20"`. The latest IHP stackups use this for the chip and air thickness. A model script can change variables without editing the file: `stackup_reader.read_substrate(XML_filename, variable_overrides={'total_thickness': 100})`. An unknown variable name stops with an error. A variable can also declare its allowed values, `Min`/`Max` (also `=` expressions) or a `List`, with an optional `Step` and `Description` (gds2palace 0.13.0 and newer): a value in the file or an override outside them stops with an error that names the allowed values, e.g. `Variable "total_thickness": the override 1000 is outside its allowed range 25 .. 750`.

The `schemaVersion` in the `<Stackup>` root element is informational: the reader doesn't need it to read any of these features. It prints a warning if a file declares a newer `schemaVersion` than the installed gds2palace supports (currently 3.2), so an outdated installation is easier to notice. Files with these features declare 3.0 (reference-relative positioning), 3.1 (variables) or 3.2 (thermal conductivity per direction, Priority, allowed values of variables, Datatype).

The full attribute reference, with examples, is in [`XML_stackup_format.md`](../XML_stackup_format/XML_stackup_format.md), and derived-layer details specifically are in [`derived_layers.md`](../XML_stackup_format/derived_layers.md).

### Software versions used in this document 

The results in this document come from different dates:

- Unless noted otherwise: Palace v0.14, gds2palace Python scripts as of October 13, 2025, in an Apptainer container on Ubuntu 24.04.02 LTS, AMD Ryzen 9-7950X (16 cores) with 128 GB RAM.  
- Conductor loss modelling: Palace v0.18.0, gds2palace 0.9.0 (October 2026).  
- Dielectric loss modelling: Palace v0.19.0, gds2palace 0.10.4 (November 2026).  

## List of examples 

Here is an overview of model examples. 

### palace_line_viaport.py 

Microstrip line on TopMetal2 over Metal1 ground plane, with via ports on both ends. Geometry is read from GDSII. The stackup does not include bulk silicon because that is shield by the ground plane anyway. 

![Example palace_line_viaport.py](./images/gds2palace_workflow_userguide.pdf-0048-04.png)

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_line_viaport.py  


### palace_line_noGDS.py 

Similar to palace_line_viaport.py but geometry is created by code instead of reading it from GDSII. 
https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_line_noGDS.py


### palace_ind_frame.py 

This is a 2-port inductor embedded into a metal frame. Geometry from GDSII. 

![Example palace_ind_frame.py](./images/gds2palace_workflow_userguide.pdf-0048-09.png)

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_ind_frame.py


### palace_L2n0.py 

2-port octagon inductor with via ports down to an artificial metal plane that sits on the surface of bulk silicon. 


![Example palace_L2n0.py](./images/gds2palace_workflow_userguide.pdf-0049-02.png)


https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_L2n0.py  

Field dump at a single frequency is enabled in this model. The Paraview screenshot below shows current density using this file:


![Example palace_L2n0.py: current density in ParaView](./images/gds2palace_workflow_userguide.pdf-0049-04.png)


### palace_butlermatrix.py 

This is quite a big model, the Butler Matrix by Ardavan Rahimian in IHP Open PDK Tapeout - July 2025, available at <https://github.com/IHP-GmbH/TO_July2025/tree/main/W_Band_Butler_Matrix_IC> 


![Example palace_butlermatrix.py](./images/gds2palace_workflow_userguide.pdf-0050-02.png)

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_butlermatrix.py  

Geometry is from GDSII, the model uses a total of 8 via ports between Metal3 and TopMetal2. However, to speed up simulation, only one port excitation is active in this model, and we only get S11,S21,S31,S41,S51,S61,S71 and S81 from this simulation run. 


```python
simulation_ports = simulation_setup.all_simulation_ports()
# instead of in-plane port specified with target_layername,
# we here use via port specified with from_layername and to_layername
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=2, voltage=0, port_Z0=50, source_layernum=202,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=3, voltage=0, port_Z0=50, source_layernum=203,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=4, voltage=0, port_Z0=50, source_layernum=204,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=5, voltage=0, port_Z0=50, source_layernum=205,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=6, voltage=0, port_Z0=50, source_layernum=206,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=7, voltage=0, port_Z0=50, source_layernum=207,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=8, voltage=0, port_Z0=50, source_layernum=208,
    from_layername='Metal3', to_layername='TopMetal2', direction='z'))
```


All other port excitations are set to voltage=0 in the model. To get full 8-port S-parameters, we would need to change all port voltages to 1 and re-run the model, so that all excitations are simulated, one after another. 

### palace_butlermatrix_dump93.py 

Same as before, but a field dump setting is added in this model at 93 GHz. 


```python
settings['fstart']  = 90e9
settings['fstop']   = 95e9
settings['fstep']   = 0.1e9

# settings["fpoint"] = [93e9]  # list of discrete frequencies to be simulated

settings["fdump"] = [93e9]  # save field dump at these frequency points
```

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_butlermatrix_dump93.py  


### palace_core.py 

This is the 4-port “core” model of the 60 GHz medium power amplifier from IHP Analog Academy online course. There are two via ports at the input and output, and two in-plane ports on Metal2 between the common emitter polygon and base/collector coming down from the via stacks. 


![Example palace_core.py](./images/gds2palace_workflow_userguide.pdf-0051-02.png)

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_core.py  

### palace_rfcmim.py 

This is 2-port model of an rf_cmim component with some feedline length. Via ports are used at the input and output down to the Metal1 ground plane.  Via arrays are merged by this setting: merge_polygon_size = 2   


![Example palace_rfcmim.py](./images/gds2palace_workflow_userguide.pdf-0051-05.png)

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_rfcmim.py

### palace_pcb_lowpass.py 

This shows a use case of gds2palace outside the RFIC domain: the layout of a PCB lowpass on RO4003 substrate was imported to klayout and saved in GDSII format. 


![Example palace_pcb_lowpass.py](./images/gds2palace_workflow_userguide.pdf-0052-02.png)

An XML stackup file was created for this substrate, with layout layers matching the layer numbers used in klayout. 

```xml
<Stackup schemaVersion="2.0">
  <Materials>
    <Material Name="Copper" Type="Conductor" Permittivity="1" DielectricLossTangent="0" Conductivity="3.3e7" Color="00ff00"/>
    <Material Name="RO4003" Type="Dielectric" Permittivity="3.38" DielectricLossTangent="0.0022" Conductivity="0" Color="01e0ff"/>
    <Material Name="AIR" Type="Dielectric" Permittivity="1.0" DielectricLossTangent="0.0" Conductivity="0" Color="d0d0d0"/>
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics>
      <Dielectric Name="RO4003" Material="RO4003" Thickness="510"/>
    </Dielectrics>
    <Layers>
      <Substrate Offset="0"/>
      <Layer Name="Bottom" Type="Conductor" Zmin="-17" Zmax="0" Material="Copper" Layer="1"/>
      <Layer Name="Top" Type="Conductor" Zmin="510" Zmax="527" Material="Copper" Layer="10"/>
    </Layers>
  </ELayers>
</Stackup>
```

Here, setting “margins” only controls the (small) oversize of the dielectrics from the drawing layers. The optional “air_around” setting was used in the simulation model to define the air margins independently, without adding these air layers in the XML stackup.  

```python
settings['unit']   = 1e-6  # geometry is in MILLIMETER for PCB example
settings['margin'] = 2000    # distance in microns from GDSII geometry boundary to simulation boundary
settings['air_around'] = [1000,1000,1000,1000,2000, 10000] # airbox size to simulation boundary
```

https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_pcb_lowpass.py  

