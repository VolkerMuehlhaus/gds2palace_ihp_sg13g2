# Elmer Thermal Simulation Workflow

This describes how to go from a GDSII layout + stackup XML to a steady-state
thermal (heat conduction) simulation solved by [Elmer FEM](https://www.elmerfem.org/blog/), using
gds2palace. It's a two-step process:

1. **Build the model** — run a Python script that reads your layout and
   stackup, meshes the 3D geometry, and writes Elmer's input files.
2. **Solve it** — run `ElmerSolver` on the generated files.

The rest of this guide walks through that flow using a hand-written model
script, which is the most direct way to see what's actually happening. If you
prefer a GUI instead of writing Python model code, see
[Alternative: using setupThermal](#alternative-using-setupthermal) below —
it drives the same gds2palace functions and produces the same output files.

Worked example files (in this repo):

| File | Role |
|---|---|
| `elmer_thermal_simplest_typicalvalues.py` | Model-building script |
| `SG13_interposer_thermal_typicalvalues.xml` | Stackup with thermal material properties |
| `simplest_with_source.gds` | Layout, including the heat-source/boundary marker layers |

## Prerequisites

- Python with gds2palace and its dependencies (`gdstk`, `gmsh`, `numpy`,
  `shapely`) installed (`pip install gds2palace`), or the `gds2palace`
  package folder placed next to your model script.
- **Elmer FEM** installed, with `ElmerGrid` and `ElmerSolver` available:
  - Windows: set the `ELMER_HOME` environment variable to your Elmer install
    directory (gds2palace looks for `%ELMER_HOME%\bin\ElmerGrid.exe`).
  - Linux/macOS: have `ElmerGrid` and `ElmerSolver` on your `PATH`.

## 1. Stackup XML: thermal material properties

Every `<Material>` used in a thermal run needs **thermal conductivity** data, this is the only parameter evaluated for steady-state thermal simulation so far. Electrical parameters (as used for S-Parameter simulation) are not evaluated:

```xml
<Material Name="TopMetal2" Type="Conductor" Conductivity="30300000.0"
          Density="2700" ThermalConductivity="237" Color="ff8000"/>
```

- `Density` — kg/m³, optional, passed to Elmer but not used in steady state thermal simulation.
- `ThermalConductivity` — a single value in W/(m·K), for materials whose
  conductivity doesn't change meaningfully with temperature.
- `ThermalConductivityTable` — instead of a single value, point to a
  `<Table>` (defined in a `<Tables>` block) for temperature-dependent
  conductivity, e.g. silicon substrate:

```xml
<Material Name="HighResSubstrate" Type="Semiconductor" Conductivity="0.025"
          ThermalConductivityTable="SiliconThermalCond" Density="2329"/>
...
<Tables>
  <Table Name="SiliconThermalCond">
    <Point Temperature="280" Value="163.00"/>
    <Point Temperature="290" Value="155.20"/>
    ...
  </Table>
</Tables>
```

gds2palace writes this straight through as an Elmer temperature-dependent
material table — no manual `.sif` editing needed for this part. With a table,
Elmer solves the model nonlinearly: it starts at the lowest constant temperature
of the model and iterates until the temperatures and the conductivities agree.

## 2. Layout: heat sources and constant-temperature boundaries

In the model script, declare where heat enters and leaves the model:

```python
thermal_objects = simulation_setup.all_thermal_objects()
thermal_objects.add_heatsource(simulation_setup.heatsource(
    power=0.65, source_layernum=201, target_layername='TFR'))
thermal_objects.add_consttemp(simulation_setup.constanttemp(
    temp=298, source_layernum=202, target_layername='BACKSIDEGND'))
```

- `source_layernum` — a **GDSII layer number you draw in the layout**,
  purely as a footprint marker (ordinary polygons, datatype 0). It defines
  the *xy* shape of the source/boundary, not its z-position.
- `target_layername` — the name of an existing `<Layer>` from the stackup
  XML. Its z-range becomes the 3D volume the source/boundary is applied to.
  The marker polygon just needs to overlap that layer's footprint in xy.
- `heatsource(power, ...)` — dissipates `power` Watts, distributed as a
  volumetric heat source over that volume. In the example, 0.65 W is applied
  to the `TFR` resistor layer via marker layer 201. If the marker layer has
  several polygons, `power` is the total for all of them together, not the
  power per polygon. Overlapping or touching polygons are merged into one
  volume.
- `constanttemp(temp, ...)` — fixes that volume's temperature (Kelvin),
  acting as a heat sink/reference boundary. In the example, layer 202 pins
  the `BACKSIDEGND` layer to 298 K (25 °C) — a typical backside heatsink
  boundary.

Both marker layers (201 and 202 here) must actually be drawn as polygons
in the GDSII file, in the cell you're reading (`cellname` in the script) —
gds2palace only picks up what's physically there.

Any layer number that the stackup does not use works as a marker layer. If the same layout also has
EM ports (layers 201–299), put the thermal markers elsewhere, e.g. on 401–499, which none of the
stackups in this repository use; then the EM and the thermal model read their own layers only.

Target layer for **heat sources** must be **volumes** with non-zero thickness, i.e. Zmax 
value larger than Zmin.

Target layer for **constant temperature boundaries** is usually a **sheet** layer with zero thickness, i.e. Zmax=Zmin. This is the layer type also defined for sheet resistors in S-Parameter simulation. A sheet layer needs a resistor material or `PEC`; the example's `BACKSIDEGND` is a `PEC` sheet at the bottom of the substrate. In thermal models, PEC sheets are not meshed, so the layer only gives the z position of the boundary. If the target layer has finite thickness with Zmax different from Zmin, **two** constant temperature boundaries will be created, one at Zmax and the other at Zmin of that target layer.


## 3. Model script settings

Key `settings` for a thermal run (see `elmer_thermal_simplest_typicalvalues.py`):

```python
settings['unit']              = 1e-6   # geometry is in microns
settings['margin']            = 100    # air margin around the layout, in microns
settings['refined_cellsize']  = 5      # extra-fine mesh near heat sources
settings['meshsize_max']      = 100    # coarsest mesh size, in microns
settings['elmer_thermal']     = True   # this is what selects the thermal flow
```

Also set as usual: `gds_filename`, `XML_filename`, `cellname`,
`merge_polygon_size`, and `thermal_objects` (from step 2). The example script
still passes `preprocess_gds` to `read_gds()`; that argument is obsolete and
only prints a note.

Output goes to `elmer_model/<model>_data/`, created next to the script.

### Optional: skip the interactive mesh preview

By default, gmsh opens an interactive 3D viewer after meshing so you can
inspect the geometry before continuing — closing that window lets the script
proceed. For unattended/batch runs, set:

```python
settings['no_gui'] = True
```

### Optional: linear solver

```python
settings['iterative'] = True    # default for thermal models: iterative solver
settings['iterative'] = False   # direct solver (UMFPACK)
```

Thermal models use Elmer's iterative solver by default: BiCGStabl with an ILU3 preconditioner. It needs much less memory than a direct solver and was faster on the test models. The direct solver (UMFPACK) is the fallback if the iterative solver doesn't converge: Elmer then stops with `Too many iterations were needed`. Both give the same temperatures.

The matrix of a thermal model is hard to solve: the thermal conductivity of metal is several hundred times that of the oxide and passivation, and the mesh has thin, flat elements between thin layers. Before gds2palace 0.12.1, the default used an ILU1 preconditioner, which failed to converge on three of four test models.

The same setting has the opposite default for Elmer **EM** models: there, `iterative` is `False` by default, and the direct solver is MUMPS.

### Mesh at stacked metal edges

Thermal models don't refine the mesh at metal edges, only at the heat sources. Where several layers have their edges on the same line (e.g. a pad or an octagon drawn identically on Metal3, TopMetal1 and TopMetal2, or a seal ring), all mesh points on these edges lie in one vertical plane, and a coarse mesh can leave flat tetrahedra of zero volume in the oxide between them. gds2palace stops on such elements. Whether it happens depended only on the order of the polygons in the GDSII file: in a 300 µm cut-out of a chip, 16 of 40 orders failed.

So gds2palace (0.13.3 and newer) refines the mesh at such stacked edges, at any angle, to 5 µm, and prints how many edges it found. In the cut-out, none of 40 polygon orders failed then; the mesh had about 7 times as many nodes. To change it:

```python
settings['stacked_edge_refinement'] = 3       # mesh size at stacked edges, in drawing units (default: 5 um)
settings['stacked_edge_refinement'] = False   # off
```

With 10 µm, 5 of 40 orders still failed.

### 3D meshing without gmsh's random node move

gds2palace (0.14.0 and newer) makes the first 3D mesh without gmsh's random move of the surface nodes, which made large models mesh or fail by chance. A line "3D mesh repaired at ... node(s)" is normal. If the mesh fails, gds2palace meshes again by itself with other random seeds.

When zero-volume elements remain, lower `stacked_edge_refinement` (e.g. to 2), or use a finer mesh where it is much coarser than the conductors. When gmsh crashes in 3D meshing, run the model again with the `settings['mesh_random_seed']` that the message names.

### Optional: heat flux and temperature gradient

```python
settings['heat_flux_output'] = True   # default False: temperature only
```

The result file then also holds the heat flux (W/m²) and the temperature gradient (K/m), both as vectors. See [Heat flux and temperature gradient](#heat-flux-and-temperature-gradient) below. It costs a few seconds of run time and makes the result file about 50 % larger.

## 4. Run the script

```
python elmer_thermal_simplest_typicalvalues.py
```

This reads the layout and stackup, builds and meshes the 3D geometry, shows
the gmsh preview (unless `no_gui` is set — close the window to continue), and
then automatically converts the mesh to Elmer's native format via
`ElmerGrid`.

### Output files (in `elmer_model/<model>_data/`)

| File | What it is |
|---|---|
| `<basename>.msh` | Intermediate gmsh mesh |
| `mesh/` | Elmer-native mesh (produced by `ElmerGrid`) |
| `case.sif` | Elmer Solver Input File: steady-state Heat Equation, materials, body (volume) definitions, the heat source as a volumetric Body Force, the constant-temperature Boundary Condition, and the result output (temperature, min/max, heat flow per boundary; optionally heat flux and temperature gradient) |
| `ELMERSOLVER_STARTINFO` | Tells `ElmerSolver` to use `case.sif` |

It's worth a quick look at the generated `case.sif` before solving,
especially the first time you use a new stackup — it's plain text and easy
to sanity-check (materials, body forces, boundary conditions).

## 5. Run ElmerSolver

gds2palace does **not** launch the solver — run it yourself from the output
directory:

```
cd elmer_model/elmer_thermal_simplest_typicalvalues_data
ElmerSolver
```

`ElmerSolver` finds `case.sif` automatically via `ELMERSOLVER_STARTINFO`.

If you set `settings['ELMER_MPI_THREADS']` to more than 1 in the model
script, gds2palace also partitions the mesh for you (`ElmerGrid ... -metiskway`);
in that case run `ElmerSolver_mpi` instead (with your MPI launcher of choice)
rather than the single-threaded `ElmerSolver`.

### Results

- `thermal_results_t0001.vtu` — full 3D temperature field, open in ParaView.
  With MPI, one file per process and `thermal_results_t0001.pvtu`, which
  ties them together: open that one.
- `thermal_results.dat` — quick min/max temperature summary (plain text).
- `thermal_heatflow.dat` — the heat flow through each constant-temperature
  boundary, in W (gds2palace 0.13.0 and newer). The column names are in
  `thermal_heatflow.dat.names`.

All appear in the `elmer_model/<model>_data/` output directory once
`ElmerSolver` finishes. With MPI, the `.dat` files are summed over the
processes (gds2palace 0.13.0 and newer; before, each process wrote its own
`thermal_results.dat.0`, `.1`, ... and there was no `thermal_results.dat`).

To print a summary of these results:

```
python -m gds2palace.scripts.thermal_summary elmer_model/elmer_thermal_simplest_typicalvalues_data
```

In a clone of the repository, `python scripts/thermal_summary.py <path>` does
the same. Given a folder, it searches it for Elmer thermal models.

```
Elmer thermal results: ...\elmer_thermal_simplest_typicalvalues_data
  Min temperature : 298.00 K
  Max temperature : 346.19 K
  Input power     : 0.65 W

  Heat flow through the constant-temperature boundaries (negative: heat flows into the model)
  Boundary           T (K)  Heat out (W)    Share
  constanttemp_202  298.00        0.6501  100.0 %
  Total                           0.6501  100.0 %
```

### Heat flow through the constant-temperature boundaries

Each constant-temperature boundary removes heat from the model, or adds heat
if it is hotter than its surroundings. `thermal_heatflow.dat` gives this heat
flow for each boundary. With a single heat sink, it takes all the input power.
With several, the table shows where the heat goes, e.g. how much leaves through
the back side and how much through a heat sink on top.

The sign tells the direction. In `thermal_heatflow.dat`, Elmer writes heat that
leaves the model as a negative number; `thermal_summary` and setupThermal show
"heat out" with the sign reversed. In a test with two boundaries, a backside
sink at 298 K took 1.08 W out of the model and a top sink at 310 K put 0.43 W
in, for a 0.65 W heat source.

**This is not a check of the mesh.** The heat flow is computed from the
residual of the FEM equations at the boundary nodes. These residuals add up to
the input power on any mesh, however coarse, so the total always matches. To
find out whether the mesh is fine enough, rerun the model with a smaller
`refined_cellsize` and compare the temperatures.

### Heat flux and temperature gradient

With `settings['heat_flux_output'] = True`, the result file also has the
arrays `temperature flux` (heat flux density, W/m²) and `temperature grad`
(temperature gradient, K/m). Both are 3D vectors: ParaView or setupEM's field
viewer show their magnitude and can draw arrows.

At an interface between two materials, the two quantities behave differently.
The heat flux normal to the interface is the same on both sides: all heat that
leaves one material enters the other. The temperature gradient normal to the
interface jumps by the ratio of the two thermal conductivities: under a heat
source on oxide over silicon, the gradient in the oxide is about 150 times
the gradient in the silicon. Along the interface, it is the other way round:
the gradient is continuous, and the flux jumps.

So gds2palace computes both quantities per element and averages them only
within each body (each material region). At an interface, the result file has
two values at the same place, one for each body. Averaging across the
interface instead would smear these jumps over several elements. On the
example, that put the gradient in the silicon next to the oxide 17 times too
high, over several microns.

For this, the nodes on an interface are duplicated in the result file, once
for each body. The temperature is the same at both copies.

## Coarse device models

A transistor's heat comes from bars a fraction of a micron wide, and its temperature is only right with a mesh that
fine. That works for a single device or a cell. A whole chip with hundreds of transistors can't be meshed that
fine. A coarse device model (gds2palace 0.14.0 and newer) solves the chip with a coarse mesh and adds what the mesh
can't resolve as a correction per device.

### What the model does

With `settings['device_heat_sources'] = 'coarse'`, each transistor is heated over one rectangle, its footprint,
in place of its heat bars. The footprint lies on `Activ`, the transistor's own silicon, and carries the transistor's
power. The mesh at the footprints can then be up to 2 µm (`refined_cellsize`).

To keep the mesh small, an npn13G2's contacts and its Metal1 become one block each, and the vias between the same
two metal shapes become one rectangle. Each gets a fill factor, so that it conducts as much heat as the shapes it
replaces. The wiring outside the footprint stays as drawn.

### What you need

- A layout from the thermal export of the KLayout plug-in (KLayout EM Export 0.7.0 or newer). It writes the thermal
  map `<gds stem>_thermalmap.json` next to the GDSII file, with the footprint of each transistor;
  `settings['thermal_map']` names another file.
- Device data for the technology. gds2palace ships them for IHP SG13G2: npn13G2, npn13G2L and npn13G2V.
- A `read_gds()` call that doesn't mirror or offset the layout: the footprints are in layout coordinates.

### The device temperature

The solved temperature of a footprint is that of a coarse patch of silicon, which is cooler than the device. The
results command adds the device's own share:

```
python -m gds2palace.util_thermal_devices <run folder>
```

It writes `<model>_temperatures.csv` with one row per heat source: the temperature of the footprint, and the device
temperature (`T_device_mean_K`, `T_device_max_K`), which is the footprint's plus the correction from the device
data at the device's power and temperature. The columns are described in
[thermal_model_files.md](../../doc/file_formats/thermal_model_files.md). setupThermal shows the same table.

### Resistors and other devices

Only devices with a footprint in the thermal map and with device data are coarse. Resistors and MOSFETs keep
their own heat shapes. A heated resistor then needs a fine mesh of its own, an eighth of its body width, set with
`refined_cellsize_override` for its heat source (`['source_<layer>', size]`). setupThermal enters these sizes itself.
A resistor without power needs none.

### An assembly of dies

In an assembly from chiplet_xml_composer, KLayout can't recognise the dies' devices: the layout is flat, and the
layers have other numbers and names. Export each die for thermal on its own layout instead, then let the composer
save the assembly for thermal simulation. It places each die's export and merges the thermal maps (gds2palace 0.16.0
and newer). Each die's devices keep their footprints and device data, on the die's layers in the combined stackup
(`Cont_2`, `Metal1_2` for the second die of a technology), and their names get the die's id in front (`U2.Q1`).
Powers set for the assembly survive the next save, unless the die's own export changes them. A powers file of one
die is loaded with `--part`: `python -m gds2palace.util_thermal_map <map> powers.csv <name>.tsimcfg --part U2`.
After a change of a die's layout, export the die again and save the assembly again. The format is described in
[thermal_model_files.md](../../doc/file_formats/thermal_model_files.md#an-assembly-of-dies-format-2).

### Limits

- A transistor without power gets a mean temperature, but no peak temperature.
- A transistor with much less power than its neighbours: the mean is right, the peak comes out too low.
- Metal wired onto a transistor's emitters, e.g. a via stack up to a pad, with or without a pillar on it, is not
  part of the correction: the device temperature is then 3 % to 7 % too hot. Thinned silicon, a die attach and a
  pillar that is not wired to the transistor change the correction by less than 1 %.
- In an assembly, a footprint needs a die turned by a multiple of 90°; otherwise its devices stay detailed.
- Footprints that overlap or touch are refused. A footprint cut by the region box stays detailed.
- A device outside the range of the device data gets no device temperature; the `note` column says why.
- A model holds about 950 heat sources.

### Messages

The messages of a coarse model (devices left detailed, a thermal map that doesn't fit the stackup, device data
fitted with other settings) are printed when the model is built, and repeated as comment lines at the top of the
CSV file.

## Alternative: using setupThermal

[setupThermal](https://github.com/VolkerMuehlhaus/setupEM) is a desktop GUI
(from the sibling `setupEM` project) that drives this exact same flow without
writing a Python script by hand:

- **Input Files tab** — pick your GDSII layout and stackup XML, same as
  `gds_filename`/`XML_filename` above.
- **Thermal objects tab** — add one row per heat source or constant-temperature
  boundary: GDSII source layer, target stackup layer name, and power (W) or
  temperature (K). This is the GUI equivalent of the
  `thermal_objects.add_heatsource(...)` / `add_consttemp(...)` calls in
  step 2 above.
- **Create Model tab**:
  - **"⚙️ Create mesh and simulation settings file"** generates the
    equivalent Python model script from your GUI settings, then runs it —
    same mesh, `case.sif`, and `ELMERSOLVER_STARTINFO` as described above.
  - **"▶️ Start Simulation"** launches `ElmerSolver` directly from the app,
    streaming its output into the on-screen log — no separate terminal step.
- The **Model** tab shows the generated Python code, so you can inspect or
  export it if you'd rather take over from there manually (e.g. to hand-tune
  something the GUI doesn't expose).

Everything in the sections above about material thermal properties, marker
layers, and output files applies the same way whether the model was built by
hand or through setupThermal — it's the same gds2palace functions underneath.
