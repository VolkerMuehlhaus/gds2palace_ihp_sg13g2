# Thermal model files: formats, writers and readers

A thermal model passes through several tools: the KLayout EM Export plug-in (klayout_em_export) exports the
layout, setupThermal or IHP EMStudio set up the model, gds2palace builds it, Elmer solves it, and a results command
turns the solution into a temperature per device. The tools share their data through a few files next to the
layout and in the run folder. This document describes each of these files: what it holds, who writes it, who reads
it, and how its format may change.

**Status.** This is the specification for coarse device models (device temperatures from a coarse chip model). The
`.tsimcfg`, the thermal map and the temperature CSV exist today; the entries marked *planned* are specified here
before they are implemented, and change only with this document.

## Rules for all files

- The JSON files are UTF-8. Each has a format number: `format` (an integer), except the older `.tsimcfg`, whose
  `data_format` is the string `"1.0"`.
- **Readers ignore keys they don't know.** A writer may add keys at any time, without a new format number.
- **A writer raises the format number only when an old reader would compute something wrong** from the new file,
  e.g. when a key changes its meaning or unit. Adding a key never needs it.
- **A reader refuses a file with a higher format number than it knows**, with a message that names the file, its
  format number and the newest one the reader knows. It never guesses.
- A reader that rewrites a file keeps the keys it doesn't know (today setupEM does not; see "Known gaps").
- Paths inside a file are relative to that file's folder, unless they are absolute.
- Lengths are in µm, temperatures in K, powers in W, thermal resistances in K/W, unless a key's name says
  otherwise (`_um`, `_um2`, `_K`, `_W`, `_K_per_W`).

| File | Where | Written by | Read by | Format |
| --- | --- | --- | --- | --- |
| `<name>.tsimcfg` | next to the GDS | klayout_em_export (export), setupThermal (Save), `gds2palace.util_thermal_map` (powers) | setupThermal, klayout_em_export (re-export), `gds2palace.util_thermal_map` | `data_format` `"1.0"` |
| `<gds stem>_thermalmap.json` | next to the GDS | klayout_em_export | gds2palace (coarse models, powers, results), setupEM, klayout_em_export (re-export) | `format` 1 |
| `thermal_sources.json` | run folder | gds2palace, when it builds the model | gds2palace results command | `format` 1 |
| `thermal_sources.dat` and `.names` | run folder | Elmer (SaveScalars, written by gds2palace into `case.sif`) | gds2palace results command | Elmer's |
| `thermal_data/<technology>.json` | inside the gds2palace package | gds2palace developers (from fine models) | gds2palace results command, setupThermal (to offer the choice) | `format` 1 |
| `<model>_temperatures.csv` | run folder or model folder | setupEM today; gds2palace results command | users, circuit simulators, the study repo | columns |

## 1. The setupThermal file: `<name>.tsimcfg`

The settings and thermal objects of one thermal model, in a form that setupThermal opens and saves. setupThermal
writes the model script from it.

```json
{
    "application": "setupThermal",
    "data_format": "1.0",
    "saved_values": {
        "unit": 1e-06,
        "GdsFile": "thermal_npn13G2_Nx4.gds",
        "SubstrateFile": "SG13G2_FEM_200um.xml",
        "cellname": "npn13G2_Nx4",
        "purpose": [0, 20],
        "refined_cellsize": 2.0
    },
    "thermal": [
        {"type": "source", "source_layernum": 202, "target_layername": "HEAT_TRANSISTOR", "power": 4e-05},
        {"type": "constanttemp", "source_layernum": 201, "target_layername": "BACKSIDEGND", "temp": 298.0}
    ]
}
```

- `application`: `"setupThermal"`. A reader refuses other values.
- `saved_values`: the model's settings, with the keys and meanings of the model script's `settings` (see the
  gds2palace settings table), plus the input files (`GdsFile`, `SubstrateFile`, `cellname`, `purpose`). Every
  value here becomes a `settings[...]` line of the script. The coarse device models add one key (*planned*):
  `device_heat_sources`, `"detailed"` (the default when it is missing) or `"coarse"`.
