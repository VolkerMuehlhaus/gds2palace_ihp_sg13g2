# EM simulation tools for IHP SG13G2: which tool for what

These open-source tools take an RFIC layout from KLayout to S-parameters, and from there back
into the circuit simulation. Each tool is its own package: install only what you use. They are
made for IHP SG13G2 and SG13CMOS5L, but the solver workflows read any GDSII layout with a
matching stackup file.

## The flow at a glance

![From a KLayout layout to the circuit testbench: klayout_em_export, gds_prepare_for_EM, then setupEM or a model script with gds2palace and AWS Palace (FEM), or a model script with gds2openEMS and openEMS (FDTD), then S-parameters, plot_snp, snp2le and lumpedmodel, and the testbench in ngspice, Xyce or VACASK](png/toolchain_flow.svg)

The layout gets its ports in KLayout, with the plug-in or drawn by hand on GDS layers 201 and
up. One of the two solver workflows turns it into S-parameters, and a circuit model of these
goes into the testbench.

A thermal simulation of the same layout (temperature of each device) uses the FEM side:
setupThermal builds the model with gds2palace, and Elmer solves it.

## Which tool do I need?

| I want to ... | Tool | How to get it |
|---|---|---|
| Set up an EM simulation where I draw: ports, the region, transistors and resistors as ports | [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export), a KLayout plug-in. It hands the model to setupEM | KLayout: Tools > Manage Packages |
| Simulate a layout without writing Python: settings, Palace run, result plots, field viewer | [setupEM](https://github.com/VolkerMuehlhaus/setupEM) | [install script](#installing), or `pip install setupEM` |
| Write models as Python scripts: sweeps, automation, full control | [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) (FEM) or [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) (FDTD) | [install script](#installing), or `pip install gds2palace`; gds2openEMS: see [below](#installing) |
| Find the temperature of transistors and resistors | setupThermal, part of setupEM, with the [Elmer](https://www.elmerfem.org/) solver | with setupEM; Elmer separately |
| Simulate dies on an interposer (EM or thermal): one stackup and layout of the assembly from IHP's `.chiplet` file | [chiplet_xml_composer](https://github.com/volkermuehlhaus-claude/chiplet_xml_composer). Its models open in setupEM and setupThermal | clone the repository, then `pip install -e ".[gui]"` |
| Make a tape-out layout simulation-ready: remove dummy fill, merge via arrays | [gds_prepare_for_EM](https://github.com/VolkerMuehlhaus/gds_prepare_for_EM). Also in setupEM (Tools > Simplify GDS) and in the KLayout plug-in | `pip install gds_prepare_for_EM` |
| Create or change a stackup file for another technology or chip thickness | Stackup Editor: in setupEM under Tools > Edit Stackup XML, and the `stackupEditor` command of gds2openEMS | with setupEM or gds2openEMS |
| Look at a GDSII file, or make a picture of it, without KLayout | [gds_viewer](https://github.com/VolkerMuehlhaus/gds_viewer) | `pip install gds_viewer` |
| Plot S-parameters: dB, phase, Smith chart | [plot_snp](https://github.com/VolkerMuehlhaus/plot_snp), or setupEM's result viewer | `pip install plot_snp` |
| Use the EM result in ngspice, Xyce or VACASK | Create Circuit in the KLayout plug-in, or Model Fit in setupEM. Both use [snp2le](https://github.com/iic-jku/snp2le) | `pip install snp2le` |
| Extract L, Q, C or line parameters, or a wideband inductor model | [lumpedmodel](https://github.com/VolkerMuehlhaus/lumpedmodel): scripts for inductors, MIM capacitors and lines | clone the repository |
| Let an AI assistant build, check and run models | [gds2palace_mcp](https://github.com/VolkerMuehlhaus/gds2palace_mcp), an MCP server for gds2palace | `pip install gds2palace_mcp` |

## Palace or openEMS?

Both workflows start from the same layout and give Touchstone files. What differs:

| | gds2palace with AWS Palace | gds2openEMS with openEMS |
|---|---|---|
| Method | FEM, frequency domain | FDTD, time domain |
| Where the solver runs | Linux. On Windows in WSL, or on a remote Linux machine | Windows, Linux and macOS |
| User interface | setupEM, or Python model scripts | Python model scripts |
| From the KLayout plug-in | the export opens in setupEM | the model script is written by hand from the export |
| One simulation gives | all excited ports | one excited port: a full S-matrix needs one run per port |
| Also there | thermal simulation (Elmer), calibrated ports at the layout edge (port walls), large regions simulated in pieces | antenna far field, GPU engine |

**Each solver has its own stackup files.** Take the stackup from the repository of the workflow
you use: gds2palace stackups for Palace and Elmer, gds2openEMS stackups for openEMS. They model
some layers differently, e.g. the MIM dielectric, and the wrong one gives meshing errors or wrong
results.

## Installing

**gds2palace, setupEM and the Palace solver, in one step.** One script creates a Python
environment with gds2palace and setupEM, installs AWS Palace as a ready-made container image and
sets up the scripts that run a model. No clone of a repository is needed:

- Linux: [`install_gds2palace.sh`](../scripts/install_linux/README.md)
- Windows: [`install_gds2palace.bat`](../scripts/install_windows/README.md). gds2palace and
  setupEM run on Windows, Palace runs in WSL.

**Only the Python packages**, e.g. when Palace runs on another machine: `pip install setupEM`
(installs gds2palace too) or `pip install gds2palace`.

**gds2openEMS** needs openEMS with its Python modules first, in the same Python environment:
see "System requirements" in the
[gds2openEMS README](https://github.com/VolkerMuehlhaus/gds2openEMS#system-requirements).
Then `pip install gds2openEMS`.

**The KLayout plug-in** comes from KLayout's package manager and uses a setupEM installation:
see its [README](https://github.com/VolkerMuehlhaus/klayout_em_export#install).

## Versions that work together

Each tool has its own version number. The tools are released in rounds, and the table lists
for each round the versions released or current at that time. Newer versions of one tool
usually work with the rest too: each package names the oldest versions of the other tools
it needs, so pip doesn't install a combination that is too old.

| Tool | Round 2027-01b (2 January 2027) | Round 2027-01 (1 January 2027) | Round 2026-12d (26 December 2026) | Round 2026-12c (21 December 2026) | Round 2026-12b (19 December 2026) | Round 2026-12 (14 December 2026) |
|---|---|---|---|---|---|---|
| gds2palace | 0.18.1 | 0.18.1 | 0.18.0 | 0.17.1 | 0.17.1 | 0.16.0 |
| setupEM (with setupThermal) | 0.28.2 | 0.28.1 | 0.28.0 | 0.27.0 | 0.27.0 | 0.26.0 |
| gds2palace_mcp | 0.11.4 | 0.11.4 | 0.11.4 | 0.11.4 | 0.11.4 | 0.11.4 |
| gds_prepare_for_EM | 1.10.1 | 1.10.1 | 1.10.1 | 1.10.1 | 1.10.1 | 1.10.1 |
| gds_viewer | 0.3.1 | 0.3.1 | 0.3.0 | 0.3.0 | 0.3.0 | 0.3.0 |
| plot_snp | 0.1.0 | 0.1.0 | 0.1.0 | 0.1.0 | 0.1.0 | 0.1.0 |
| snp2le | 0.3.0 | 0.2.2 | 0.2.2 | 0.2.2 | 0.2.2 | 0.2.2 |
| chiplet_xml_composer | 0.7.0 | 0.7.0 | 0.7.0 | 0.6.0 | 0.6.0 | 0.6.0 |
| klayout_em_export | 0.11.0 | 0.10.0 | 0.9.1 | 0.9.1 | 0.9.1 | 0.9.1 |
| gds2openEMS | 0.13.1 | 0.13.0 | 0.12.0 | 0.11.0 | 0.10.0 | 0.10.0 |
| lumpedmodel | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 |
| gmsh, the mesher (pip installs it with gds2palace) | 5.0.0 | 5.0.0 | 5.0.0 | 5.0.0 | 5.0.0 | 4.15.2 |

How round 2027-01b was tested: setupEM 0.28.2, gds2openEMS 0.13.1, snp2le 0.3.0 and
klayout_em_export 0.11.0 are new.
setupEM and snp2le were installed together with gds2palace, gds2palace_mcp, gds_prepare_for_EM,
gds_viewer and plot_snp from PyPI, and chiplet_xml_composer from its repository, into one new
Python 3.13 environment on Windows. pip found no conflicts, and the tests of setupEM,
gds2palace_mcp and chiplet_xml_composer passed, except for one test of gds2palace_mcp 0.11.4 that
names stackup files from before gds2palace 0.17.0. gds2openEMS was installed from PyPI into another
new environment, together with openEMS: no conflicts, all its tests passed, and a model was solved.
The other tools are unchanged since round 2027-01 and their tests were not run again. The KLayout
plug-in was tested when it was released.

How round 2027-01 was tested: gds2palace 0.18.1, gds2openEMS 0.13.0 and setupEM 0.28.1 are new.
They were installed together with gds2palace_mcp, gds_prepare_for_EM, gds_viewer, plot_snp and
snp2le from PyPI, and chiplet_xml_composer from its repository, into one new Python 3.13
environment on Windows, with openEMS. pip found no conflicts, and the tests of these tools passed,
except for two tests of gds2palace_mcp 0.11.4 that name stackup files from before gds2palace
0.17.0. Ten tests of setupEM and one of chiplet_xml_composer need files of a repository clone, and
passed with them. On Linux, the tests of the three new versions passed too, and small Palace and
Elmer models were solved. plot_snp has no tests of its own; it read a Touchstone file in this
environment. The KLayout plug-in and lumpedmodel were tested when they were released.

How round 2026-12d was tested: gds2palace 0.18.0, gds2openEMS 0.12.0 and setupEM 0.28.0 are new.
They were installed together with gds2palace_mcp, gds_prepare_for_EM, gds_viewer, plot_snp and
snp2le from PyPI into one new Python 3.13 environment on Windows. This time openEMS and
gds2openEMS were in the same environment too. pip found no conflicts, and the tests of these tools
passed, except for two tests of gds2palace_mcp 0.11.4 that name stackup files from before
gds2palace 0.17.0; with the tests of its main branch, all pass.

chiplet_xml_composer 0.7.0 came out later on the same day, with support for stackup format 4.0. It
was installed from its repository into another new environment, with gds2palace 0.18.0,
setupEM 0.28.0 and gds_prepare_for_EM 1.10.1; pip found no conflicts, and all its tests passed.

plot_snp has no tests of its own; it plotted a Touchstone file in this environment. The KLayout
plug-in and lumpedmodel are unchanged and were tested when they were released.

How round 2026-12c was tested: only gds2openEMS is new. It was installed from PyPI into a new
Python 3.13 environment on Windows, after the openEMS Python modules of the openEMS package;
pip found no conflicts, and the tests of gds2openEMS 0.11.0 passed in that environment. The other
tools are those of round 2026-12b.

How round 2026-12b was tested: the same way as round 2026-12, see below, with gds2palace 0.17.1
and setupEM 0.27.0. pip found no conflicts and the tests passed. Two tests of gds2palace_mcp
0.11.4 name stackup files from before gds2palace 0.17.0; with the tests of its main branch, all
pass.

This round has a new major version of gmsh. Seven of the example models in
[`workflow/`](../workflow/) were meshed with gmsh 4.15.2 and 5.0.0 on Windows: the meshes have
the same conductors, volumes and ports, the same quality, and practically the same number of
elements. On Linux, nine of them were meshed with gmsh 5.0.0 only, without errors. No solver
run was compared.

How round 2026-12 was tested: gds2palace, setupEM, gds2palace_mcp, gds_prepare_for_EM,
gds_viewer, plot_snp and snp2le were installed from PyPI into one new Python 3.13 environment on
Windows, with chiplet_xml_composer from its repository. pip found no conflicts, and the tests of
gds2palace, setupEM, gds2palace_mcp, gds_prepare_for_EM, gds_viewer and chiplet_xml_composer
passed in that environment (except one test each in setupEM and chiplet_xml_composer that needs
the example files of a repository clone). The KLayout plug-in, gds2openEMS (which needs its own environment with
openEMS) and lumpedmodel were tested when they were released.

## Where to start

| Starting point | First steps |
|---|---|
| A layout open in KLayout | "A first run in 15 minutes" in the [user's guide of the KLayout plug-in](https://github.com/VolkerMuehlhaus/klayout_em_export/blob/main/doc/userguide/klayout_em_export_userguide.md) |
| A GDSII file, with the GUI | the [setupEM user's guide](https://github.com/VolkerMuehlhaus/setupEM/blob/main/doc/setupEM_userguide.md) |
| A GDSII file, with a Python script for Palace | the [gds2palace user's guide](userguide_md_format/gds2palace_workflow_userguide.md) and the examples in [`workflow/`](../workflow/) |
| A GDSII file, with a Python script for openEMS | the [gds2openEMS user's guide](https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/doc/userguide_md_format/Using_OpenEMS_Python_with_IHP_SG13G2_v3.md) |
| Questions on mesh, ports, conductor models, run times | the [gds2palace FAQ](FAQ.md) and the measured advice in [`more_examples/mesh_convergence/`](../more_examples/mesh_convergence/README.md) |
