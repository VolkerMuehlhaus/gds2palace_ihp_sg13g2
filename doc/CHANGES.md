# Change list 

This is an (incomplete) list of changes and new features.

## Highlights

The main new features of the last months, with the version that brought them:

- **Stackups for IHP's default chip height of 300 µm**, with a **breaking change**: the SG13CMOS5L and IntM4TM2 stackup files have new names (0.17.0)
- **Conductor model `'hybrid'`** for Palace (experimental): Q and loss of coils and baluns close to that of the volume models, for somewhat more run time than the surface model (0.18.0)
- **Stackup format 4.0**: thermal-only layers (a thin film resistor as a sheet for EM and a body with a heat source for thermal simulations), temperature coefficients of metals and resistors, the kinds of simulation a stackup is made for (FDTD, FEM for EM, FEM for thermal), and thermal conductivity tables in °C (0.18.0)
- **Assemblies of chips**: each chip exactly as large as drawn, chips that are not in the layout left out, and a stackup of IHP's IntM4TM2 interposer (0.15.0)
- **Coarse device models in thermal simulations**: a whole chip meshed coarsely, with the temperature of each transistor (0.14.0)
- **Fill factor correction for vias merged by gds_prepare_for_EM**, which now stores each merged via's fill factor (0.13.3)
- **Linux installation without sudo**: Palace as a pip package when the container can't be installed, with a check of the installation (0.13.2)
- **Ready-made Palace 0.20.0 container image**, the default of the install scripts (26 November)
- **Overlapping materials with Priority**, e.g. mold compound drawn over a die (0.13.0)
- **Thermal conductivity lateral and vertical**, and **limits for stackup variables** (0.13.0)
- **Datatype per stackup layer**, for technologies with a metal and a keepout on one GDS layer number (0.13.0)
- **Thermal simulation: heat flux, temperature gradient and heat flow per boundary** (0.13.0)
- **Tube ports**, for ports that stand for a conductor such as a copper pillar between two chips (0.12.0)
- **Port walls**: calibrated de-embedding of ports at the layout edge (0.10.0)

Each dated section below lists the new features first, then changed behaviour, then fixes.

## From 27 December 2026 (not released yet)

### New

**Stackup files can name MoM solvers**  
`MOM` is a new name in `<Stackup Simulators="...">`, for a stackup that also fits planar method of moments solvers of other tools. gds2palace makes no MoM models. gds2palace 0.18.0 prints a warning that it doesn't know the name, and reads the file as before. See [XML stackup format](XML_stackup_format/XML_stackup_format.md).

### Fixes

**Via array merging for vias on derived layers**  
A stackup can split the drawn vias of a layer with derived layers, e.g. into those that end on a resistor or a MIM capacitor plate and the rest. `merge_polygon_size` had no effect on such layers, so every via was meshed on its own, and the fill factor correction didn't work for them. Now they are merged like drawn via layers, never across two plates, and keep a fill factor stored by gds_prepare_for_EM. Of the stackups that come with gds2palace, this concerns Via4 and VTFR in `IntM4TM2_FEM_300um.xml`: models with arrays of these vias now have fewer, larger vias. As on all merged via layers, set `settings['fill_factor_correction'] = True` if the via resistance matters.

**Derived layers from a layer with several datatypes**  
If `purposelist` had more than one datatype, a derived layer used only the last one drawn on a layer that is also in the stackup. It now uses all of them.

**Misleading note "in the file but not read"**  
`read_gds()` printed this note also for shapes that a derived layer uses. It no longer does.

**Too much inductance removed at wide ports**  
The `_deembedded` files were wrong for ports much wider than long, such as a port across a wide ground edge or a wide MIM capacitor. The formula for the port inductance was made for narrow strips: 3 times too large for a port 10 times wider than long, 13 times at 20, 80 times at 50. The de-embedded result then had a negative inductance at the port, and circuit models made from it could be unstable. `combine_extend_snp.py` now uses the exact formula for a flat strip. For ports up to 3 times wider than long, the value changes by 8 % or less. Not affected: the files without `_deembedded` in the name, and ports at port walls, which are calibrated. To correct an existing result, no new simulation is needed: run `python -m gds2palace.scripts.combine_extend_snp` in the model's `_data` folder, in the venv of the new version. (`combine_snp` and `run_sim` use the script stored in the model folder, which is the old one there until the model is generated again.)

**Tube ports were de-embedded in models with port walls**  
A tube port stands for a real conductor, so its inductance belongs to the result, and `combine_snp` leaves it there. In models that also have port walls, it removed an estimated inductance from tube ports anyway, e.g. 0.58 pH for a tube of 16 x 16 µm, 10 µm high. Only the `_deembedded` files of models with both kinds of ports change. To correct an existing result, no new simulation is needed: run `python -m gds2palace.scripts.combine_extend_snp` in the model's `_data` folder, as described above.

**The `_deembedded` file says what was done at each port, also without port walls**  
The first lines of the file now give the inductance that was removed at each port, or why nothing was removed, e.g. `!port 1: estimated port inductance 0.58 pH`. Before, only models with port walls had these lines, although the documentation promised them for all. The first line of the `_dc` file now says that its 0 Hz point is extrapolated. The S-parameters are the same as before.

**Installation on RHEL 8, Rocky 8 and AlmaLinux 8**  
gds2palace and setupEM didn't start there after a new installation ("version `GLIBCXX_3.4.26' not found"): pip installs gmsh 5, which needs a newer Linux. The Linux installer now installs gmsh 4 on these systems, with any version of gds2palace. If you have this problem: `python -m pip install "gmsh<5"` in the venv. `check_system_libs` names this remedy; before, it named a missing library that doesn't exist.

**Thermal models: misleading messages in the log**  
The log of a thermal model said "No material found for this conductor: source_202 ..." for each piece of a heat source, although nothing was missing, and showed Palace's solver settings, which such a model doesn't use. Both are gone. The model and its result are the same as before.

## From 26 December 2026 (0.18.0)

### New

