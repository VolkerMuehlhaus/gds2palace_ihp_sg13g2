# Thermal simulation with Elmer

This guide shows how gds2palace turns a GDSII layout and a stackup XML file into a steady-state thermal
simulation, solved by [Elmer FEM](https://www.elmerfem.org/blog/): where the heat goes, and how hot each part of
the layout gets.

It works in two steps:

![The flow: layout, stackup and model script; gds2palace builds the model; ElmerSolver computes the temperatures](images/thermal_flow.svg)

**Part 1** builds and solves the simplest model, step by step: one heat source, one heat sink. **Part 2** adds
settings and results beyond the basics: the linear solver, the heat flow per heat sink, heat flux, and a pointer to
whole chips. If you prefer a window to Python code, setupThermal does the same:
[The same in setupThermal](#the-same-in-setupthermal).

## Contents

**Part 1: The basics, with the simplest example**

1. [The idea: where, and at which height](#the-idea-where-and-at-which-height)
2. [What you need](#what-you-need)
3. [The example](#the-example)
4. [Step 1: the stackup](#step-1-the-stackup)
5. [Step 2: heat sources and heat sinks](#step-2-heat-sources-and-heat-sinks)
6. [Step 3: the model script](#step-3-the-model-script)
7. [Step 4: build the model](#step-4-build-the-model)
8. [Step 5: solve it with Elmer](#step-5-solve-it-with-elmer)
9. [Step 6: the results](#step-6-the-results)
10. [The same in setupThermal](#the-same-in-setupthermal)

**Part 2: Going further**

11. [The linear solver](#the-linear-solver)
12. [Heat flow through the heat sinks](#heat-flow-through-the-heat-sinks)
13. [Heat flux and temperature gradient](#heat-flux-and-temperature-gradient)
14. [Whole chips](#whole-chips)

# Part 1: The basics, with the simplest example

## The idea: where, and at which height

A thermal model needs two things besides the layout and the stackup: where the heat is made (**heat sources**),
and where it leaves the model at a fixed temperature (**heat sinks**, or constant-temperature boundaries).

You give each of them in two parts:

- **Where (x, y):** a shape that you draw in the layout, on a marker layer of its own, e.g. layer 201.
- **At which height (z):** the name of a stackup layer, given in the model script. The heat source or sink takes
  that layer's height range, not its shapes.

![A marker shape in the layout gives the footprint, a stackup layer gives the height](images/marker_and_target_layer.svg)

The heat then flows from the sources through the metal, oxide and silicon to the sinks. Elmer computes the
temperature everywhere on the way.

## What you need

- **Python with gds2palace** (`pip install gds2palace`, which brings gdstk, gmsh, numpy and shapely).
- **Elmer FEM**, with `ElmerGrid` and `ElmerSolver`:
    - Windows: set the environment variable `ELMER_HOME` to the Elmer folder (gds2palace looks for
      `%ELMER_HOME%\bin\ElmerGrid.exe`). Thermal models run on Windows.
    - Linux and macOS: `ElmerGrid` and `ElmerSolver` on the `PATH`.

`python -m gds2palace.scripts.check_elmer --thermal-only` (gds2palace 0.13.2 and newer) checks the Elmer
installation with a small thermal model that ships with gds2palace.

## The example

The files in this folder:

| File | What it is |
|---|---|
| `elmer_thermal_simplest_typicalvalues.py` | the model script |
| `simplest_with_source.gds` | the layout, with the two marker layers |
| `IntM4TM2_FEM_250um.xml` | the stackup: IHP's interposer technology IntM4TM2 |

The stackup is a copy of the latest IHP stackup in [`XML_stackup/latest/IHP/`](../../XML_stackup/latest/IHP/), which
also ships with gds2palace (0.15.0 and newer): `utilities.get_stackup_path('IntM4TM2_FEM_250um.xml')` gives its path.

The layout (cell `0_INT_T595_HeatSpreader`, about 2.1 mm × 2.1 mm) has metal planes and lines on Metal4, Metal5,
TopMetal1 and TopMetal2, and two marker shapes:

- **layer 201, the heat source:** a 100 µm × 224 µm rectangle in the middle. It gets 0.65 W, at the height of the
  thin film resistor (TFR).
- **layer 202, the heat sink:** a rectangle over the whole layout, at the backside of the substrate, at 298 K
  (25 °C): the chip sits on an ideal heat sink.

![The example layout: TopMetal2 planes (orange), Metal4 frame (green) and the two marker shapes](images/layout.png)

## Step 1: the stackup

**In this step:** the thermal data that the stackup must have.

**Why it matters:** the temperatures follow directly from the thermal conductivities. A wrong value gives a wrong
temperature, however fine the mesh.

Every material of a thermal model needs a **thermal conductivity**, in W/(m·K). It is the only material property
that a steady-state thermal model uses; the electrical values of the stackup are ignored. The latest IHP stackups
have it:

```xml
<Material Name="TopMetal2" Type="Conductor" Conductivity="30300000.0" ThermalConductivity="237"
          Density="2700" Color="ff8000" />
```

There are two ways to give it:

- **`ThermalConductivity`:** one value, for a material whose conductivity hardly changes with temperature.
- **`ThermalConductivityTable`:** the name of a table over temperature, for silicon, whose conductivity falls as
  it gets hotter:

```xml
<Material Name="HighResSubstrate" Type="Semiconductor" Permittivity="11.9" Conductivity="0.025"
          ThermalConductivityTable="SiliconThermalCond" Density="2329" />
...
<Tables>
  <Table Name="SiliconThermalCond">
    <Point Temperature="280" Value="163.00" />
    <Point Temperature="290" Value="155.20" />
    ...
  </Table>
</Tables>
```

With a table, Elmer solves the model nonlinearly. It starts at the lowest fixed temperature of the model and
repeats the solution until the temperatures and the conductivities agree. `Density` is passed to Elmer but not
used in a steady-state model.

**The oxide is the least certain input.** Most of the temperature rise of a heat source on top of the silicon is
across the thin oxide below it. In `IntM4TM2_FEM_250um.xml`, its conductivity is a variable, `k_SiO2` (default
1.1 W/(m·K)), so you can change it from the script without editing the XML:

```python
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    XML_filename, variable_overrides={'k_SiO2': 1.0})
```

In this example, 1.0 instead of 1.1 raises the hottest point by about 3 K. The latest IHP stackups list their
thermal values and sources in [`XML_stackup/latest/IHP/README.md`](../../XML_stackup/latest/IHP/README.md),
section "Thermal properties (for Elmer thermal simulation)".

## Step 2: heat sources and heat sinks

**In this step:** telling gds2palace which marker layer is a heat source, which is a heat sink, and at which
height.

**Why it matters:** the marker shapes alone are only drawings. The model script turns them into heat sources and
sinks.

```python
thermal_objects = simulation_setup.all_thermal_objects()
thermal_objects.add_heatsource(simulation_setup.heatsource(
    power=0.65, source_layernum=201, target_layername='TFR'))
thermal_objects.add_consttemp(simulation_setup.constanttemp(
    temp=298, source_layernum=202, target_layername='BACKSIDEGND'))
```

- **`source_layernum`:** the marker layer in the layout (datatype 0). Its shapes give the footprint in x and y.
  They must be drawn in the cell that the script reads.
- **`target_layername`:** a layer of the stackup. Its height range gives the z position. The marker shape only
  needs to lie where you want the heat; it doesn't have to match shapes on the target layer.
- **`heatsource(power, ...)`:** dissipates `power` in watts, spread over the volume. With several shapes on the
  marker layer, `power` is the total of all of them, not the power per shape. Overlapping or touching shapes become
  one volume.
- **`constanttemp(temp, ...)`:** holds its place at a fixed temperature in kelvin: a heat sink, or a reference.

**The target layer of a heat source** must have a thickness (Zmax above Zmin): the heat is made in a volume.

**The target layer of a heat sink** is usually a sheet, a layer without thickness (Zmax = Zmin), such as
`BACKSIDEGND`, a `PEC` sheet at the bottom of the substrate. In a thermal model, PEC sheets are not meshed, so the
sheet only gives the height of the sink. A target layer with a thickness gives **two** heat sinks, one at its
bottom and one at its top.

**Marker layers:** any layer number that the stackup doesn't use. If the layout also has EM ports (layers 201 to
299), put the thermal markers elsewhere, e.g. on 401 to 499, which none of the stackups in this repository use.
Then the EM model and the thermal model read only their own layers.

## Step 3: the model script

**In this step:** the settings of a thermal model.

**Why it matters:** one setting, `elmer_thermal`, makes the model thermal; the mesh size at the heat sources sets
how accurate the peak temperature is.

The script `elmer_thermal_simplest_typicalvalues.py` follows the usual gds2palace pattern: read the stackup, read
the layout, create the model. The thermal settings:

```python
settings['unit']             = 1e-6   # the layout is in microns
settings['margin']           = 100    # microns of dielectric around the layout
settings['refined_cellsize'] = 5      # microns: mesh size at the heat sources
settings['meshsize_max']     = 100    # microns: the coarsest mesh
settings['elmer_thermal']    = True   # a thermal model for Elmer
```

**The mesh:** a thermal model refines the mesh only at the heat sources, not at the metal edges. The finer the
mesh there, the more accurate the peak temperature. To find out whether it is fine enough, run the model again
with a smaller `refined_cellsize` and compare the temperatures.

**The gmsh window:** by default gmsh shows the geometry before meshing; close the window to go on. For unattended
runs, set `settings['no_gui'] = True`.

The script reads the layout and the stackup from its own folder and writes the model to
`elmer_model/<model>_data/`, next to the script.

## Step 4: build the model

```text
python elmer_thermal_simplest_typicalvalues.py
```

This reads the layout and the stackup, builds and meshes the 3D geometry, and converts the mesh to Elmer's format
with `ElmerGrid`. The example takes a few seconds: about 22,000 mesh nodes.

The files in `elmer_model/<model>_data/`:

| File | What it is |
|---|---|
| `<model>.msh` | the gmsh mesh |
| `mesh/` | the same mesh in Elmer's format, written by `ElmerGrid` |
| `case.sif` | the Elmer input file: the heat equation, the materials, the bodies, the heat source, the heat sink and the result output |
| `ELMERSOLVER_STARTINFO` | tells `ElmerSolver` to use `case.sif` |

`case.sif` is plain text. With a new stackup, a look at it before solving is worthwhile: materials, heat sources
(`Body Force`) and heat sinks (`Boundary Condition`).

## Step 5: solve it with Elmer

gds2palace doesn't start the solver. Run it in the model folder:

```text
cd elmer_model/elmer_thermal_simplest_typicalvalues_data
ElmerSolver
```

`ElmerSolver` finds `case.sif` through `ELMERSOLVER_STARTINFO`. The example solves in a few seconds.

**Several processes:** with `settings['ELMER_MPI_THREADS']` above 1 in the script, gds2palace also partitions the
mesh (`ElmerGrid ... -metiskway`). Then run `ElmerSolver_mpi` with your MPI launcher instead of `ElmerSolver`.

## Step 6: the results

When `ElmerSolver` has finished, the model folder has:

- **`thermal_results_t0001.vtu`:** the temperature everywhere in 3D, for ParaView or setupEM's field viewer
  (`fieldViewer <file> --source elmer_thermal`). With MPI, one file per process and `thermal_results_t0001.pvtu`,
  which ties them together: open that one.
- **`thermal_results.dat`:** the lowest and highest temperature, as plain text.
- **`thermal_heatflow.dat`:** the heat flow through each heat sink, in W (gds2palace 0.13.0 and newer); the column
  names are in `thermal_heatflow.dat.names`. See [Heat flow through the heat sinks](#heat-flow-through-the-heat-sinks).

With MPI, the `.dat` files hold the total over all processes (gds2palace 0.13.0 and newer).

**A summary** of these results:

```text
python -m gds2palace.scripts.thermal_summary elmer_model/elmer_thermal_simplest_typicalvalues_data
```

In a clone of the repository, `python scripts/thermal_summary.py <path>` does the same. Given a folder, it searches
it for Elmer thermal models. For the example:

```text
Elmer thermal results: ...\elmer_thermal_simplest_typicalvalues_data
  Min temperature : 298.00 K
  Max temperature : 343.85 K
  Input power     : 0.65 W

  Heat flow through the constant-temperature boundaries (negative: heat flows into the model)
  Boundary           T (K)  Heat out (W)    Share
  constanttemp_202  298.00          0.65  100.0 %
  Total                             0.65  100.0 %
  The total equals the input power on any mesh (energy balance of the FEM solution), so it
  shows where the heat goes, not how accurate the mesh is.
```

The heat source gets about 46 K hotter than the heat sink. All 0.65 W leave through the backside.

**Where the heat goes:** a vertical cut through the heat source shows it.

![Temperature in a vertical cut through the heat source](images/temperature_cut.png)

- **The silicon** stays close to the heat sink temperature: it conducts heat well and carries it down to the
  backside.
- **The oxide** under the heat source is thin, but it conducts heat more than a hundred times worse than silicon.
  Most of the temperature rise is there.
- **The air** above the heat source warms up, but carries no heat away: no heat leaves
  through the top of the model, or through its sides. The air layer comes from the stackup (`air_thickness`).

## The same in setupThermal

[setupThermal](https://github.com/VolkerMuehlhaus/setupEM), part of setupEM, builds and runs the same models in a
window, without writing a script:

- **Input Files tab:** the layout and the stackup, as `gds_filename` and `XML_filename` in the script.
- **Thermal Sources + Boundaries tab:** one row per heat source or heat sink: marker layer, target layer, and power
  (W) or temperature (K). The same as the `add_heatsource()` and `add_consttemp()` calls of Step 2.
- **Create Model tab:** **Create mesh and simulation settings file** writes the Python model script from your
  settings and runs it: the same mesh and `case.sif`. **Start Simulation** runs `ElmerSolver` and shows its output
  in the log.
- **Model tab:** the generated script, to read it or to take over by hand.

Everything in Part 1 applies the same way: setupThermal calls the same gds2palace functions.

# Part 2: Going further

## The linear solver

```python
settings['iterative'] = True    # default for thermal models: iterative solver
settings['iterative'] = False   # direct solver (UMFPACK)
```

Thermal models use Elmer's iterative solver by default: BiCGStabl with an ILU3 preconditioner. It needs much less
memory than a direct solver and was faster on the test models. The direct solver (UMFPACK) is the fallback when
the iterative solver doesn't converge: Elmer then stops with `Too many iterations were needed`. Both give the same
temperatures.

Why it can fail: the thermal conductivity of metal is several hundred times that of the oxide and the passivation,
and the mesh has thin, flat elements between thin layers. That makes the equations hard to solve. Before
gds2palace 0.12.1, the default used an ILU1 preconditioner, which failed to converge on three of four test models.

The same setting has the opposite default for Elmer **EM** models: there, `iterative` is `False`, and the direct
solver is MUMPS.

## Heat flow through the heat sinks

Each heat sink removes heat from the model, or adds heat if it is hotter than its surroundings.
`thermal_heatflow.dat` gives this heat flow for each one. With a single heat sink, as in the example, it takes all
the input power. With several, the table shows where the heat goes, e.g. how much leaves through the backside and
how much through a heat sink on top.

The sign tells the direction. In `thermal_heatflow.dat`, Elmer writes heat that leaves the model as a negative
number; `thermal_summary` and setupThermal show "heat out" with the sign reversed. In a test with two heat sinks, a
backside sink at 298 K took 1.08 W out of the model and a top sink at 310 K put 0.43 W in, for a 0.65 W heat
source.

**This is not a check of the mesh.** The heat flow is computed from the residual of the FEM equations at the
boundary nodes. These residuals add up to the input power on any mesh, however coarse, so the total always matches.
To find out whether the mesh is fine enough, run the model again with a smaller `refined_cellsize` and compare the
temperatures.

## Heat flux and temperature gradient

```python
settings['heat_flux_output'] = True   # default False: temperature only
```

The result file then also has the arrays `temperature flux` (heat flux density, W/m²) and `temperature grad`
(temperature gradient, K/m). Both are 3D vectors: ParaView or setupEM's field viewer show their magnitude and can
draw arrows. It costs a few seconds of run time and makes the result file about 50 % larger.

**At an interface between two materials**, the two behave differently:

- The heat flux across the interface is the same on both sides: all heat that leaves one material enters the
  other. Along the interface, the flux jumps.
- The temperature gradient across the interface jumps by the ratio of the two thermal conductivities: under a heat
  source on oxide over silicon, the gradient in the oxide is about 150 times the gradient in the silicon. Along the
  interface, the gradient is continuous.

So gds2palace computes both per element and averages them only within each body (each material region). At an
interface, the result file has two values at the same place, one for each body: the nodes on an interface are
written once for each body, with the same temperature. Averaging across the interface instead would smear the
jumps over several elements. On the example, that put the gradient in the silicon next to the oxide 17 times too
high, over several microns.

## Whole chips

The example has a few metal planes and one heat source. A whole chip has metal shapes on all layers, down to
Metal1, which make the 3D mesh harder, and many transistors, whose heat comes from features a fraction of a micron
wide. [Thermal models of whole chips](../../doc/thermal_whole_chip_models.md) covers both: meshing such
models, coarse device models, and dies in an assembly.
