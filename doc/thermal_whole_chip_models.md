# Thermal models of whole chips

The [simplest thermal example](../more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md) shows the
basics: one heat source, one heat sink, a few metal planes. A whole chip brings two things more:

- **Metal shapes on all layers**, down to Metal1: planes well under a micron thick and hundreds of microns wide,
  which are hard for gmsh's 3D mesher.
- **Many transistors**, whose heat comes from features a fraction of a micron wide, too small to mesh for a whole
  chip.

This document covers both, and dies in an assembly. Read the example's guide first: everything there applies here
too.

## Contents

1. [Meshing a whole chip](#meshing-a-whole-chip)
2. [Coarse device models](#coarse-device-models)
3. [An assembly of dies](#an-assembly-of-dies)

## Meshing a whole chip

A model of a whole chip, with metal planes well under a micron thick and hundreds of microns wide, is hard for
gmsh's 3D mesher. Two things help, and both are on by default.

### Mesh at stacked metal edges

Thermal models don't refine the mesh at metal edges, only at the heat sources. Where several layers have their
edges on the same line (e.g. a pad or an octagon drawn identically on Metal3, TopMetal1 and TopMetal2, or a seal
ring), all mesh points on these edges lie in one vertical plane. A coarse mesh can then leave flat tetrahedra of
zero volume in the oxide between them, and gds2palace stops on such elements. Whether it happened depended only on
the order of the polygons in the GDSII file: in a 300 µm cut-out of a chip, 16 of 40 orders failed.

So gds2palace (0.13.3 and newer) refines the mesh at such stacked edges, at any angle, to 5 µm, and prints how many
edges it found. In the cut-out, none of 40 polygon orders failed then; the mesh had about 7 times as many nodes.
With 10 µm, 5 of 40 orders still failed. To change it:

```python
settings['stacked_edge_refinement'] = 3       # mesh size at stacked edges, in drawing units (default: 5 um)
settings['stacked_edge_refinement'] = False   # off
```

### 3D meshing without gmsh's random node move

gds2palace (0.14.0 and newer) makes the first 3D mesh without gmsh's random move of the surface nodes, which made
large models mesh or fail by chance. A line "3D mesh repaired at ... node(s)" is normal. If the mesh fails,
gds2palace meshes again by itself with other random seeds.

When zero-volume elements remain, lower `stacked_edge_refinement` (e.g. to 2), or use a finer mesh where it is much
coarser than the conductors. When gmsh crashes in 3D meshing, run the model again with the
`settings['mesh_random_seed']` that the message names.

## Coarse device models

A transistor's heat comes from bars a fraction of a micron wide, and its temperature is only right with a mesh that
fine. That works for a single device or a cell. A whole chip with hundreds of transistors can't be meshed that
fine. A coarse device model (gds2palace 0.14.0 and newer) solves the chip with a coarse mesh and adds what the mesh
can't resolve as a correction per device.

### What the model does

With `settings['device_heat_sources'] = 'coarse'`, each transistor is heated over one rectangle, its footprint, in
place of its heat bars. The footprint lies on `Activ`, the transistor's own silicon, and carries the transistor's
power. The mesh at the footprints can then be up to 2 µm (`refined_cellsize`).

To keep the mesh small, an npn13G2's contacts and its Metal1 become one block each, and the vias between the same
two metal shapes become one rectangle. Each gets a fill factor, so that it conducts as much heat as the shapes it
replaces. The wiring outside the footprint stays as drawn.

### What a coarse model needs

- A layout from the thermal export of the KLayout plug-in (KLayout EM Export 0.7.0 or newer). It writes the
  thermal map `<gds stem>_thermalmap.json` next to the GDSII file, with the footprint of each transistor;
  `settings['thermal_map']` names another file.
- Device data for the technology. gds2palace ships them for IHP SG13G2: npn13G2, npn13G2L and npn13G2V.
- A `read_gds()` call that doesn't mirror or offset the layout: the footprints are in layout coordinates.

### The device temperature

The solved temperature of a footprint is that of a coarse patch of silicon, which is cooler than the device. The
results command adds the device's own share:

```text
python -m gds2palace.util_thermal_devices <run folder>
```

It writes `<model>_temperatures.csv` with one row per heat source: the temperature of the footprint, and the device
temperature (`T_device_mean_K`, `T_device_max_K`), which is the footprint's plus the correction from the device
data at the device's power and temperature. The columns are described in
[thermal_model_files.md](file_formats/thermal_model_files.md). setupThermal shows the same table.

### Resistors and other devices

Only devices with a footprint in the thermal map and with device data are coarse. Resistors and MOSFETs keep their
own heat shapes. A heated resistor then needs a fine mesh of its own, an eighth of its body width, set with
`refined_cellsize_override` for its heat source (`['source_<layer>', size]`). setupThermal enters these sizes
itself. A resistor without power needs none.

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

## An assembly of dies

In an assembly from chiplet_xml_composer (dies on an interposer or on each other), KLayout can't recognise the
dies' devices: the layout is flat, and the layers have other numbers and names. Export each die for thermal on its
own layout instead, then let the composer save the assembly for thermal simulation. It places each die's export
and merges the thermal maps (gds2palace 0.16.0 and newer).

- Each die's devices keep their footprints and device data, on the die's layers in the combined stackup
  (`Cont_2`, `Metal1_2` for the second die of a technology), and their names get the die's id in front (`U2.Q1`).
- Powers set for the assembly survive the next save, unless the die's own export changes them.
- A powers file of one die is loaded with `--part`:
  `python -m gds2palace.util_thermal_map <map> powers.csv <name>.tsimcfg --part U2`.
- After a change of a die's layout, export the die again and save the assembly again.

The format is described in
[thermal_model_files.md](file_formats/thermal_model_files.md#an-assembly-of-dies-format-2).
