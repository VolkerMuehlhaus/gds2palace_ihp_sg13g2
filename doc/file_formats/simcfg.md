# The setupEM settings file: `<name>.simcfg`

A `.simcfg` file holds everything setupEM needs for one EM model: the layout and stackup files, the simulation
settings and the ports. setupEM saves it with File > Save, opens it with File > Open, and writes the gds2palace
model script from it.

Other programs write a `.simcfg` file too. When the KLayout plug-in klayout_em_export or EMStudio exports a region
of a layout, it writes a `.simcfg` file next to the exported GDS file. The user can then open the export in setupEM
directly, without entering the ports again.

setupThermal uses a file of the same kind, the `.tsimcfg` file. It is described in
[thermal_model_files.md](thermal_model_files.md).

The general rules in [README.md](README.md) apply to this file.

## Example

This is a file written by klayout_em_export for a region with two ports, shortened from
`klayout_em_export/tests/data/1_St_Core_v1_em.simcfg`:

```json
{
    "application": "setupEM",
    "data_format": "1.0",
    "saved_values": {
        "unit": 1e-06,
        "purpose": [0],
        "GdsFile": "1_St_Core_v1_em.gds",
        "SubstrateFile": "SG13G2_FEM_200um.xml",
        "cellname": "Cascode_DegInd_CBias_Sym_Res_tb"
    },
    "ports": [
        {"portnumber": 1, "source_layernum": 201, "target_layername": null, "from_layername": "TopMetal2",
         "to_layername": "Metal5", "direction": "Z", "port_Z0": 50.0, "voltage": 1.0},
        {"portnumber": 2, "source_layernum": 202, "target_layername": null, "from_layername": "TopMetal2",
         "to_layername": "Metal5", "direction": "Z", "port_Z0": 50.0, "voltage": 1.0}
    ]
}
```

The file only contains the input files, the cell and the ports. When setupEM opens it, it takes all other settings
from its own preferences. A file saved by setupEM contains all settings.

## Top-level keys

| Key | Content |
| --- | --- |
| `application` | The program the file belongs to: `"setupEM"` in a `.simcfg` file, `"setupThermal"` in a `.tsimcfg` file. The two kinds of file look alike, and this key tells them apart. If a user opens a setupThermal file in setupEM, setupEM says so and does not load it, and the other way round. A file without this key is not loaded either, but without a message (see "Known problems"). |
| `data_format` | The format number, `"1.0"`. |
| `saved_values` | The settings of the model, described below. |
| `ports` | The ports, described below. If the key is missing, the model has no ports. |
| `elmer_mode` | `true` if the model is for Elmer instead of Palace. If the key is missing, the model is for Palace. |
| `simulator` | The simulator by its name, only if the model is for another one than Palace or Elmer, for example `"openems"`. gds2palace and setupEM don't write this key. A program that doesn't have the simulator should say so and not open the file as a Palace model. setupEM does that in versions after 0.27.0; earlier versions ignore the key. |
| `written_with` | The name of the model script that setupEM wrote from this file, in the same folder. |
| `model_script` | The model script that belongs to this file, relative to the file's folder (since setupEM 0.18.1). A later export uses it to keep the script's settings. |

A file can also have the keys for a split region, described in the section "Split regions" below.

## The settings: `saved_values`

The settings have the same names and meanings as the `settings[...]` entries of a gds2palace model script. They are
described in the gds2palace user's guide. When setupEM writes the model script, it turns each setting into a line
`settings['<name>'] = <value>`, with three exceptions:

- Some keys are not written to the script. `model_basename` and `sim_path` give the file name and folder of the
  script itself. `fdump_enabled` is a switch in setupEM's window. Settings that do not apply to the chosen solver,
  or that the installed gds2palace does not know, are left out too.
- Frequencies are in GHz in the file and in Hz in the script. This applies to `fstart`, `fstop`, `fstep`, and to
  each value in `fpoint` and `fdump`.
- All lengths are in the unit of the layout, given by `unit` (normally 1e-6, which means micrometres).

These settings are in every file:

| Key | Content |
| --- | --- |
| `GdsFile` | The layout file. A relative path is relative to the `.simcfg` file's folder (since setupEM 0.22.0 and klayout_em_export 0.4.0). setupEM writes a path back the way it read it, relative or absolute. |
| `SubstrateFile` | The stackup XML file, with the same path rule. If the file is not found, setupEM also looks in the `.simcfg` file's folder and among the stackup files that come with gds2palace. |
| `cellname` | The cell to read from the layout. |
| `purpose` | The list of GDS datatypes to read. gds2palace calls it `purposelist`. |
| `unit` | The layout unit in metres. |

These settings are written by the export programs when they apply:

| Key | Content |
| --- | --- |
| `boundary` | The boundary condition of each side of the model, in the order xmin, xmax, ymin, ymax, zmin, zmax. Each entry is `"ABC"`, `"PEC"`, `"PMC"` or `"PORTWALL"`. A single string applies to all sides. |
| `margin` | The dielectric around the layout, as one value or one value per side (xmin, xmax, ymin, ymax). |
| `air_around` | The air around the model, as one value or one value per side in the order of `boundary`. |
| `reference_plane_shift` | For each side with port walls, the shift of the reference plane, for example `{"xmin": 60}`. Sides without a shift are left out. |
| `port_wall_extension` | For each side with port walls, the extension of the port wall, a length or `"auto"`. |

## The ports: `ports`