**Conductor model `'hybrid'` (experimental): realistic Q and loss for somewhat more run time than the surface model**  
`settings['conductor_model'] = 'hybrid'` keeps thick conductors hollow, as the default `'surface'` does, but gives each trace a surface impedance that fits its width and thickness, for any metal. Thin layers (ground planes, MIM plates) and thick planes close to other metal are meshed inside. The model script prints which layers and widths it found. For coplanar lines with a narrow gap, `'solve_inside_skin'` remains the right choice: the model script prints a note where it finds such a trace, or metal just below the limit for a plane. Needs Palace 0.18 or newer; not for Elmer. The default is still `'surface'`. `'hybrid'` is experimental: it was checked on the lines, coils, transformers and baluns of the study, and its rules may still change. See [Surface impedance by trace width](userguide_md_format/gds2palace_workflow_userguide.md#surface-impedance-by-trace-width-hybrid) and the study [`more_examples/conductor_models`](../more_examples/conductor_models/README.md).

**Layers for thermal models only**  
A stackup layer can now have `Type="thermal"` (stackup format 4.0). Such a layer is part of Elmer thermal models only, as a body that can take a heat source; Palace, Elmer EM and openEMS models leave it out, also where shapes are drawn. It may use the same GDS layer as an EM layer: a thin film resistor can then be a resistive sheet in EM models and a body with a heat source in thermal models. See [Thermal-only layers](XML_stackup_format/XML_stackup_format.md#thermal-only-layers). The stackups that come with gds2palace don't use it yet. Older versions of gds2palace warn when they read a stackup of format 4.0.

**Temperature coefficients of metals and resistors**  
A material can give `TC1`, `TC2`, `TNom` and the valid range `TMin`..`TMax` (°C) for its conductivity or sheet resistance, as in a SPICE resistor model. `settings['temperature']` (°C) builds the model at that temperature; without it nothing changes. Outside the valid range, the log shows a warning. See [Temperature coefficients](XML_stackup_format/XML_stackup_format.md#temperature-coefficients).

**Simulators of a stackup**  
`<Stackup Simulators="FDTD FEM_EM FEM_thermal">` names the kinds of simulation a stackup is made for: FDTD (openEMS), FEM for EM models (Palace, Elmer) and FEM for thermal models. A model of another kind is still built, with a warning in the log.

**Thermal conductivity tables in °C**  
`<Table TemperatureUnit="C">` gives the temperatures of a table in °C. A table without it stays in kelvin, so existing tables keep their meaning, also when copied into another file. gds2palace 0.17 and older read the numbers as kelvin, with a warning. See [Tables](XML_stackup_format/XML_stackup_format.md#tables-thermal-conductivity).

**Elmer EM models: dielectric loss tangent**  
Elmer EM models now use `DielectricLossTangent`, as Palace models do. Until now, they left it out without a message. The IHP stackups have no loss tangent, so their results don't change. All differences between the two solvers are listed in [EM model limitations with Elmer](EM_model_limitations_Elmer.md).

### Changed

**Faster meshing with gmsh 5**  
With gmsh 5, gds2palace now meshes on several processor cores, up to 8. The butler matrix example is created in half the time. Small models and thermal models of a whole chip gain less. The mesh is the same as with one core. There is nothing to set. New installations get gmsh 5 by themselves; `pip install --upgrade gmsh` updates an older one. With gmsh 4, meshing stays on one core, because several cores gave a slightly different mesh on each run there.

### Fixes

**Loss tangent of drawn dielectric layers**  
Layers with `Type="dielectric"` were simulated without the loss tangent of their material, also with Palace. This matters if you set a loss tangent for SiO2 in a copy of a `_passi3D` stackup: the oxide around TopMetal2 stayed lossless.

**Conformal passivation: "touches another conductor layer" without a reason**  
With the `_passi3D` stackups, a layout with holes and slanted edges on TopMetal2, e.g. a butler matrix, stopped with the message "Polygon on conductor layer TopMetal2 touches another conductor layer". TopMetal2 and the oxide made around it now have exactly the same outline. Models without the message could have air gaps of less than 1 nm there, and get a simpler mesh now.

**No more warning "could not auto-repair" for a shape that only touches itself**  
Such a shape is taken apart into its pieces, and stays the same.

## From 23 December 2026 (installers only, no new version)

### Fixes

**Palace installed by the install scripts did not start: "not enough slots available"**  
On computers with hyper-threading, the install scripts for Windows and Linux wrote twice the number of cores into `run_palace`, and Palace from the container refused to start. They now take the real cores. If you have this problem, run the install script again, or change the number in `run_palace`. For one run: `PALACE_NP=8 ./run_sim`, with the number of real cores.

## From 18 December 2026 (0.17.1)

### New

**Sheet resistors in Elmer EM models**  
Resistor sheets, such as `RSIL`, `RPPD` and `RHIGH` of the IHP stackups, are now part of an Elmer EM model. Before, such a model stopped with an error. The three resistors of the [resistor example](../more_examples/derived_layers_and_resistors/README.md) give the same resistance as with Palace, see [EM model limitations with Elmer](EM_model_limitations_Elmer.md#3-sheet-resistors).

### Fixes

**Elmer: S21 and S12 differed for ports of unequal size**  
With ports of different width, length or impedance, the transmission in an Elmer result was too large in one direction and too small in the other, e.g. by 17 % and 15 % for the two via ports of the MIM capacitor example. `combine_snp` now corrects this, and Elmer and Palace give the same S-parameters there. Results with ports of the same size and impedance don't change. Run `combine_snp` again on older Elmer results to get the corrected files. See [EM model limitations with Elmer](EM_model_limitations_Elmer.md#ports-of-unequal-size-or-impedance).

**Ports of unequal impedance: `_dc` and `_deembedded` files were not written**  
When the ports of a model didn't all have the same `port_Z0`, e.g. 50 Ω and 100 Ω, `combine_snp` wrote the main Touchstone file and then stopped with a Python error. The `_dc` and `_deembedded` files are now written, with one impedance per port in the option line (`# GHz S DB R 50 100`), as the main file always had it. Files of models with one port impedance don't change.

## From 13 December 2026 (0.17.0)

### Breaking change

**SG13CMOS5L and IntM4TM2 stackups: 300 µm, with new file names**  
IHP delivers chips with a total height of 300 µm by default. The two stackups now have this height, and their names say so:

| Before | Now |
|---|---|
| `SG13CMOS5L_200um.xml` | `SG13CMOS5L_300um.xml` |
| `IntM4TM2_FEM_250um.xml` | `IntM4TM2_FEM_300um.xml` |

A script that gets one of the old files from `utilities.get_stackup_path()` stops with an error that lists the available files: use the new name there. To keep the old height, also set `total_thickness` to 200 or 250, see [Which chip height?](../XML_stackup/latest/IHP/README.md#which-chip-height). Models with their own copy of a stackup file are not affected.

### New

**SG13G2 stackups for 300 µm chip height**  
`SG13G2_FEM_300um.xml` and `SG13G2_FEM_300um_passi3D.xml` are for IHP's default chip height. Use them for new models. The 200 µm files stay as they are, for chips ordered at 200 µm: existing models give the same results.

**Study: accurate modelling of MIM capacitors**  
The default surface model gives a MIM capacitor about 1 Ω too much series resistance, because the current has to flow around the hollow MIM plate. Use `settings['conductor_model'] = 'solve_inside'` when the loss of a MIM capacitor matters. The equivalent dielectric and merged vias have little effect. [The study](../more_examples/accurate_MIM_modelling/README.md)

### Changed

**When a smaller solver tolerance helps**  
The [FAQ](FAQ.md#when-should-i-make-settingssolver_tol-smaller-than-its-default-1e-6) and the user's guide say when `settings['solver_tol']` below its default 1e-6 is worth its run time: the small loss of short lines with a coarse skin-layer mesh, and a lowest frequency point that the adaptive sweep did not reproduce. The default stays 1e-6.

**Thermal example on the latest IntM4TM2 stackup, its guide rewritten**  
The simplest Elmer thermal example now uses a copy of the latest IHP stackup `IntM4TM2_FEM_300um.xml` instead of an older stackup of its own, and reads the cell its layout really has. Its hottest point is 344.20 K instead of 345.97 K, mostly because the oxide conducts heat with 1.1 W/(m·K) there instead of 1.0. [The guide](../more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md) is rewritten: the basics step by step along the example, with pictures, then a short outlook. Whole chips (meshing, coarse device models, dies in an assembly) have their own guide now: [Thermal models of whole chips](thermal_whole_chip_models.md).

### Fixes

**Port walls: no false via bar along the feed line**  
A via of the device close to a port wall, such as the Vmim of a small MIM capacitor, could become a solid bar along the extended feed line and in the calibration standards, and short the port to the port wall. It happened when the MIM plate is a resistive sheet in the stackup, or shares its GDS layer with the MIM dielectric (not in the bundled stackups). The same happened, with any stackup, to a via from the line to a ground plane on the next metal. If the log of such a model says `vias at the cut (...) are solid bars in the standards` and names a via that is not part of the line or of the ground at the port wall, create the model again and simulate it again.

## From 12 December 2026 (0.16.0, released on 13 December)

### New

**Heat sources of the dies in an assembly**  
chiplet_xml_composer can now save an assembly for thermal simulation with the heat sources of its dies: each die is exported for thermal in KLayout on its own layout, and gds2palace moves these exports into the assembly and merges them into one thermal map. Coarse device models work there too, on each die's layers in the combined stackup. Powers set for the assembly are kept when it is saved again; a powers file of one die is loaded with `--part`. See [An assembly of dies](file_formats/thermal_model_files.md#an-assembly-of-dies-format-2).

## From 11 December 2026 (0.15.0, released on 11 December)

### New

**Stackup of the IntM4TM2 interposer**  
`IntM4TM2_FEM_250um.xml` (`IntM4TM2_FEM_300um.xml` since 0.17.0), for EM and thermal simulation of IHP's interposer, see [its description](../XML_stackup/latest/IHP/README.md#intm4tm2-interposer). It ships with the package like the other stackups.

**The shared file formats are documented**  
[doc/file_formats](file_formats/README.md) describes the files that the tools exchange, for everyone who reads or writes them: the settings files (`.simcfg`, `.tsimcfg`), the port shapes and their properties in the layout, the port map, and the files of a thermal model (moved there from the thermal example folder).

**Thermal guide: Coarse device models**  
The guide [Thermal models of whole chips](thermal_whole_chip_models.md#coarse-device-models) has a section on coarse device models: what they do, what they need, the device temperature and the limits.

### Changed

**Drawn outlines of dielectrics are exact**  
A dielectric whose outline is drawn in the layout (`Boundary` in the stackup file, for example a die on an interposer) now has exactly the size of that outline. Before, `settings['margin']` was added on every side, so each die came out larger than drawn, and neighbouring dies could overlap. Dielectrics without an outline get the margin as before. If a model relied on the margin, draw the outline larger.

**Chips that are not in the layout are left out**  
The stackup of an assembly of several dies now also works for a layout that shows only some of them. The message `Not in this layout, left out of the model` names the dielectrics that are left out. Before, the model stopped with `Dielectrics ... overlap`, because the missing chip's dielectrics got the size of the whole model. An outline that is missing for a chip that is in the layout now gives a warning with the layer number.

## From 8 December 2026 (0.14.0, released on 10 December)

### New

**Coarse device models in thermal simulations**  
`settings['device_heat_sources'] = 'coarse'` replaces each transistor's heat shapes by its footprint from the thermal map of the KLayout thermal export, so that a whole chip can be meshed coarsely. `python -m gds2palace.util_thermal_devices <run folder>` then gives the device temperatures, with a correction from device data that ship with gds2palace (npn13G2, npn13G2L, npn13G2V). Resistors stay detailed. To keep the mesh small, an npn13G2's contacts and its Metal1 become one block each, and the vias between the same two metal shapes become one rectangle, with fill factors that keep their heat conductance. Every thermal run now also writes the temperature of each heat source (`thermal_sources.dat`) and a record of its heat sources (`thermal_sources.json`), see [thermal_model_files.md](file_formats/thermal_model_files.md).

### Changed

**SG13G2 stackups: `EMITTER_CONTACT` removed, the emitter windows are on `Cont`**  
The thermal-only layer `EMITTER_CONTACT` (GDS 322) was a copy of `Cont`. It is gone from `SG13G2_FEM_200um.xml` and `SG13G2_FEM_200um_passi3D.xml`; the KLayout plug-in's thermal export (0.7.0 and newer) draws an npn13G2's emitter windows on `Cont` instead. The thermal model is the same. Update the plug-in before you use the new stackups: with 0.6.0 or 0.6.1, the emitter windows are left out and an npn13G2 comes out about 8 % too warm. For a thermal export made before, gds2palace warns: export it again, or keep using the stackup it was made with.

**3D meshing of large thermal models no longer depends on chance**  
A whole-chip thermal model could mesh or fail depending on gmsh's random seed, the order of the polygons in the GDSII file, or the operating system (issue 136). The cause was gmsh's small random move of the surface nodes before the 3D step. gds2palace now makes the first 3D mesh without it; the line "3D mesh repaired at ... node(s)" that can follow is normal. Only when this mesh fails, it meshes again as before, with other random seeds. This holds for EM models too; their meshes can differ slightly from before. See [3D meshing without gmsh's random node move](thermal_whole_chip_models.md#3d-meshing-without-gmshs-random-node-move).

**Faster model building for large layouts**  
The shapes of each metal layer are now joined in 2D before they become 3D bodies. In a whole-chip thermal model, this step took 16 minutes before and takes about 4 now. The bodies are the same; the mesh can differ slightly.

**Via merging: vias with metal on one side only**  
Where a merged via array would connect different metal shapes, it is split per metal shape. Vias there that have a metal shape only above or only below (e.g. contacts without a stackup layer below them) stayed single; they are now merged too, per metal shape on that side.

### Fixes

**Zero-volume elements: another random seed before giving up**  
When a finished mesh had zero-volume elements, gds2palace stopped at once, although they often depend on chance (issue 134). It now meshes again with two more random seeds and stops only when the elements remain. In a thermal model, the message then says how many of them lie at metal edges that several layers share, and suggests a smaller `stacked_edge_refinement`. No retry helps where the mesh is much coarser than the conductors: use a finer mesh there.

**gmsh crash during 3D meshing**  
gmsh can crash in its 3D step, by chance like a failed mesh. On Windows, gds2palace now stops with a message that names the setting to run the model again with (`settings['mesh_random_seed']`); on Linux the process ends with a segmentation fault.

**ElmerGrid crash after a mesh with elements on a missing node**  
gmsh could write mesh elements on a node that the mesh doesn't have, and ElmerGrid then crashed without a message. gds2palace now repairs such a mesh.

## From 5 December 2026 (0.13.3, released on 7 December)

### New

**Fill factor correction for vias merged by gds_prepare_for_EM**  
gds_prepare_for_EM (1.10.0 and newer) and setupEM's Simplify GDS now store the fill factor of each merged via polygon in the GDSII file, as a property with the value `fill_factor=0.1770`. With `settings['fill_factor_correction']`, gds2palace uses it: a merged via keeps its fill factor without `merge_polygon_size`, and when vias are merged again at run time, its area counts with its fill factor. Before, such vias were solid metal (fill factor 1.0), and their conductance was too high by 1/fill factor, about 5 times for a typical TopVia2 array. Vias merged by an older gds_prepare_for_EM still have no fill factor; gds2palace prints a note, as before. In an inductor layout, the via metal from the stored fill factors matched the drawn vias inside the metal overlap within 2 % per layer (`util_gds_reader.py` 1.4.0).

### Changed

**PALACE_NP with the container too**  
The `run_palace` that the Linux and Windows installers write for the Apptainer container now takes the number of processes from `PALACE_NP`, else from a Slurm allocation, else the default chosen at installation, as the one for the pip package already did. For one run with 8 processes: `PALACE_NP=8 ./run_sim` (bash), `env PALACE_NP=8 ./run_sim` (any shell). Run the installer again once to get the new `run_palace`. `check_palace` then also compares 1 against 2 processes with the container.

### Fixes

**Thermal models: zero-volume elements at stacked metal edges**  
Where several layers have their edges on the same line, e.g. an octagon drawn identically on Metal3, TopMetal1 and TopMetal2, or a seal ring, a thermal model could stop with "mesh element(s) with zero volume" in the oxide between these edges (issue 131). Thermal models don't refine metal edges, so the coarse mesh left flat tetrahedra there. Whether it happened depended only on the order of the polygons in the GDSII file: in a 300 µm cut-out of a chip, 16 of 40 polygon orders failed. Thermal models now refine the mesh at such stacked edges, at any angle, to 5 µm (`settings['stacked_edge_refinement']`: a number sets the size, `False` turns it off). In the cut-out, none of 40 orders failed; the mesh had 5 to 7 times as many nodes, and the peak temperature changed by 0.03 %. EM models already refine all metal edges and are unchanged.

**3D meshing: another Delaunay try before HXT**  
When gmsh's 3D Delaunay leaves volumes without mesh ("Could not recover boundary mesh"), gds2palace now tries Delaunay again with another random seed (`Mesh.RandomSeed` 2, then 3) before it falls back to the HXT algorithm. A whole-chip thermal model (700 x 750 µm, 215,000 polygons) failed this way for one of five polygon orders of its GDSII file, every time; with seed 2 or 3 it meshed. The HXT fallback crashed the whole process inside gmsh there, without a message from gds2palace.

**Linux installer with tcsh or csh as the login shell**  
On servers where the login shell is tcsh or csh (common on RHEL), `setupEM`, `run_palace` and `combine_snp` were not found in a new terminal: the installer added the venv to the PATH only in `~/.profile`, which these shells don't read. The installer now also adds the PATH line to `~/.tcshrc` or `~/.cshrc` and names `activate.csh`, and `install_palace` prints the csh form of its PATH hint.

**Linux installer piped through curl | bash**  
Run as `curl ... | bash` without options, `install_gds2palace.sh` read the answers to its questions from its own text, so it used wrong settings and skipped some of its lines. Without a terminal it now asks nothing and uses the defaults, as with `--yes`.

## From 1 December 2026 (0.13.2, released on 5 December)

### New

**Linux installer without sudo**  
`install_gds2palace.sh` keeps the Apptainer container as the default. When there is no sudo, when Apptainer can't be installed, or when you decline its installation, it says why and installs Palace as the pip package [palace-solver](https://github.com/benvial/palace-solver) instead; `--palace pip|apptainer` chooses on purpose. Without `python3-venv`, or with a system Python older than 3.10, and without sudo, it installs uv into `~/.local/bin` and makes the venv with uv's Python 3.12. The pip route runs `python -m gds2palace.scripts.install_palace`: it checks the machine (glibc 2.28 or newer, the system library libatomic), writes `run_palace` with the number of cores from `PALACE_NP` or a job scheduler, and runs the smoke test. The installation ends with `Palace <version> is ready` and how to switch to the container later. `pip install "gds2palace[palace]"` installs palace-solver together with gds2palace (Linux only). See `scripts/install_linux/README.md`.

**Palace smoke test: check_palace**  
`python -m gds2palace.scripts.check_palace` checks a Palace installation. It solves a small thru line that ships with the package (a 0.16 MB mesh, two frequencies) through `run_palace` and `combine_snp`, the same chain as a real model. It compares 1 against 2 MPI ranks where the wrapper takes them from `PALACE_NP`, compares the S-parameters with stored values from Palace 0.20.0 (with another Palace version, a difference is reported as a version effect, not a failure), and checks the physics of the line and the Touchstone conversion. It prints the differences and the run times and ends with `Palace <version> is ready`, or names what failed. Use it before the first model on a new machine, and when a model fails: if the check passes, the problem is in the model. Needs `run_palace` on PATH and scikit-rf. See "Check the Palace installation" in `scripts/README.md`.

**Elmer smoke test: check_elmer**  
`python -m gds2palace.scripts.check_elmer` checks an Elmer FEM installation the way `check_palace` checks Palace. It finds ElmerGrid and ElmerSolver as gds2palace does (`ELMER_HOME`, else PATH) and solves two small models that ship with the package: a thermal model (the heat that leaves through the backside must equal the input power, the peak temperature must match the stored value) and the thru line of the Palace check in Elmer's EM mode (S-parameters against stored values, physics, Touchstone conversion), the latter also on 2 MPI processes when `mpiexec` or `mpirun` is found. It names an Elmer build without MUMPS, which Elmer EM models need. `--thermal-only` for thermal use. See "Check the Elmer installation" in `scripts/README.md`.

**System library check**  
`python -m gds2palace.scripts.check_system_libs` lists the system libraries that are missing on a Linux machine, with the one-line install command for the administrator (Debian/Ubuntu or RHEL/Rocky). gmsh needs about ten X11 and OpenGL libraries even without a window (libGLU, libX11, libXrender, libgomp and others): without them, gds2palace can't create models on that machine. The setupEM window needs about 25 more; the Palace solver needs none. The Linux installer runs the check after installing setupEM.

**Thermal models: the npn13G2 emitter's path into Metal1**  
The SG13G2 stackups have a new thermal-only layer, `EMITTER_CONTACT` (GDS 322): an npn13G2's emitter windows as a tungsten via from the silicon to Metal1, the emitter's direct connection that IHP's LVS deck describes. With it, the thermal resistance of an npn13G2 with 8 emitters comes within 1 % of the PDK's transistor model (8 % above without it). The KLayout EM Export plug-in's thermal export draws it. EM models are unchanged. See "Transistors" in `XML_stackup/latest/IHP/README.md`.

**palace_summary.py: GMRES iterations per solve**  
`palace_summary.py` (and the MCP server's `summarize_results`) now prints the average number of GMRES iterations per linear solve, from `palace.json`, and an AMR run has it as a column. Above 100 it warns: gds2palace's models need 10 to 40 (median 17 in 59 runs of the examples), and solves that reach `settings['solver_maxits']` stop without convergence. If the run has no `ComplexCoarseSolve` (models from before gds2palace 0.8.0, or `settings['complex_coarse_solve'] = False`), the warning suggests turning it on: a 200-300 GHz dipole needed 319 iterations and 6 h 40 min without it, and 31 to 36 iterations with it. See "Show simulation log / report" in `scripts/README.md`.

**Date of the last change in the IHP stackups**  
The stackups in `XML_stackup/latest/IHP` end their file description with the date of their last change, e.g. `Last changed: 2026-12-01`, and setupEM shows it with the description. The Stackup Editor of setupEM and gds2openEMS updates it on every save. See "Header comments" in `doc/XML_stackup_format/XML_stackup_format.md`.

**Reference tests for Palace (for maintainers)**  
`python -m pytest tests -m palace` solves three stored reference meshes (the smoke line, the L_2n0 inductor and the rfcmim capacitor, in `tests/golden/palace/`) with the installed Palace and compares with stored results, within 5e-3 dB and 0.05 degrees. Run it before accepting a new Palace version. Skipped without `run_palace`, and not part of the default test run. `UPDATE_GOLDEN=1` stores the results of a new Palace version. Measured: Palace 0.19.0 is within 6e-4 dB of 0.20.0 on these models; 0.18.1 differs by 0.09 dB in |S11| on the smoke line.

### Changed

**gds2palace loads gmsh only when a model is built**  
`import gds2palace` no longer loads gmsh; the modules are loaded on first use. So the result and check tools (`python -m gds2palace.scripts.check_system_libs`, `check_palace`, `palace_summary`, `combine_extend_snp`) and `stackup_reader` start on a Linux machine without the X11 and OpenGL libraries that gmsh needs, and `check_system_libs` can name the missing ones instead of failing with "libGLU.so.1 not found". Model scripts are unchanged: `from gds2palace import *` gives the same names as before, and without gmsh's libraries it stops at that line, as before.

**combine_snp: older models use the installed gds2palace**  
A model written before gds2palace 0.10.0 has no `combine_extend_snp.py` of its own. For such a model, `combine_snp` now runs the one of the gds2palace in the venv (`python -m gds2palace.scripts.combine_extend_snp`), which is updated with gds2palace. Before, it ran a copy in `~/scripts`, or one the Linux installer had downloaded from GitHub once, which stayed old. This applies to `scripts/combine_snp` and to the `combine_snp` that the Linux installer writes; re-run the installer or update your own `combine_snp` to get it. Under WSL, `install_palace_wsl.sh` keeps a downloaded copy, because its helper venv has no gds2palace. Newer models are not affected: they always use their own copy.

**Port walls: the standards are solved at the model's own frequencies**  
The two calibration standards of a port wall now use the model's sweep (adaptive or not) and its points, instead of ten fixed frequencies. A line needs only a few samples of an adaptive sweep, and the calibration has the port and the line at every frequency of the model, without interpolation. For a zero-length thru (880 µm line, 50 GHz) the standards solve in about half the time and the residual is -67 dB instead of -58 dB; an rfcmim capacitor to 180 GHz is unchanged below 120 GHz, with standards 1.4 times faster. Existing models solve their standards once more.

### Fixes

**Elmer models with many surface groups**  
In an Elmer model with more than about 1000 surface groups, e.g. a thermal model with via arrays not merged, ElmerGrid ignored the names of the volumes created last, so the dielectrics and heat sources lost their materials and heat without an error. Volumes and surfaces are now numbered separately in Elmer models. A model that still has more volumes or surfaces than ElmerGrid can name stops with a message. Palace models are unchanged.

## 30 November-2026

gds2palace 0.13.1, released on 30 November.

### New

**The agent guide ships with the package**  
`AGENTS.md`, the guide for AI coding agents that write model scripts, is now part of the pip package, so it matches the installed version and can be read offline. `utilities.get_agents_guide_path()` returns its path. The gds2palace MCP server reads it from there.

## 22 to 29 November-2026

gds2palace 0.13.0, released on 29 November. It includes the changes of the unreleased 0.12.1.

### New

**Ready-made container image for Palace 0.20.0**  
`apptainer pull palace_0200.sif oras://ghcr.io/volkermuehlhaus/palace_0200:latest` downloads Palace 0.20.0, for all Intel processors since 2013 and all AMD processors since 2017. The install scripts for Linux and Windows (WSL) now install this image. The Palace 0.18.1 image is still available (`--palace-version 0181`). See `doc/building-palace-apptainer.md`.

**Overlapping materials with Priority**  
Dielectric blocks in the stackup may now overlap, e.g. mold compound drawn over a die. `Priority` sets which material is used where they overlap: the higher number wins. Existing stackups give the same models as before. See "Priority: overlapping volumes" in `doc/XML_stackup_format/XML_stackup_format.md`, with examples.

**Thermal simulation: different thermal conductivity lateral and vertical**  
A material can have one thermal conductivity in the lateral directions (x, y) and another one vertically (z), e.g. a laminate. See "Direction-dependent thermal conductivity" in `doc/XML_stackup_format/XML_stackup_format.md`.

**Datatype per stackup layer**  
A `<Layer>` in the stackup can name the GDS datatype it is read from, e.g. `Layer="68" Datatype="20"`. A metal and a keepout can then share one GDS layer number, and a script with `purposelist=[0]` still reads the right shapes. Layers without a `Datatype` are read as before. See "Datatype" in `doc/XML_stackup_format/XML_stackup_format.md`.

**Limits for stackup variables**  
A stackup variable such as the chip thickness can have a minimum and maximum, or a list of allowed values. A value outside them stops the model setup with a clear message. See "Allowed values" in `doc/XML_stackup_format/XML_stackup_format.md`.

Stackup files that use these new features are marked `schemaVersion="3.2"`. Older gds2palace versions print a warning and ignore the new features.

**Thermal simulation: heat flux and temperature gradient**  
`settings['heat_flux_output'] = True` also writes the heat flux (W/m²) and the temperature gradient (K/m) to the result file, e.g. to show the heat flow as arrows. The result file gets about 50 % larger.

**Thermal simulation: heat flow per constant-temperature boundary**  
Every thermal model now writes `thermal_heatflow.dat`: the heat flow through each constant-temperature boundary, in W. It shows where the heat goes when a model has several heat sinks. The heat flows always add up to the input power, so they don't tell whether the mesh is fine enough. `python -m gds2palace.scripts.thermal_summary <path>` prints the min/max temperature and the heat flow per boundary.

### Changed behaviour

- Thermal models: two heat sources or constant-temperature boundaries on the same GDS layer now stop the model setup with a message. Before, only the first one was built and the other was left out without notice. Each heat source and each boundary needs its own GDS layer.
- A misspelled attribute in a stackup file, e.g. `DataType="20"` instead of `Datatype="20"`, now gives a warning that names the attribute and the closest known one. Before, it was ignored without a message, and the layer was read from the wrong datatype.
- The SG13G2 stackups `SG13G2_FEM_200um.xml` and `SG13G2_FEM_200um_passi3D.xml` have a minimum of 25 µm for `total_thickness`. A smaller value stops the model setup with a message. The models are the same as before.
- The Palace log is shorter: `config.json` now has `"Verbose": 2` instead of 3. With Palace 0.20, level 3 printed a long report of the direct solver for every solve. The log still shows the progress, the iterations of every solve and all warnings. For the old output, set `"Verbose": 3` in `config.json`.
- A mesh with zero-volume elements now stops the model build for Palace models too, with the location of these elements, and no mesh file is written. Before, this was only a warning for Palace models, and Palace then failed with a message that did not point to the mesh ("STRUMPACK factorization failed" or "requires a finite, nonzero real operator diagonal"). The message now also names layers with a larger mesh size from `refined_cellsize_override`. Typical cause: a mesh size of several µm at shapes with much smaller steps or gaps. Use a finer mesh there.
- `read_gds()` prints a note when the layout has shapes on the layer number of a stackup layer that are not read, e.g. fill shapes on another datatype. `purposelist` can be left out for datatype 0.
- Thermal simulation: two metal or via bodies may now touch, e.g. a contact passing through resistor poly; heat flows across the shared face. A resistor's unheated poly heads can be drawn on `HEAT_RESISTOR` (see "Thermal-only layers" in `XML_stackup/latest/IHP/README.md`). EM models still stop with "touches another conductor layer".
- When gmsh has to use its second 3D meshing method (HXT), the message now says that this can take several minutes for models with thin layers of large area. It is not a hang.
- Thermal models solve more reliably: the default solver setting was changed, and models that stopped because the solver did not converge now run. If one still fails, set `settings['iterative'] = False` (0.12.1).
- Elmer EM: `settings['order'] = 3` runs as order 2, with a warning; before, it ran as order 1 without a message. The new `doc/EM_model_limitations_Elmer.md` lists the differences between Elmer and Palace models (0.12.1).
- Stackup reader, stricter checks: a layer with equal `Zmin` and `Zmax` is a sheet, also when the numbers are written differently (`"0.4"` and `"0.40"`); a negative `<Substrate Offset>` shifts the layers down instead of being ignored; two layers with the same name, or two table points at the same temperature, stop with an error (0.12.1).

### Fixes

- Where shapes are merged when the layout is read (via arrays with `merge_polygon_size`, derived layers), a hole of the merged shape could come out filled: the geometry library (gdstk 1.0.2) returned it as a separate polygon in some unions of many shapes, and that polygon became metal. Found on a Metal1 plane with a cut-out around transistors. The same fix is in gds2openEMS and gds_prepare_for_EM 1.9.1.
- Thermal models with the iterative solver (the default): the solver now stops at a tolerance of 1e-10 instead of 1e-7. With 1e-7, the heat flow through the constant-temperature boundaries could add up to a few percent less than the input power (0.4 % on an interposer model), and the temperatures were slightly low. The run time is the same.
- Thermal simulation: a constant-temperature boundary drawn as several polygons used only the last polygon.
- Thermal simulation with MPI (`ELMER_MPI_THREADS` above 1): there was one result file per process and no `thermal_results.dat`. There is one file again.
- Creating an Elmer model crashed when `ElmerGrid` was not found. Now the model files are written, and a note gives the command for the mesh conversion (0.12.1).
- Thermal example: `BACKSIDEGND` in `SG13_interposer_thermal_typicalvalues.xml` had its Zmax below its Zmin. The temperatures don't change (0.12.1).

## 22 November-2026

gds2palace 0.11.1 and 0.12.0

### New

**Tube ports** (0.12.0)  
A via port drawn as a box instead of a line becomes a tube port: the four side walls of the box, as one port. Use it where the port stands for a real conductor, e.g. a copper pillar between two chips that are simulated separately and joined at the pillars. Palace only.

**Example: two stacked chips split at the copper pillars** (0.12.0)  
`more_examples/chiplet_split_at_pillars`: a die flip-chip mounted on an interposer, simulated as two models cut at half pillar height and joined with scikit-rf. The joined result agrees with the one-model reference within 0.03 in |S| up to 100 GHz.

### Changed behaviour

- A via port shape whose short side is more than 10 % of its long side is now a tube port; before, it gave one sheet along its edge. Via ports drawn as lines are unchanged. `combine_snp` doesn't de-embed tube ports (0.12.0).
- Port walls: the calibration standards are solved at ten frequencies instead of four. A shifted reference plane is more accurate, mainly at low frequency. The standards take longer to solve, and results of models with port walls change slightly (0.11.1).

### Fixes

- A model without air on all four sides (`air_around` 0 on xmin, xmax, ymin and ymax) lost the air above or below the stack (0.11.1).

## 19 November-2026

gds2palace 0.11.0

### Changed behaviour

- **gdstk instead of gdspy:** layouts are read with [gdstk](https://github.com/heitzmann/gdstk) instead of gdspy, which is no longer maintained and could hang. `pip install gds2palace` installs it, and results are the same. The examples that build layouts with gdspy need `pip install gdspy`.
- **The cell read without a cell name:** with `cellname=""`, `read_gds()` reads the top-level cell with the largest bounding box, never KLayout's `$$$CONTEXT_INFO$$$`. Before, it read the first top-level cell in the file. gds_prepare_for_EM 1.8, gds2openEMS, setupEM and the MCP server use the same rule.

### Fixes

- Via array merging (`merge_polygon_size > 0`) cut merged vias open where a via array surrounds an opening, e.g. a guard ring of contacts.

## 15 November-2026

gds2palace 0.10.7

### Changed behaviour

- **The frequencies that replace DC:** with `fstart = 0`, gds2palace simulates two low frequency points instead of 0 Hz, normally 10 and 20 MHz. For a mesh finer than 0.5 µm they are now higher (e.g. 25 and 50 MHz at 0.2 µm), because Palace can fail at very low frequency on such a fine mesh ("SuperLUSolver: Found a singular matrix"). See the FAQ, "Why can't I simulate at 0 Hz, and how is DC handled?".

### Fixes

- The `_dc` Touchstone file keeps all simulated frequency points and only adds the 0 Hz point in front. Before, the simulated points were replaced by interpolated values on a uniform frequency grid.

## 13 November-2026

gds2palace 0.10.5 and 0.10.6

### New

**Example: port walls step by step** (0.10.6)  
`more_examples/calibrated_boxwall_ports`: guide to port walls on an rfcmim capacitor, compared with the PDK model.

### Fixes

- Port walls with a reference plane shift or a port wall extension: R and Q at low frequency (below fstop/20) were wrong, because too little of the feed line's resistance was removed. Example: an rfcmim capacitor with two 35 µm feed lines showed a series resistance of 0.74 Ω at 0.01 GHz instead of 0.25 Ω. Write the model again to get the fix (0.10.6).
- Port walls with the conformal passivation stackup (`SG13G2_FEM_200um_passi3D.xml`): a model with a line that ends at the layout edge stopped with "port wall ... has no port" (0.10.5).

## 12 November-2026

gds2palace 0.10.3 and 0.10.4

### New

**User's guide: chapter "Dielectric loss modelling" redone** (0.10.4)  
With accurate conductor loss, a SiO2 loss tangent of about 0.015 explains most of the measured line loss from 20 to 110 GHz. The supplied stackups stay lossless. New section on the loss of the silicon substrate.

### Changed behaviour

- On Linux without a display (ssh, container, batch job), the model is built without the gmsh window, as with `settings['no_gui'] = True`. Before, the script stopped with "Can't open display" (0.10.4).
- `combine_snp` has `--help` and `--version`, and takes the folder to search as an optional argument (0.10.4).

### Fixes

- Layouts with cutouts: model generation could stall without a message (0.10.4).
- A metal strip that reaches into a cutout could be missing in the model, e.g. a feed strip into a slot of a ground plane (0.10.3).

## 11 November-2026

gds2palace 0.10.2

### New

**`settings['wall_extension']`**  
Continues the layout's cross-section outward to the wall, on a side that is not a port wall, e.g. `{'xmax': 2000}`. setupEM uses it for the pieces of a split region.

### Changed behaviour

- Faster Palace runs without adaptive mesh refinement, with the same S-parameters. Example: a Butler matrix with 8 ports at one frequency took 254 s instead of 507 s.
- Port walls with several lines: the calibration standards are shorter and valid to higher frequency. Their length now follows the largest group of coupled lines instead of all lines on the wall.

### Fixes

- A via port in the plane of a PEC wall was shorted by the wall, with no message. The model is no longer written, and the error names the port and the side.
- Port walls: next to a wall with a `port_wall_extension`, the metal in the standards ended at the layout edge instead of at the extended wall.

## 10 November-2026

gds2palace 0.10.0

### New

**Port walls: calibrated de-embedding of ports at the layout edge**  
A box side set to `'PORTWALL'` in `settings['boundary']` is a PEC wall at the layout edge, which is the ground of the ports there. These ports are removed from the result by calibration, instead of an estimated port inductance. New settings: `reference_plane_shift`, `deembedding_length`, `port_wall_extension` and `deembedding = 'none'`. See "Calibrated de-embedding at port walls" in the user guide.

**Margin per side**  
`settings['margin']` can be a list `[margin_xmin, margin_xmax, margin_ymin, margin_ymax]`.

**Stackups: target layers for heat sources**  
The latest IHP stackups have `HEAT_TRANSISTOR` (the top 40 nm of Activ) and `HEAT_RESISTOR` (polysilicon on the field oxide). With `Activ` as the target, heat sources were too thick and came out too cool. See "Thermal-only layers" in `XML_stackup/latest/IHP/README.md`.

### Changed behaviour

- Every model's `_data` folder holds its own `combine_extend_snp.py`, and `combine_snp` runs that copy. Update your `combine_snp` once from `scripts/`.
- A negative margin stops with an error. A conductor, via or sheet layer that reaches an absorbing boundary gives a warning.

### Fixes

- A conductor that reaches the simulation boundary (margin and `air_around` both 0 on that side) stopped Palace with the `surface` conductor model. See "Conductors at the simulation boundary" in the user guide.
- Thermal simulation: a heat source that partly overlaps another volume lost its mesh refinement.
- A model whose metals are all sheets stopped with a gmsh error.

## 5 November-2026

gds2palace 0.9.4

### New

**Thermal simulation: powers from a circuit simulation**  
`util_thermal_map` puts the powers from a circuit simulation onto the heat sources of a thermal export from the KLayout EM Export plug-in, by instance name. Command line: `python -m gds2palace.util_thermal_map <name>_thermalmap.json powers.csv <name>.tsimcfg`. setupThermal's **Load powers...** uses it.

**Thermal simulation: mesh size per heat source**  
`refined_cellsize_override` now works for thermal models: a heat source (e.g. `['source_205', 0.25]`) or a metal layer gets its own mesh size.

### Changed behaviour

- Thermal simulation: the mesh around a heat source grows more slowly with distance. Before, it grew too fast for small mesh sizes, and the temperature rise came out too low. Models get more elements.
- Stackups (`XML_stackup/latest/IHP`): Activ's thermal conductivity is the silicon table `Si_vs_T_IHP` instead of a constant 50 W/m·K. Thermal models of devices come out cooler; EM models are unchanged.
- Elements of zero or negative volume are reported after meshing: an error for Elmer models, a warning for Palace. A failed ElmerGrid mesh conversion stops with an error.

### Fixes

- Thermal simulation: a temperature-dependent thermal conductivity (`ThermalConductivityTable`, e.g. silicon) was taken at 0 K, so temperatures came out too low. The thermal example gives a temperature rise of 48.0 K instead of 39.7 K. Models with constant thermal conductivities are unchanged.
- Thermal simulation: a heat source inside a conductor of its target layer (e.g. an npn emitter in `Activ`) stopped the model.

## 31 October-2026

gds2palace 0.9.3 and 0.9.4

### New

**Multielement ports** (0.9.3)  
Several shapes on one port layer now make one port, with the shapes in parallel and the given Z0 for the whole port. Use it for a terminal that is spread over several strips, e.g. the source fingers of a multi-finger transistor. Before, only the last shape became the port. Palace only.

**Documentation: IHP SG13G2 PDK resistors as sheets** (0.9.3)  
The sheets have the drawn size and the nominal sheet resistance; rhigh and rppd come out about 10 % below their PDK value, rsil within about 2 %. See "Accuracy of IHP SG13G2 PDK resistors as sheets" in the user's guide.

### Fixes

- A GDS layer used by several stackup layers (e.g. a MIM top plate and the dielectric below it) was read once per stackup layer, so its polygons were in the model several times. The current IHP stackups have no such layers (0.9.4).

## 22 October-2026
gds2palace 0.9.2

**New features**  
The result tools `combine_extend_snp.py` (Palace results to Touchstone) and `palace_summary.py` (run summary: unknowns, run time, peak RAM, AMR error) are now installed with the pip package, as `gds2palace.scripts`: `python -m gds2palace.scripts.palace_summary <path>` and `python -m gds2palace.scripts.combine_extend_snp`. They need scikit-rf (`pip install scikit-rf`), which gds2palace does not install. `utilities.get_scripts_dir()` returns their folder. The files in `scripts/` are unchanged, so the Linux install script still downloads them from there.

**Documentation**  
User's guide and AGENTS.md: a via port drawn as a box with an area becomes a sheet along the box's left edge (xmin, if it is taller than wide) or bottom edge (ymin), as the code has always done; the documentation said "along its center line". Draw via ports as lines.

## 18-20 October-2026
gds2palace 0.9.1

**New features**  
A pre-built Apptainer image for Palace 0.18.1 is now available: `apptainer pull palace_0181.sif oras://ghcr.io/volkermuehlhaus/palace_0181:latest`. It is compiled for a common processor level (`x86_64_v3`, AVX2), so it runs on all Intel processors since 2013 and all AMD processors since 2017. The Linux and Windows install scripts now download this image by default; `--palace-version 016` still gives the 0.16 image. The generated `run_palace` script now calls `apptainer -q`, which hides Apptainer's info messages.

The latest IHP stackup files (`SG13G2_FEM_200um.xml`, `SG13G2_FEM_200um_passi3D.xml`, `SG13CMOS5L_200um.xml`) are now installed with the pip package, so a model no longer needs a copy of the repository. `utilities.get_stackup_path('SG13G2_FEM_200um.xml')` returns the full path of one; `utilities.get_stackup_path()` without an argument prints the stackup folder and the available files. Legacy stackups are not included.

**Fixes**  
For very long polygon edges, mesh refinement along the conductor edges is more robust now.

`scripts/combine_extend_snp.py`: with different port impedances, the Touchstone option line now has one Z0 per port, in port order (ports with the same Z0 as port 1 were left out before).  

**Documentation**  
[`building-palace-apptainer.md`](building-palace-apptainer.md) and [`building-palace-spack.md`](building-palace-spack.md) are rewritten for end users: simple steps for Palace 0.18.1, an explanation of each tool, and a table of problems and solutions. Both end with technical notes for AI agents. The Apptainer guide explains how to build an image that runs on other computers: without a fix for libCEED, which always compiles for the build computer's processor, a self-built image can stop with `Illegal instruction` on other computers.

New study [`amr_conformal`](../more_examples/mesh_convergence/mesh_convergence_D-band_balun/amr_conformal/README.md) on the D-band balun: conformal vs. nonconformal AMR, `UpdateFraction`, and AMR at a single frequency followed by one full sweep on the saved mesh.

## 15-17 October-2026
gds2palace 0.9.0

**New features**  
`settings['conductor_model']` chooses the conductor model in one setting: 
- `'surface'` (default, unchanged behavior), 
- `'solve_inside'` (conductors as volumes, the former `filled_metals = True`) or  
- `'solve_inside_skin'` (volumes with skin layers, new).  

This replaces `settings['filled_metals']`, see "API changes".  

`'solve_inside_skin'` splits each conductor into thin layers along all its faces plus a core, so that the mesh has thin cells next to the conductor surface (where the skin effect puts the current) while the cell size along the surface stays at `refined_cellsize`. See "Accuracy at high frequency" in the user's guide, chapter "Conductor loss modelling".

New study [`more_examples/conductor_models`](../more_examples/conductor_models/README.md): accuracy and cost of the three conductor models on six SG13G2 structures and straight lines, against the most accurate earlier results and, for L6n2, the measurement.

Each study in `more_examples/mesh_convergence` was extended, to cover the conductor model also. This compares the three models on five SG13G2 structures: at a 2 µm mesh, the peak Q of coils on TopMetal1/TopMetal2 (2-8 µm traces) is 18-30 % too high with `'surface'`, 4-8 % too low with `'solve_inside'` and 2-3 % too low with `'solve_inside_skin'`, relative to `'solve_inside_skin'` at 1 µm.


**Documentation**  
Chapter "Conductor loss modelling" of the user's guide: the `z_thickness_factor` section is removed (with the L2n0 and microstrip tests and the Palace code walk-through), and so is the section "Transmission line compared with openEMS and measurement", which compared it with the full side wall thickness; the setup of that line and its measurement is now described in chapter "Dielectric loss modelling", `conductor_model` is the recommended choice. New section "Choosing the conductor model" with the errors and run times of the three models, and a table of what the errors mean for typical designs (VCO phase noise, insertion loss of LNA input matches and baluns, MIM capacitor Q, line loss). The same tables are in the FAQ. The code examples no longer set `z_thickness_factor`.

New section "Accuracy at high frequency" in chapter "Conductor loss modelling" of the user's guide. It also describes a limitation of the surface impedance model that was not documented: thin conductors that carry current on one face only, e.g. a Metal1-Metal5 ground plane under a line, get up to twice their real loss (line resistance of `palace_line_viaport.py` 21-41 % too high).

Run times of the conductor models in the user's guide ("Choosing the conductor model") and the FAQ now come from the conductor model study, which ran all models on one machine, one run at a time: relative to `'surface'`, `'solve_inside'` takes 1.25-1.7x and `'solve_inside_skin'` 1.5-3.5x the run time on coils and baluns at a 2 µm mesh. The earlier values (0.7-2.7x and 1.5-4.7x) came from machines shared with other runs.


**API changes**  
`settings['filled_metals']` is replaced by `settings['conductor_model']`. Existing scripts keep working: `filled_metals = True` is the same as `conductor_model = 'solve_inside'`, `False` the same as `'surface'`, with the same results, and the model script prints a note. Giving both settings with different meanings stops with an error. setupEM writes `conductor_model` from its next version on.

`settings['z_thickness_factor']` (thickness factor for the side walls of surface impedance conductors) is removed. It also changed the side wall impedance well into the skin effect regime, and the full thickness was closer to openEMS and measured data. A script that sets it to a value other than 1 gets a warning, and the full thickness is used, so its results change. The examples `palace_balun_mesh5.py` (gds2palace) and `palace_rfcmim.py`, `palace_demo_line.py`, `palace_balun_mesh2.py` (setupEM) used 0.33. For accurate conductor loss, use `conductor_model`.

All faces of a surface impedance conductor (top, bottom and side walls) are now one physical group, e.g. `TopMetal2_1`, instead of a horizontal and a vertical group (`TopMetal2_1_xy`, `TopMetal2_1_z`): without `z_thickness_factor`, both groups got the same conductivity and thickness. The mesh and the results are unchanged; only the group names in the mesh file, the Palace config and the Elmer input change, which matters for scripts or Paraview states that refer to the old names. The same applies to the lateral faces of vias in Elmer thermal models (`TopVia2_1` instead of `TopVia2_1_z`).

**Bugfixes**  
Conductor faces of surface impedance models were sorted into horizontal (`_xy`) and vertical (`_z`) groups by a normal computed from their boundary vertices, which gave a wrong or zero normal when a face was split, e.g. by a port: in a single-turn inductor, 68 % of the side wall area ended up in the horizontal group. Now the normal of the planar CAD face is used. This only mattered for `z_thickness_factor` other than 1, which is removed in this version (see above): before, only part of the side walls got the reduced thickness.

Reading a GDSII file printed "WARNING: could not auto-repair 2 invalid polygon(s)" for via ports drawn as a zero-width line (e.g. layers 201/202 in `workflow/line_simple_viaport.gds`), although the port works and nothing was changed. The check for self-intersecting polygons now only looks at layers that are meshed as solids (stackup metals and vias, dielectric boundary layers, derived layers), not at port and marker layers. Polygons that need repair are repaired as before.

## 12 October-2026
**Bugfixes**  
Port de-embedding in `combine_extend_snp.py` (the `_deembedded.sNp` and `_dc_deembedded.sNp` files) put the negative inductance of all ports in series at port 1, and nothing at the other ports. For a 2-port with 2.2 pH per port, port 1 was reduced by 4.4 pH and port 2 was not de-embedded at all; for a 3-port, port 1 got the sum of all three values. Now each port gets its own value, in port number order. The raw `.sNp` and the `_dc.sNp` files were not affected. De-embedded files created with earlier versions should be created again by running `combine_extend_snp.py` again. Thanks to Gianluca Simone and David Lurz (FAU) for finding and reporting this bug.

A second fix to the same port de-embedding: when `port_information.json` had no geometry data for a port, the values of the following ports moved up by one port (for a 3-port without data for port 2, port 2 got the value of port 3 and port 3 was not de-embedded). Each port now gets the value for its own port number, and a port without geometry data is not de-embedded. The de-embedding circuit is now built with scikit-rf's `Circuit` (named, explicit connections), as recommended by the scikit-rf maintainers, instead of chaining `connect()`.

## 7 October-2026
**Bugfix**  
gmsh's 3D Delaunay meshing can fail with "Could not recover boundary mesh: error 2", for example for a large `LBE` cavity or a `BACKSIDEGND` sheet that covers only part of the substrate bottom. Mesh generation now retries with gmsh's HXT algorithm in that case and prints a note. Models that mesh with Delaunay are not changed. If HXT also fails, model creation stops with an error instead of writing an incomplete mesh.

## 4 October-2026
**Documentation**  
The PDF user's guide is now generated from the Markdown user's guide [`userguide_md_format/gds2palace_workflow_userguide.md`](userguide_md_format/gds2palace_workflow_userguide.md), which is the only source from now on: `python doc/pdf_build/build_userguide_pdf.py`, see [`pdf_build/README.md`](pdf_build/README.md). A GitHub workflow builds the PDF when the guide changes and attaches it to each release.

The Markdown user's guide now includes the content that was only in the PDF so far: the surface impedance calculation in chapter "Limits of conductor loss calculation", the all-in-one installation script for Linux, and `filled_metals` in "What's New". Screenshots of code, XML stackup and Palace configuration excerpts are replaced by text (code blocks), so they can be searched and copied. All other figures have captions, broken links are fixed, and the `no_gui` example shows the current setting name.

## 2 October-2026
**Bugfixes**  
Via array merging (`merge_polygon_size > 0`) could short different metal shapes: closely spaced via arrays that connect different metal shapes above or below merged into one via. Now a merged via region that touches more than one metal shape above or below is built again: its vias are grouped by the metal shapes they connect, each group is merged on its own and clipped to the overlap of its metal shapes. The metal layers above and below each via layer come from the XML stackup. Vias without metal above or below stay unmerged. Merged vias that do not connect different metal shapes are not changed, so models without this problem give the same results as before.

Elmer thermal models failed with the [latest IHP stackups](../XML_stackup/latest/IHP/README.md) when the layout had shapes on `SUBGND` (250), `BACKSIDEGND` (251) or `REF_FOR_TRANSISTOR` (300), or when a constant temperature boundary used `BACKSIDEGND` as its target layer: these layers use the `PEC` material, which was rejected for thermal models ([issue #67](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/issues/67)). Now thermal models ignore `PEC` sheet layers, in the same way as the resistor sheets, and a `PEC` layer can be the target of a constant temperature boundary. The same stackup file now works for EM and thermal models. `PEC` vias and conductor volumes, and heat sources with a `PEC` target layer, use the thermal properties of copper (401 W/m·K at 300 K, CRC Handbook) in thermal models, because `PEC` itself has no thermal conductivity. With `fill_factor_correction`, a merged `PEC` via array scales this value by its fill factor, like any other via material.

A heat source whose target layer has zero thickness (a sheet layer, `PEC` or resistor) now stops with a clear error message. Before, it failed with a gmsh "Degenerate box" exception.

Elmer thermal models failed with `SG13G2_FEM_200um_passi3D.xml` when TopMetal2 encloses an area, e.g. a ring or a heat spreader with openings: thermal models build all metals as volumes, and TopMetal2 then cuts the thin `Passive` layer into separate pieces, which stopped the model with an `AssertionError` ([issue #68](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/issues/68)). Now all pieces of a dielectric keep its name and material.

A heat source can now have several polygons on its GDS source layer. Before, a second polygon stopped the model with `KeyError`. Overlapping or touching polygons of a source are merged into one volume. All volumes of a source share its power: the given power is the total for that source, not the power per polygon.

## 30 September-2026
**New features**  
`settings['complex_coarse_solve']` is a new gds2palace option, **enabled by default now**: Palace's sparse direct coarse solver now factorizes the full complex system instead of only its real part. **In many cases, this new setting will result in faster simulation.**  

Models that already converged without this new option give identical results with it, in about the same or less time (up to 2.7x faster for an inductor at 5 GHz). The cost is peak RAM, which depends on the model: 1.0-1.6x at order 2 and 1.5-1.9x at order 1 in these test cases. The setting doesn't depend on `filled_metals`: both failures above used surface impedance metals. Set it to `False` only if a model doesn't fit into memory, and then check the Palace output for `did NOT converge`.

Before, the Palace's own default (real part only) was used, so that absorbing boundaries, port resistances and losses were missing from the preconditioner. Some models did not converge at some frequencies, and got wrong S-parameters there:
- a D-band grounded CPW line (110-170 GHz, order 1) needed 176-437 iterations and failed at 170 GHz. With the new default it converges in 1 iteration per frequency (14-31 at order 2), 3.5-6x faster, with identical S-parameters.
- an inductor failed at 2.4 GHz, while the same model converged at 0.1 and 10 GHz. Its inductance came out as 1.1 nH instead of 2.5 nH. With the new default it converges in 1 iteration and runs 3.6x faster.


`settings['solver_maxits']` (default 400) and `settings['solver_tol']` (default 1e-6) make the Palace linear solver's iteration limit and tolerance configurable; both were hardcoded before.

**Bugfixes**  
The dielectric loss tangent (`DielectricLossTangent` in the XML stackup) was no longer written to the Palace model since the mesh redesign in v0.4.1, so all dielectrics were simulated as lossless. This is fixed: dielectrics with a non-zero loss tangent get Palace's `LossTan` again. The IHP SG13G2 stackups use lossless dielectrics and are not affected; lossy PCB substrates (e.g. RO4003, RO4350B) are.

**Examples and documentation**  
The [L6n2 inductor study](../more_examples/measured_vs_simulated/more_accurate_models_L6n2_v2/README.md) was rerun with `complex_coarse_solve` on the same meshes: identical results, and all 8 frequency sweeps took 1h 59m instead of 3h 43m, with the 1 µm reference model at 35 minutes instead of 74. The [original study](../more_examples/measured_vs_simulated/more_accurate_models_L6n2/README.md) stays available for comparison.

## 25-26 September-2026
**XML stackup files moved to separate folder**  
The stackup files are moved from the workflow folder to a separate XML_stackup folder, with a clear separation between legacy stackups (for compatibility) and latest stackups (recommended for new models).

**Examples and documentation**  
New [study on getting most accurate models for a 6nH octagon inductor](../more_examples/measured_vs_simulated/more_accurate_models_L6n2/README.md), with comparison to measured data. Besides the `filled_metals` option, this study also covers two other new features for improving accuracy: 
- via array merging gets a compensation factor for **accurate effective cross section** and
- **conformal (non-planar) dielectric** above TopMetal2 is modelled by a modified stackup.

All mesh convergence studies in the more_examples folder were re-written completely, see the [mesh convergence overview](../more_examples/mesh_convergence/README.md).

**New features**  
`settings['fill_factor_correction']` is a new option for improved accuracy when using via array merging. It is used together with via array merging (`merge_polygon_size > 0`) and is **not** active by default. Merging fills the gaps between vias with via material, so the merged via block has increased cross section = lower resistance than the real via array. With this option, each merged via polygon's conductivity is **multiplied by its fill factor** (original via area / merged polygon area). Merged vias on the same layer are grouped into separate materials when their fill factors differ by more than 20%, and each group uses its mean fill factor. The fill factors are only computed when the option is enabled, so `read_gds()` is not slowed down otherwise. The correction applies to Palace and to Elmer: Elmer EM scales the electrical conductivity, Elmer thermal the heat conductivity (including temperature table values).

**API Changes**  
`gds_polygon.is_via` and the `is_via` parameter of `all_polygons_list.add_rectangle()`/`add_polygon()` were removed: they were never set when reading GDSII and never used. Scripts that pass `is_via=` to these functions need to drop that argument.

## 22-23 September-2026
`settings['filled_metals']` is a new option for Palace, used for volume meshing of conductors instead of placing a surface impedance onto the side walls. This gives more accurate conductor loss at **low** frequency, where the skin depth is no longer small compared to conductor cross section. 

Note that the new volume meshing option is **not** the recommended default for Palace: volume meshing requires more RAM and simulation time, and will become inaccurate at higher frequencies, unless you really mesh into skin effect. See the new [`more_accurate_models_L6n2`](../more_examples/measured_vs_simulated/more_accurate_models_L6n2) example for a comparison of conductor volume mesh against surface-impedance modeling at several mesh sizes, checked against measurement.

`settings['adaptive_mesh_conformal']` is a new experimental option (default `False`) to use conformal AMR mesh refinement instead of Palace's default nonconformal (hanging-node) refinement. With conformal refinement, the mesh grows faster per AMR pass. For the D-band balun mesh convergence testcase, conformal AMR after 2 refinements (2.05 M unknowns, 30 min) was as accurate as the default nonconformal AMR after 4 passes (1.68 M unknowns, 44 min). This was measured with the real-only coarse solve that gds2palace used until 30 September 2026: on the refined nonconformal meshes, GMRES needed about twice as many iterations per solve (about 105 instead of 55). With `complex_coarse_solve` (the default since then), both need 22-32 iterations, and both take 23 min. At the same number of unknowns, both give the same accuracy, see the study [`amr_conformal`](../more_examples/mesh_convergence/mesh_convergence_D-band_balun/amr_conformal/README.md).

**Bugfixes**  
`combine_extend_snp.py` now handles a Palace run that was interrupted before finishing (e.g. terminated by setupEM's new memory-limit kill switch, or OOM-killed by the OS): a blank/truncated trailing CSV line, or Palace's own `"NULL"` placeholder for an excitation it never got to solve, previously either crashed with an `IndexError` or got silently written into the Touchstone output where it only surfaced later as an unhandled parse error in `scikit-rf`. Affected S-parameters are now written as `0.0 dB / 0 deg` instead, with a stdout warning and a comment line in the output Touchstone file listing exactly which parameters are unreliable, so a partial run degrades visibly instead of crashing or silently producing bad data.

## 18-September-2026
Detect a multi-chiplet stackup (one shared interposer referenced by several chiplet dies) from the Reference graph via `detect_chiplet_groups()`, and scope metal/dielectric z-range checks to each chiplet so same-height elements from different chiplets no longer get cross-linked or wrongly registered into each other's dielectric.

Added `find_z_overlap_pairs()`/`find_z_overlaps()` (overlapping same-scope dielectrics) and `find_missing_chiplet_boundaries()`/`find_missing_chiplet_boundary_warnings()` (a chiplet branch point or chiplet root Dielectric missing an explicit `Boundary=`, required once a stackup branches into chiplets).

**Bugfixes**  
Fixed a crash previewing a brand-new empty stackup, and a missing `.sNp` extension on `_dc`/`_deembedded` output when the model name itself contains a literal `.` (e.g. a dimension like `do82.41`).

Fixed a metal sitting exactly at its own reference dielectric's top edge (`ReferenceEdge="Top" Zmin="0"`) falling into the wrong, often shared dielectric instead - also fixes `Interposer_Backside` being dropped from `metals_inside`.

## 12-14-September-2026
Added an example ([`more_examples/EM_temperature_coefficient`](../more_examples/EM_temperature_coefficient/README.md)) for temperature-dependent conductivity in the XML stackup, to simulate loss vs. temperature. The corresponding .py simulation model loops over temperature and must be run from command line (not setupEM).

Added two reserved stackup materials that need no `<Materials>` entry: `PEC` (ideal conductor, on conductor/via/sheet Layers) and `AIR` (built-in default dielectric, overridable).

**Bugfixes**  
Fixed inductor synthesis spiral polygon vertices not landing exactly on the grid in the [inductor synthesis example](../more_examples/inductor_synthesis_no_external_library/synthesize_ihp_inductor_v4.py).

`read_gds()` now silently repairs self-intersecting GDSII "keyhole" polygons instead of failing much later with an opaque `assert dielectric_tags_unchanged` deep inside meshing.

Detect and fix overlap of lumped ports with metals on the same layer. Port wins now, this fixes the previous Palace/MFEM error ("a non-periodic face cannot have multiple boundary elements").

## 09-September-2026
Added `more_examples/mesh_convergence/`: five worked mesh convergence studies (how fine to mesh, whether adaptive mesh refinement helps) on real IHP SG13G2 structures — see the [overview](../more_examples/mesh_convergence/README.md) for what we found. Examples: [spiral inductor](../more_examples/mesh_convergence/mesh_convergence_inductor/README.md), [transformer](../more_examples/mesh_convergence/mesh_convergence_transformer/README.md), [D-band balun](../more_examples/mesh_convergence/mesh_convergence_D-band_balun/README.md), [2:1 edge-coupled balun](../more_examples/mesh_convergence/mesh_convergence_balun2x1/README.md), [MIM-loaded balun](../more_examples/mesh_convergence/mesh_convergence_balun_mim/README.md).

## 01-08-September-2026
Fixed a false-positive `Invalid surface found` print for via layers (e.g. `TopVia2`), introduced by the 06-September via lateral-surface change: those surfaces were being fed into the same boundary-condition builder used for regular conductor/sheet layers, which doesn't have a case for vias (they're already handled as domain conductors, not surface boundaries) and fell through to an "should never happen" branch. Via lateral surface physical groups are now only created for Elmer thermal models (their only real use, for Paraview visualization); the boundary-condition builder also now explicitly skips via layers instead of misreporting them as invalid.

Unified the Palace installation documentation: `doc/building-palace-spack.md` and `doc/building-palace-apptainer.md` are now the sole maintained, up-to-date step-by-step guides (targeting Palace 0.17.0, including the gds2palace `run_palace`/`combine_snp` integration and, for Apptainer, a Windows/WSL note and the prebuilt-0.16-image quick-start). The old `doc/Installing_Palace_using_Spack.pdf` and `doc/Installing_Palace_using_Apptainer.pdf` were removed — README.md, README_pypi.md, ARCHITECTURE.md and the userguide now link the Markdown guides directly instead.

Elmer thermal simulations can now use a direct linear solver (UMFPACK) instead of the iterative BiCGStabl solver, via `settings['iterative']=False` — useful when the iterative solver fails to converge on a large conductivity contrast between materials. Loosened the default iterative solver's convergence tolerance and raised its iteration cap, since the previous defaults could fail to converge on some models.

Fixed two related bugs in mesh generation that caused `IndexError`/`Could not create line` crashes on complex geometry involving OpenCASCADE boolean fragments: `is_vertical_surface()` used a threshold check (`int(abs(n))==0`) that misclassified almost every reconstructed horizontal face as vertical, and `get_surface_orientation()` computed a face's normal from only its first 3 boundary vertices, which could be near-collinear after a boolean fragment/union rebuilt the face. Both are now more robust (proper threshold, and Newell's method over all boundary vertices).

Vias now also get surface physical groups for their lateral (vertical) side faces, not just a volume — useful for Elmer thermal mesh visualization in Paraview. Top/bottom mating faces stay attributed to the metal layers the via connects to, to avoid a false "conductor layers touch" error.

Fixed Elmer EM simulations silently re-solving the same frequency twice: `write_elmer_frequencies()` combined the swept range with `fpoint`/`fdump` values without checking for overlap, so a frequency that happened to appear in both the sweep and `fpoint`/`fdump` landed on two separate lines of `frequencies.dat` — and Elmer's "Scanning" simulation solves every line as an independent full simulation task, addressed by index, not by value. The combined list is now de-duplicated before being written.

Elmer EM (S-parameter) simulations can now actually write field-dump data when `fdump` frequencies are set — this was silently doing nothing before. Fixed a crash when `fdump` was used without also specifying a frequency sweep (`fstart`/`fstop`), for both Palace and Elmer output. Fixed the generated Elmer run script on Windows, which used Linux-only `mpirun`/bash syntax and never actually worked there.

Fixed a crash in `resolve_derived_layers()`: `gdspy.boolean()` raises `IndexError` when called with an empty operand (e.g. a resistor recognition layer with no polygons in the current cell), which previously aborted the whole GDSII read. The boolean fold now short-circuits using the OR/AND/NOT identity instead whenever either operand is empty. Same fix applied to openems_ihp_sg13g2's independent copy of this reader.

## 21-August-2026
Allowed settings['air_around'] to be 0 on one or more sides, placing the simulation boundary flush with the dielectric/metal stack there instead of requiring a nonzero air gap on all six sides. 

Added PMC boundary support to the Elmer EM output. Verified by mesh/physics.sif generation only, not yet by an actual ElmerSolver run.

## 20-August-2026
Corrected a license inconsistency: the repository's LICENSE file and PyPI metadata said Apache-2.0, while every source file's own header comment already said GPLv3. The code headers were correct — gds2palace depends directly on gmsh (GPL-licensed, no linking exception covering this use), so GPLv3 is now the license declared everywhere (LICENSE file, pyproject.toml, and file headers that were previously missing one). Versions already published to PyPI (0.3.5, 0.3.6) were advertised as Apache-2.0 and that can't be changed retroactively; this correction applies from the next release onward.

The `gds2palace` PyPI package can now be built directly with `python -m build` from this repository, instead of maintaining a separate manually-synced copy. See `pyproject.toml` and `scripts/build_pypi_readme.py` at the repo root.

## 14-18-August-2026
Four major upgrades:

1) The stackup files now support derived layers, see folder `doc/XML_stackup_format` for details. This enables SG13G2 resistor in the stackup, see example in folder `more_examples`.  

2) gds2palace can now create thermal simulation models for Elmer, a multi-physics FEM solver. At this moment, thermal models can be excited by user defined thermal sources, see documentation in doc folder.  

3) Stackup XML files now support Reference-relative positioning: a `<Layer>` or `<Dielectric>`
can specify its position as an offset from the top or bottom edge of another named Layer or
Dielectric, instead of always using an absolute Zmin/Zmax value. This removes the need to
hand-recompute every dependent layer's z-position whenever a `<Dielectric Thickness="...">`
changes. See `doc/XML_stackup_format` for details, and `test_data/` for example files.

4) Stackup XML files now support a `<Variables>` block: named values (numbers or strings,
plain literals or `=`-prefixed expressions) that any attribute value anywhere in the file can
reference instead of a fixed value, removing the need to hand-copy the same physical value
into multiple attributes or files. A `<Variable>`'s value can itself be an expression built
from other variables (e.g. `Value="=metal_thickness + via_thickness"`), resolved regardless of
declaration order. A Python caller of `read_substrate()`/`parse_substrate()` can also override
a variable's value via the new `variable_overrides` argument - e.g. for a parametric sweep
script - without editing the XML file. See `doc/XML_stackup_format` for details, and
`more_examples/derived_layers_and_resistors` for a worked example.

Using derived layers, Reference-relative positioning, or thermal tables requires
`schemaVersion="3.0"` in the stackup file; using `<Variables>`/`=`-expressions requires
`schemaVersion="3.1"`. The reader now prints a warning if a stackup file declares a
`schemaVersion` newer than the version this gds2palace installation supports, so an outdated
installation is easier to notice.

As a side effect of derived layers, the handling of cutouts has been redesigned, and  model option `preprocess_gds` is no longer required.  

For users who prefer GUI driven model setup, the companion tool `setupEM` has been upgraded to support these new features. It also includes a GUI-driven XML stackup editor now. For thermal modelling using gds2palace with Elmer, `setupThermal` is the equivalent of `setupEM`, included in the same Python package.

https://github.com/VolkerMuehlhaus/setupEM

Development of gds2palace is now assisted by Claude Code, and some *.md files have been added to this repository to provide context for AI-assisted workflows.

## 14-June-2026
Completely redesigned the core mesh algorithm, which previously had thrown Palace MFEM error message for certain stacked chip configurations. Now, metals are properly cut from dielectrics no matter if they cross dielectric boundaries. Handling of gmsh dimtags to material properties was completely redesigned. Some error check were added on invalid port configurations, and invalid stackup configurations where two conductor layers touch directly with no via metal between them.


## 15-Mar-2026
A pre-generated apptainer container image for Palace version 0.16 is now available here:
https://github.com/users/VolkerMuehlhaus/packages/container/package/palace_016


To download the palace version 0.16 container into your current directory:

```
$ apptainer pull ghcr.io/volkermuehlhaus/palace_016:latest
```

This will save the container file to palace_016_latest.sif to your current directory. When using this container with scripts for the gds2palace workflow, make sure that the *.sif filename in the script matches your actual filename and file location where you stored the *.sif



## 10-Jan-2026
Fixed bug in port metadata information for in-plane ports, direction was not properly evaluated in some cases (check for "X" orientation was case sensitive). This resulted in incorrect port de-embedding, with width and length swapped for in-plane ports specified as "x" or "-x" direction. 


## 9-Dec-2025
Fixed an issue that caused mesh error when stacked objects overlapped exactly. Now, stacking objects with same size (resulting in shared surface) works correct.

A Python-based user interface for gds2palace named setupEM is now available. 
You can install this using pip install:

```
    pip install setupEM
```
This is work in progress with frequent updates, which can be installed using
```
    pip install setupEM --upgrade
```

Project source and documentation: 
https://github.com/VolkerMuehlhaus/setupEM


## 1-Dec-2025
Instead of always having the gds2palace directory in your working directory, 
you can also install gds2palace module to your venv using pip install:

```
    pip install gds2palace
```

https://pypi.org/project/gds2palace/

## 23-Nov-2025
- Added optional setting: options["fdump"] = [frequency] to create Palace points list with field dump enabled. 
- New example file palace_butlermatrix_dump93.py shows usage of fdump option. 

- Updated User's guide with new options, added a chapter listing examples

## 22-Nov-2025
- Added optional setting: options["fpoint"] = [frequency] to specify single frequency or list [] of frequencies separated by comma

## 21-Nov-2025
- Calculation of maximum meshsize is now per dielectric layer, means larger mesh cells in air and oxide.
- Added check to enforce gdspy version 1.6 or later, because gdspy 1.4.2 causes issues.
- Add version information for gds2python module files.
- Palace solver setting changed to AdaptiveTol = 2e-2

## 19-Nov-2025
- Improved combine_extend_snp code (postprecessing of results Palace to SnP) to handle more than 9 ports