- `thermal`: one row per heat source (`type` `"source"`, `power` in W, the total of all its shapes) or
  constant-temperature boundary (`type` `"constanttemp"`, `temp` in K). `source_layernum` is the marker layer in the
  GDS, `target_layername` the stackup layer whose z range the object takes. A boundary that the export writes
  before the user has chosen one has an empty `target_layername`.
- The heat source rows name the devices' own marker layers in both device modes. In a coarse model, gds2palace
  replaces the shapes and the target layer itself (section 2); the rows don't change.

## 2. The thermal map: `<gds stem>_thermalmap.json`

What the GDS can't say: which device each heat source marker layer belongs to. klayout_em_export writes it with
every thermal export, next to the exported GDS. Tools find it by that name.

```json
{
    "format": 1,
    "technology": "ihp_sg13",
    "gds": "thermal_npn13G2_Nx4.gds",
    "cellname": "npn13G2_Nx4",
    "outline_layer": 201,
    "lvsdb": null,
    "user_markers": [],
    "sources": [
        {
            "layer": 202,
            "device": "npn13G2@0,0",
            "pcell": "npn13G2",
            "params": {"model": "npn13G2", "Nx": "4", "Ny": "1", "le": "0.9u", "we": "0.07u"},
            "bbox_um": [-3.35, -3.33, 8.9, 3.78],
            "area_um2": 0.68,
            "polygons": 4,
            "heat_area_from": "shapes",
            "target_layer": "HEAT_TRANSISTOR",
            "cut_by_region": false,
            "instance": null,
            "lvs_name": null,
            "footprint": {"rect_um": [-2.45, -2.43, 8.0, 2.88], "target_layer": "Activ", "from": "shape"}
        }
    ]
}
```

Top level:

- `format`: 1.
- `technology`: the klayout_em_export technology module of the layout (`ihp_sg13` covers SG13G2 and SG13CMOS5L).
  It chooses the device data file (section 5). Tools never compare it with the model's stackup.
- `gds`, `cellname`: the exported GDS and its cell. `outline_layer`: the region outline's marker layer.
- `lvsdb`, `user_markers`, `note`: for the re-export in KLayout; other readers ignore them.

Per heat source, in `sources`:

- `layer`: its marker layer in the GDS and in the `.tsimcfg`. **This is the key** by which every tool joins a heat
  source row to its device.
- `device`: the layout device, `<pcell>@<x>,<y>` in database units of its cell. `instance`, `lvs_name`: its name in
  the schematic, from LVS, or `null`.
- `pcell`: the device type. `params`: the pcell parameters as the layout has them, **strings with units**
  (`"0.9u"`, `"0.90u"`; pcells and static cells write them differently). Readers parse them in one place
  (`util_thermal_map.parse_power` reads the SI suffixes).