Each port is one entry in the list, in the order of the port numbers.

| Key | Content |
| --- | --- |
| `portnumber` | The port number, starting at 1. It is also the port's position in the resulting `.snp` file. |
| `source_layernum` | The GDS layer that holds the port's shapes. Usually this is layer 200 + port number, but any layer that the stackup does not use is allowed (see [layout_markup.md](layout_markup.md)). |
| `direction` | `X`, `Y`, `Z`, `-X`, `-Y` or `-Z`. `Z` and `-Z` make a via port between two layers. The other directions make an in-plane port on one layer. |
| `target_layername` | For an in-plane port, the stackup layer it lies on. `null` for a via port. |
| `from_layername`, `to_layername` | For a via port, the two layers it connects. `null` for an in-plane port. |
| `port_Z0` | The reference impedance in ohms. 50 if missing. |
| `voltage` | The excitation. 1 if missing. 0 means the port is not excited. |

## Split regions

A region that is too large for one model can be split into pieces. Each piece is simulated as its own model, and
setupEM joins the results into one `.snp` file afterwards. The plug-in's "Export All" command writes such a split
region as a set of files:

- one `.simcfg` file per piece, in a folder `<export>_pieces`. Each is an ordinary `.simcfg` file with a few extra
  keys, listed in the table below.
- one `.simcfg` file for the whole set, `<export>.simcfg`. It has an extra key `pieces` that lists the pieces and
  says how they fit together.

Extra keys in the file of each piece:

| Key | Content |
| --- | --- |
| `piece_of` | The file name of the whole set. |
| `piece` | The name of this piece, such as `p1`. The name `full` is used for a model of the whole region, which can be run for comparison. |
| `fingerprint` | A checksum of the piece's geometry, ports and stackup. As long as it does not change, setupEM reuses the piece's earlier result instead of simulating it again. |
| `wall_sides` | The sides of the piece that are port walls (`xmin`, `xmax`, `ymin`, `ymax`). setupEM fills it in from `boundary` for files of older exports. |
| `own_settings` | Mesh settings that the user changed for this piece alone. setupEM writes this key. |

The `pieces` key in the file of the whole set looks like this:

```json
"pieces": {
    "version": 1,
    "folder": "<export>_pieces",
    "cell": "TOP",
    "stackup": "D:/stackups/SG13G2_FEM_200um.xml",
    "pieces": [
        {"name": "p1", "box": [0, 0, 400, 300], "gds": "<export>_pieces/p1.gds", "simcfg": "<export>_pieces/p1.simcfg",
         "portmap": "<export>_pieces/p1_portmap.json", "fingerprint": "<checksum>", "ports": {"1": 1, "2": 5}}
    ],
    "links": [{"ports": [["p1", 2], ["p2", 1]], "cut": [400, 120, 400, 180], "line": ["TopMetal2", 120, 180],
               "layer": "TopMetal2"}],
    "external": [{"port": 1, "piece": "p1", "piece_port": 1, "layout_port": 1}],
    "ground": [[8, 10.0, 10.0]],
    "full": "<export>_pieces/full.simcfg"
}
```

- `pieces` lists the pieces. Each entry gives the piece's name, its box in micrometres, its files (relative to the
  folder of the whole set's file), its checksum, and in `ports` which port of the piece is which port of the
  layout.
- `links` lists the pairs of piece ports that face each other across a cut. These ports are connected when the
  results are joined. Each entry also gives the cut line in micrometres and its layer.
- `external` lists the ports of the joined result, and which piece port each of them is.
- `ground` lists the points that the user marked as ground, as `[layer, x, y]`.
- `full` is the file of a model of the whole region.
- `version` is the format number of this section, 1.

setupEM changes the `saved_values` of these files when the user edits settings, but it never changes the `pieces`
section.

## Which program reads and writes what

setupEM reads and writes all of the keys above. When it saves to the file it opened, it keeps top-level keys it
does not know. When it saves under a new name, it drops them.

klayout_em_export writes a new file with `application`, `data_format`, `saved_values` and `ports`. In
`saved_values` it writes `unit`, `purpose`, `GdsFile`, `SubstrateFile`, `cellname`, and `boundary` when the region
has port walls. If a setupEM file already exists, it updates that file and keeps everything else in it. It reads
`pieces` when the user imports the results of a split region.

EMStudio writes the same keys as klayout_em_export. It also keeps the settings of an existing file.

Every program that updates an existing file should keep the keys it does not know: another program may need them.

## Known problems

- setupEM opens a file without the `application` key without loading anything and without a message.
- No program checks `data_format` or the `version` of the `pieces` section yet. This has to be added before either
  format changes.
- klayout_em_export writes `GdsFile` and `SubstrateFile` as absolute paths, also in a thermal export, although a
  comment in its code says relative. All readers accept both kinds of path.
- When klayout_em_export exports a region again, it replaces the whole port list of the existing `.simcfg` file.
  Changes that the user made to the ports in setupEM are lost, without a warning.
- If the file is still open in setupEM when the plug-in writes it again, setupEM 0.27.0 and earlier keep the old ports
  and write them back with File > Save. Later versions say that the file was changed, and ask.
- klayout_em_export can read a top-level key `ground` when it imports pieces, but no program writes it there. The
  ground points are written inside the `pieces` section.
- When a port wall's ports are gone from the layout, klayout_em_export removes that side's port wall from
  `boundary`, together with its settings. EMStudio keeps it.
