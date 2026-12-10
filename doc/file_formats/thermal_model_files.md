# Files of a thermal model

A thermal model passes through several programs:

1. The KLayout plug-in klayout_em_export cuts a region out of the layout and exports it, with a marker for each
   heated device.
2. setupThermal (or IHP's EMStudio) sets up the model: the power of each device, the heat sink, the mesh.
3. gds2palace builds the model, and Elmer solves it.
4. gds2palace reads Elmer's result and computes the temperature of each device.

The programs pass their data to each other in a few files, some next to the layout and some in the folder of the
simulation run. This document describes these files: what each holds, which program writes it and which reads it.

The general rules in [README.md](README.md) apply. In addition, all values in these files have fixed units: lengths
in µm, temperatures in K, powers in W and thermal resistances in K/W. Where a key has another unit, its name says
so, with an ending such as `_um`, `_um2`, `_K`, `_W` or `_K_per_W`.

| File | Where | Written by | Read by |
| --- | --- | --- | --- |
| `<name>.tsimcfg` | next to the GDS file | klayout_em_export, setupThermal, gds2palace (when it fills in powers) | setupThermal, klayout_em_export, gds2palace |
| `<gds name>_thermalmap.json` | next to the GDS file | klayout_em_export | gds2palace, setupThermal, klayout_em_export |
| `thermal_sources.json` | run folder | gds2palace, when it builds the model | gds2palace, when it computes the device temperatures |
| `thermal_sources.dat` | run folder | Elmer | gds2palace, when it computes the device temperatures |
| `thermal_data/<technology>.json` | inside the gds2palace package | the gds2palace developers | gds2palace, setupThermal |
| `<model>_temperatures.csv` | run folder or model folder | gds2palace (also when setupThermal shows the results) | users, circuit simulators |

## 1. The setupThermal file: `<name>.tsimcfg`

This file holds the settings and the heat sources of one thermal model. setupThermal opens and saves it, and
writes the model script from it. It works like setupEM's [`.simcfg` file](simcfg.md).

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

`application` is always `"setupThermal"`. A program refuses the file if it has another value.

`saved_values` holds the model's settings. They have the same names and meanings as the `settings[...]` entries of
a gds2palace model script, and each becomes one line of the script. The input files (`GdsFile`, `SubstrateFile`,
`cellname`, `purpose`) are included. One setting belongs to the coarse device models: `device_heat_sources` is
`"detailed"` or `"coarse"`. If it is missing, the model is detailed.

`thermal` lists the heat sources and the boundaries with a fixed temperature:

- A heat source has `type` `"source"` and its `power` in W. If its marker layer holds several shapes, the power is
  the total of all of them.
- A boundary with a fixed temperature has `type` `"constanttemp"` and its temperature `temp` in K.
- For both, `source_layernum` is the marker layer in the GDS file, and `target_layername` is the stackup layer
  whose height the object takes. When the plug-in exports a region, it does not know yet where the heat sink
  should be. It then writes the region outline as a boundary with an empty `target_layername`, which the user has
  to fill in.

In a coarse model, gds2palace replaces a device's heat source shapes by a single rectangle, and also changes the
layer it is placed in (see section 2). The entries in `thermal` stay the same in both kinds of model.

## 2. The thermal map: `<gds stem>_thermalmap.json`

A heat source in the GDS file is just a shape on a marker layer. The thermal map says which device each marker
layer belongs to. klayout_em_export writes it with every thermal export, next to the exported GDS file, with the
same name plus `_thermalmap.json`. The other programs find it by this name.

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

The top-level keys:

| Key | Content |
| --- | --- |
| `format` | The format number, 1. |
| `technology` | The plug-in's technology module for the layout. `ihp_sg13` covers SG13G2 and SG13CMOS5L. It decides which device data file is used (section 5). The programs do not check it against the stackup of the model. |
| `gds`, `cellname` | The exported GDS file and its cell. |
| `outline_layer` | The marker layer of the region outline. |
| `lvsdb`, `user_markers`, `note` | Used by the plug-in when the region is exported again. Other programs ignore them. |

Each heat source is one entry in `sources`:

| Key | Content |
| --- | --- |
| `layer` | The heat source's marker layer, in the GDS file and in the `.tsimcfg` file. All programs use this number to find the device that belongs to a heat source. |
| `device` | The device in the layout, as `<pcell>@<x>,<y>` in database units of its cell. |
| `instance`, `lvs_name` | The device's name in the schematic, taken from LVS, or `null`. |
| `pcell` | The device type. |
| `params` | The device parameters as the layout has them. They are strings with units, such as `"0.9u"`. Pcells and fixed cells may write the same value differently (`"0.9u"`, `"0.90u"`), so all programs read them with the same function in gds2palace. |
| `bbox_um`, `area_um2`, `polygons`, `heat_area_from`, `target_layer` | The detailed heat source shapes as exported: their bounding box, area, number of polygons, where they come from, and the stackup layer they are placed in. |
| `cut_by_region` | `true` if the edge of the export region cuts through the device. |
| `footprint` | The rectangle that replaces the device's heat shapes in a coarse model. If it is missing, the device has no coarse model. Its keys are described below. |

The keys of `footprint`:

| Key | Content |
| --- | --- |
| `rect_um` | The rectangle `[x1, y1, x2, y2]`, in the coordinates of the exported GDS file. |
| `target_layer` | The stackup layer that the rectangle is placed in. For SG13G2 this is `Activ`. |
| `from` | `"shape"` if the rectangle is a drawn shape of the device (for SG13G2 the `TRANS` rectangle). `"bbox"` if no such shape exists: the rectangle is then the bounding box of the heat shapes, enlarged to at least 5 µm in each direction. |
| `cut_by_region` | `true` if the edge of the export region cuts through the rectangle. Such a device stays detailed in a coarse model. |

All coordinates in the map belong to the GDS file as it was exported. If a model script reads the GDS file shifted
or mirrored (the `offset_x`, `offset_y` and `mirror` arguments of `read_gds`), the map would have to be shifted or
mirrored too. This is not implemented, so gds2palace refuses to build a coarse model in that case.

## 3. The model's record: `thermal_sources.json`

When gds2palace builds a thermal model, it writes this file into the run folder (`elmer_model/<model>_data/`). It
records everything that is needed later to compute the device temperatures. With it, the run folder alone is
enough for that step, and no program has to pass anything on.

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

The top-level keys:

| Key | Content |
| --- | --- |
| `stackup`, `gds` | The files the model was built from, or `null` if gds2palace does not know them. |
| `thermal_map`, `technology` | The thermal map and its technology, or `null` for a model without a map. |
| `reference_temperature_K` | The lowest fixed temperature in the model. All temperature rises are measured from it. |
| `via_rectangles` | Whether the vias of the model were drawn as rectangles, as in every coarse model. |
| `substrate_table` | The table of the substrate's thermal conductivity over temperature that the device data were fitted with (section 5), as the model's stackup gives it. `points` is `null` if the stackup has no such table. The whole key is `null` in a model without coarse devices. The temperature calculation takes the table from here, so it does not need the stackup file. |

Each heat source is one entry in `sources`:

| Key | Content |
| --- | --- |
| `body` | The name of the heat source's body in Elmer, `source_<layer>`. |
| `method` | `"detailed"` or `"coarse"`. |
| `footprint_um`, `footprint_rect_um`, `footprint_from` | Only for coarse devices: the size of the footprint (width, length), its rectangle in the coordinates of the GDS file, and where it comes from. |
| `mesh_size_um` | The mesh size at the heat source: `refined_cellsize`, or the value that `refined_cellsize_override` sets for this source. |
| `blocks` | Only for coarse devices whose device data name `blocks` (section 5): the shapes of the device that became one block each. Each block is named by its first layer and lists its layers, the number of shapes, its rectangle (`rect_um`) and its fill factor: the area of the shapes inside the footprint over the area of the block. |
| `device`, `instance`, `pcell`, `params` | Copied from the thermal map. `null` without a map. |
| `note` | Present only when a heat source of a coarse model stays detailed. It says why, for example `not in the thermal map`, `no footprint` or `footprint cut by the region`. |

The sources are listed by device, and the layer is just one key of each entry. The format therefore does not
depend on there being one marker layer per device.

## 4. Temperature per heat source: `thermal_sources.dat`

Elmer writes this file into the run folder. gds2palace makes it do so: it adds a solver to every thermal `case.sif`
that saves, for each heat source body, the average temperature over the body's volume and the temperature of its
hottest point.

- `thermal_sources.dat` holds one line with all values in K.
- `thermal_sources.dat.names` names the columns, for example `body int mean: temperature mask source_202` and
  `body max: temperature mask source_202`. When Elmer runs on several processes (MPI), it adds a space and `: mpi_max`
  to the names of the maximum values. Readers take the layer number from the body name and ignore the rest.

With MPI, each process solves only a part of the model. Elmer combines the values of all parts before it writes
this file, so the values are those of the whole body. The `thermal_results*.vtu` files, in contrast, hold one part
each.

## 5. Device data: `thermal_data/<technology>.json`

A coarse model replaces a device by a simple rectangle, its footprint, and can use a coarse mesh there. The
footprint is cooler than the real device. The device data say how much to add to the footprint's temperature to
get the device's temperature. These corrections were fitted to detailed models in the study thermal_simulation_IHP.

There is one file per technology, inside the gds2palace package, in `workflow/gds2palace/thermal_data/`. gds2palace
chooses the file by the `technology` of the thermal map, and the entry in it by the device's `pcell`. A technology
or device without data has no coarse model. The programs say so, and never use the data of another technology.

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

`fitted_with` records the conditions of the fit. The data hold for the substrate, EPI layer and footprint layer of
this stackup. If a user changes these layers, the data may no longer fit; the thermal guide points this out.
`substrate_table` names the table of the substrate's thermal conductivity over temperature that was used. The
values of the table are read from the model's stackup. `via_rectangles` says whether the fit was made with the
vias drawn as rectangles; gds2palace warns when a coarse model differs from that.

`reference` gives the conditions under which all `rth` values hold: the backside temperature and the power per
emitter.

`mesh_factor` describes how the footprint's temperature depends on the mesh size h. The part of the correction that
belongs to the footprint is `R_halfspace(W, L) · (a − b · h / √(W·L))`, valid up to `h = max_h_um`.

`detailed_mesh` is optional. It lists devices without a coarse model, here the resistors, which stay detailed even
in a coarse model. They need a mesh finer than their own size. Their mesh size is the narrowest side of the heat
shape times `width_fraction`. When the user chooses coarse, setupThermal enters this size for each such resistor
in `refined_cellsize_override`.

`devices` has one entry per device type, named by its pcell:

- `model` names the kind of correction. `halfspace_footprint` is the only one so far. A device class with other
  physics would get a new kind of correction, not a new file format.
- `substrate_share` is the share of the substrate in the temperature dependence of the correction.
- `blocks` is optional. It lists groups of stackup layers. At a coarse device, gds2palace replaces the device's
  shapes on each group by one block, with a fill factor that keeps the share of the material. For a group of via
  layers these are the shapes inside the footprint. For a group of metal layers these are the parts inside the
  footprint; the wiring outside it stays as drawn. For the npn13G2 the groups are its contacts with the emitter
  windows, and its Metal1: as drawn, these small shapes would force a fine mesh at every device. The layers of one
  group must have the same type, height and material. A layer that the stackup does not have is left out; this
  is how `EMITTER_CONTACT` is handled, which only the SG13G2 stackups of gds2palace 0.13.2 and 0.13.3 have. The
  `rth` values were fitted with the blocks, so `blocks` belongs to the device data and is not a user setting. A
  device type without `blocks` keeps its shapes.
- `rth` gives the device's thermal resistance from its average temperature (`mean`) and from its hottest point
  (`peak`). The only rule so far is `power_law`: `Rth = a · variable^p`, valid within `range`. For a device with a
  length parameter (`by`), there is one law per length, in `laws`. Between two lengths, `log(a)` and `p` are
  interpolated linearly over the logarithm of the length. Outside `range` or `by_range_um` there is no correction,
  and the temperature file says why.
- `source` says where each value comes from, so that the fit can be repeated for another technology.

## 6. Device temperatures: `<model>_temperatures.csv`

This file has one row per heat source. Lines that start with `#` are comments. They explain the columns and list
the messages of the run (see the section "Messages" of the thermal guide). Programs that read the file skip them.

gds2palace writes the file with `python -m gds2palace.util_thermal_devices <run folder> [--csv <path>]`.
setupThermal uses the same function when it shows the results.

These columns describe the heat source:

| Column | Content |
| --- | --- |
| `instance`, `device`, `pcell` | From the thermal map. Empty without a map. |
| `layer` | The heat source's marker layer. |
| `power_W` | Its power. |
| `T_mean_K`, `T_max_K` | The average temperature over the heat source's body and the temperature of its hottest point. |
| `dT_mean_K`, `dT_max_K` | The same, minus the reference temperature. |

These columns give the device's temperature:

| Column | Content |
| --- | --- |
| `method` | `detailed` or `coarse`. |
| `T_device_mean_K`, `T_device_max_K` | The device's temperature. For a coarse device, this is the footprint's temperature plus the correction. For a detailed device, it equals `T_mean_K` and `T_max_K`. |
| `dT_device_mean_K`, `dT_device_max_K` | The same, minus the reference temperature. |
| `R_corr_mean_K_per_W`, `R_corr_max_K_per_W` | The correction, at the reference conditions. Coarse devices only. |
| `note` | Empty, or the reason why a value is missing or uncertain: `no device data`, `outside the data range`, `unheated`, `footprint from bounding box` or `detailed source in a coarse model`. It contains no commas. |

For a coarse device without device data, `T_mean_K` and `T_max_K` hold the footprint's temperature, as for any
heat source. The `T_device_*`, `dT_device_*` and `R_corr_*` columns stay empty, because the footprint alone is too
cool to be shown as the device's temperature. For a device without power, the columns of the hottest point stay
empty.

## Known problems

- When setupThermal saves a `.tsimcfg` file, it drops keys it does not know from the entries in `thermal`. It does not
  check `data_format`.
- For models built by a gds2palace version without `thermal_sources.json`, setupThermal still reads the
  temperatures from a `thermal_results*.vtu` file. With MPI, such a file holds only part of the model, so the
  device temperatures are then wrong.