- `bbox_um`, `area_um2`, `polygons`, `heat_area_from`, `target_layer`: the detailed heat shapes as exported.
- `cut_by_region`: `true` if the export region cut the device.
- `footprint` (optional; without it the device has no coarse model): the rectangle that replaces the
  device's heat shapes in a coarse model, from the technology module's rule.
  - `rect_um`: `[x1, y1, x2, y2]`, in the exported GDS's coordinates.
  - `target_layer`: the stackup layer of the footprint (`Activ` for SG13G2).
  - `from`: `"shape"` (a drawn shape of the device, the `TRANS` rectangle for SG13G2) or `"bbox"` (the fallback:
    the heat shapes' bounding box grown to at least 5 µm in x and y).
  - `cut_by_region`: `true` if the region cut the footprint. Such a device stays detailed.

The map's coordinates belong to the GDS as exported. A model that reads the GDS with an offset or mirrored
(`read_gds` `offset_x`, `offset_y`, `mirror`) must transform the map the same way; until that is implemented,
gds2palace refuses a coarse model of such a GDS.

## 3. The model's record: `thermal_sources.json`

Written by gds2palace into the run folder (`elmer_model/<model>_data/`) when it builds a thermal model. With it,
the results command needs nothing but the run folder, and no GUI has to pass anything on.

```json
{
    "format": 1,
    "gds2palace": "0.14.0",
    "stackup": "../../SG13G2_FEM_200um.xml",
    "gds": "../../thermal_npn13G2_Nx4.gds",
    "thermal_map": "../../thermal_npn13G2_Nx4_thermalmap.json",
    "technology": "ihp_sg13",
    "device_heat_sources": "coarse",
    "via_rectangles": true,
    "reference_temperature_K": 298.0,
    "substrate_table": {"name": "Si_vs_T_IHP", "points": [[295.0, 85.0], [298.15, 83.01], [313.15, 77.75]]},
    "sources": [
        {
            "body": "source_202",
            "layer": 202,
            "target_layer": "Activ",
            "power_W": 4e-05,
            "method": "coarse",
            "footprint_um": [10.45, 5.31],
            "footprint_rect_um": [-2.45, -2.43, 8.0, 2.88],
            "footprint_from": "shape",
            "mesh_size_um": 2.0,
            "blocks": {"Cont": {"layers": ["Cont"], "shapes": 6,
                                "rect_um": [-0.825, -1.22, 6.375, 1.21], "fill_factor": 0.1304},
                       "Metal1": {"layers": ["Metal1"], "shapes": 6,
                                  "rect_um": [-0.975, -1.26, 6.525, 1.46], "fill_factor": 0.4613}},
            "device": "npn13G2@0,0",
            "instance": null,
            "pcell": "npn13G2",
            "params": {"model": "npn13G2", "Nx": "4", "Ny": "1", "le": "0.9u", "we": "0.07u"}
        }
    ]
}
```

- `via_rectangles`: whether the model's via shapes were drawn as rectangles (`settings['via_rectangles']`, on by
  default in a coarse model).
- `reference_temperature_K`: the lowest constant temperature of the model, the reference of every temperature rise.
- `thermal_map`, `technology`: `null` for a model without a map. `stackup`, `gds`: the files the model was built
  from, `null` if gds2palace doesn't know them.
- `substrate_table`: the k(T) table that the device data name (`fitted_with.substrate_table`), as the model's stackup
  has it (variables resolved); `points` is `null` if the stackup has no such table. `null` in a model without coarse
  sources. The results command takes the table from here, so it doesn't need the stackup file.
- Per heat source: `body` is the Elmer body (`source_<layer>`); `method` is `"detailed"` or `"coarse"`;
  `footprint_um` (W, L), `footprint_rect_um` (in the GDS's coordinates) and `footprint_from` only for `coarse`; `mesh_size_um` is the mesh size at the source
  (`refined_cellsize`, or that layer's `refined_cellsize_override`). `blocks` (optional, `coarse` only): the device's
  shapes that became one block each (see `blocks` in section 5), named by the block's first layer: its layers, the
  number of shapes, the block (`rect_um`) and its fill factor (the shapes' area inside the footprint over the
  block's area). The device keys come from the map, `null`
  without one. `note` (optional): why a source of a coarse model stays detailed (`not in the thermal map`, `no
  footprint`, `footprint cut by the region`, ...).
- Sources are listed by device and instance, and the layer is one field among them: the format doesn't assume one
  marker layer per device.

## 4. Temperature per heat source: `thermal_sources.dat`

Written by Elmer, through a SaveScalars solver that gds2palace adds to every thermal `case.sif`. Each `source_*`
body gets a mask of its own name; for each, the solver saves the volume-weighted mean (`body int mean`) and the
hottest node (`body max`) of the temperature, reduced over MPI partitions (`Parallel Reduce`).

- `thermal_sources.dat`: one line, the values in K.
- `thermal_sources.dat.names`: Elmer's column names, e.g. `body int mean: temperature mask source_202` and
  `body max: temperature mask source_202`. With MPI, Elmer appends `: mpi_max`, after a space, to the max columns. Readers take
  the source layer from the mask name and ignore the rest.

With MPI the values are those of the whole body: `body int mean` sums the integral and the volume over the
partitions before dividing. Unlike the `thermal_results*.vtu` files, which hold one partition each, this file
needs no merging.

## 5. Device data: `thermal_data/<technology>.json`

The data of the coarse device models of one technology, inside the gds2palace package
(`workflow/gds2palace/thermal_data/`). gds2palace chooses the file by the thermal map's `technology`, and the
device entry by the source's `pcell`. A technology or device without data has no coarse model; the tools say so
and never use another technology's values.

```json
{
    "format": 1,
    "technology": "ihp_sg13",
    "fitted_with": {
        "stackup": "SG13G2_FEM_200um.xml",
        "substrate_table": "Si_vs_T_IHP",
        "k_substrate_W_per_mK": 83.0,
        "gds2palace": "0.13.2 (commit ec40eca)",
        "thermal_mesh_growth": 0.3,
        "merge_polygon_size_um": 2.0,
        "fill_factor_correction": true,
        "via_rectangles": true,
        "meshsize_max_um": 100.0,
        "total_thickness_um": 750.0,
        "region_um": 1000.0
    },
    "reference": {"temperature_K": 298.0, "power_per_emitter_W": 1e-05},
    "mesh_factor": {"a": 0.956, "b": 0.272, "max_h_um": 2.0},
    "detailed_mesh": {"pcells": ["rhigh", "rppd", "rsil"], "width_fraction": 0.125,
                      "source": "thermal_simulation_IHP: resistors/Rth_vs_PDK (...)"},
    "devices": {
        "npn13G2": {
            "model": "halfspace_footprint",
            "blocks": [["Cont", "EMITTER_CONTACT"], ["Metal1"]],
            "substrate_share": 0.89,
            "rth": {"rule": "power_law", "variable": "Nx", "range": [1, 10],
                    "mean": {"a": 9594.0, "p": -0.846}, "peak": {"a": 10593.0, "p": -0.842}},
            "source": "thermal_simulation_IHP: npn13G2_coarse_model, npn13G2_Rth_vs_T_and_P (commit ...)"
        },
        "npn13G2V": {
            "model": "halfspace_footprint",
            "substrate_share": 0.89,
            "rth": {"rule": "power_law", "variable": "Nx", "range": [1, 8],
                    "by": "le", "by_range_um": [1.0, 5.0],
                    "laws": [{"le_um": 1.0, "mean": {"a": 8242.0, "p": -0.853}, "peak": {"a": 9094.0, "p": -0.849}},
                             {"le_um": 1.5, "mean": {"a": 6448.0, "p": -0.822}, "peak": {"a": 7118.0, "p": -0.820}}]},
            "source": "thermal_simulation_IHP: npn13G2L_V_Rth_grid (commit ...)"
        }
    }
}
```

- `fitted_with`: the conditions of the fit. The values hold for this stackup's substrate, EPI and footprint layer;
  a change there is the user's responsibility (the thermal guide says so). gds2palace warns when a coarse model's
  `via_rectangles` differs from the fit's. `substrate_table` names the k(T) table
  of the fit; the results command reads the table itself from the model's stackup.
- `reference`: the conditions of every `Rth` value: backside temperature and power per emitter.
- `mesh_factor`: the footprint term of `R_corr` is `R_halfspace(W, L) · (a − b · h / √(W·L))`, valid for
  `h ≤ max_h_um`.
- `detailed_mesh` (optional): devices without a coarse model that stay detailed in a coarse model, here the
  resistors, need a mesh finer than their body. Their mesh size is the narrowest side of the heat shape times
  `width_fraction` (`detailed_mesh_sizes`); setupThermal enters it as `source_<layer>` in
  `refined_cellsize_override` when coarse is chosen.
- Per device type (the pcell name): `model` names the correction model; `halfspace_footprint` is the only one so far,
  and a device class with other physics adds a model, not a new format. `substrate_share` is the exponent of the
  substrate's k(T) in the Kirchhoff transform of `R_corr`.
- `blocks` (optional): groups of stackup layers whose shapes at a coarse device gds2palace replaces by one block
  each, with a fill factor that keeps the material's share (applied also without `fill_factor_correction`). For a
  via group, the shapes inside the footprint; for a conductor group, the parts inside the footprint, while the
  parts outside it (the wiring) stay as drawn. The layers of one group must agree in kind, z range and material,
  else gds2palace stops with an error; layers that the stackup doesn't have are left out (`EMITTER_CONTACT`, which
  only the SG13G2 stackups of gds2palace 0.13.2 and 0.13.3 have, for the emitter windows that are now on `Cont`). For the npn13G2 the
  groups are its contacts with the emitter windows (0.07 µm wide) and its Metal1: as drawn, they would set the mesh
  at every device. The `Rth` values were fitted with the blocks, so the key belongs to the device data, not to the
  user's settings. A device type without `blocks` keeps its shapes as drawn.
- `rth`: `Rth_device` from the mean and from the peak temperature. One rule type, `power_law`:
  `Rth = a · variable^p` over `range`. A device with a length parameter (`by`) has one law per length in `laws`;
  between two lengths, `log(a)` and `p` are interpolated linearly over `log(length)`. Outside `range` or
  `by_range_um`: no correction, and the CSV says why.
- `source`: where every value comes from, so that the recipe can be run again for another technology.

## 6. Device temperatures: `<model>_temperatures.csv`

One row per heat source. Lines starting with `#` are comments: what the columns mean, and the messages of the run
(section "Messages" of the thermal guide). Readers skip them.

Columns today (setupEM's `python -m setupEM.thermal_results`), which keep their meaning:

| Column | Meaning |
| --- | --- |
| `instance`, `device`, `pcell` | from the thermal map; empty without one |
| `layer` | the heat source's marker layer |
| `power_W` | its power |
| `T_mean_K`, `T_max_K` | the heat source body's volume-weighted mean and hottest node |
| `dT_mean_K`, `dT_max_K` | the same, minus the reference temperature |

Added by the gds2palace results command (`python -m gds2palace.util_thermal_devices <run folder> [--csv <path>]`),
for every row:

| Column | Meaning |
| --- | --- |
| `method` | `detailed` or `coarse` |
| `T_device_mean_K`, `T_device_max_K` | the device's temperature; for `coarse`, the footprint's plus the correction; for `detailed`, equal to `T_mean_K`, `T_max_K` |
| `dT_device_mean_K`, `dT_device_max_K` | the same, minus the reference temperature |
| `R_corr_mean_K_per_W`, `R_corr_max_K_per_W` | the correction at the reference conditions, `coarse` only |
| `note` | empty, or why a value is missing or uncertain, without commas: `no device data`, `outside the data range`, `unheated`, `footprint from bounding box`, `detailed source in a coarse model` |

For a coarse device without data, `T_mean_K`/`T_max_K` hold the footprint's temperature as for any body, and the
`T_device_*`, `dT_device_*` and `R_corr_*` columns stay empty: an uncorrected footprint is too cool and is never
shown as a device temperature. The peak columns of an unheated device stay empty.

## Known gaps

- setupEM drops unknown keys inside a `thermal` row of a `.tsimcfg` when it saves, and never checks
  `data_format`.
- The thermal map is read by two readers that behave differently: gds2palace's `util_thermal_map.read_thermal_map`
  refuses a newer `format` and raises on errors; setupEM's `thermal_results.read_thermal_map` returns `None` on any
  problem. setupEM is to use gds2palace's reader.
- setupEM's `thermal_results.source_temperatures` reads a single `thermal_results*.vtu` file. With MPI that is one
  partition, so its device table is wrong for MPI runs. `thermal_sources.dat` (section 4) replaces it.
