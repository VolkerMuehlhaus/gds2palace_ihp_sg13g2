# The setupEM settings file: `<name>.simcfg`

The settings and ports of one EM model, in a form that setupEM opens and saves. setupEM writes the model script
from it. The KLayout EM Export plug-in (klayout_em_export) and EMStudio write one next to an exported layout, so
that setupEM can open the export directly. The thermal counterpart, `<name>.tsimcfg` for setupThermal, has the same
frame with a `thermal` list instead of `ports`; see [thermal_model_files.md](thermal_model_files.md), section 1.

The rules for all files in [README.md](README.md) apply: UTF-8 JSON, readers ignore keys they don't know, paths
relative to the file's folder unless absolute.

## Example

An export of klayout_em_export with two via ports (from `klayout_em_export/tests/data/1_St_Core_v1_em.simcfg`,
shortened):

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

setupEM fills every setting the file doesn't have from its preferences, so an export needs only the files, the
cell and the ports.

## Top-level keys

| Key | Type | Meaning | Written by |
| --- | --- | --- | --- |
| `application` | `"setupEM"` | The program the file is for. setupEM refuses a file without it or with `"setupThermal"` ("Wrong application"), and a `.tsimcfg` by its suffix. | all writers |
| `data_format` | `"1.0"` | Format number. Always `"1.0"` so far; no reader checks it yet (see "Known gaps"). | all writers |
| `saved_values` | object | The model's settings (below). | all writers |
| `ports` | array | The ports (below). Missing: no ports. | all writers |
| `elmer_mode` | bool | `true`: the model is for Elmer instead of Palace. Missing: Palace. | setupEM |
| `written_with` | string | The model script that Create Model wrote from this file, a file name in the same folder. | setupEM (Create Model) |
| `model_script` | string | The model script this file belongs to, relative to the file's folder (setupEM 0.18.1). Lets the next export keep the script's settings. | setupEM |
| `pieces` | object | Only in the set file of a split region: the pieces and how they join (below). | klayout_em_export (Export All) |
| `piece_of`, `piece` | string | In each piece's file: the set file's name and the piece's name (`"full"` for the whole region). | klayout_em_export |
| `fingerprint` | string | In each piece's file: SHA-256 of its geometry, ports and stackup; setupEM reuses a piece's result while it is unchanged. | klayout_em_export |
| `wall_sides` | array | In each piece's file: the sides (`xmin`, `xmax`, `ymin`, `ymax`) that are port walls. setupEM fills it in from `boundary` for older exports. | klayout_em_export, setupEM |
| `own_settings` | object | In a piece's file: the mesh settings that this piece has of its own, not the region's. | setupEM |

## `saved_values`

The model's settings, by the names and meanings of the model script's `settings[...]` (see the settings in the
gds2palace user's guide). setupEM writes each key as `settings['<key>'] = <value>`, with these exceptions:

- **Not written to the script:** `model_basename` and `sim_path` (the script's own file name and folder),
  `fdump_enabled` (a GUI switch), and settings that the chosen solver or the installed gds2palace doesn't have
  (e.g. `iterative` for Palace, `conductor_model` for Elmer).
- **Units:** `fstart`, `fstop`, `fstep` and each value of `fpoint` and `fdump` are in GHz in the file and in Hz in
  the script. Every other length is in the layout's unit (`unit`, normally 1e-06: µm).

The keys that every model has, and those that tools other than setupEM write:

| Key | Type | Meaning |
| --- | --- | --- |
| `GdsFile` | string | The layout. Relative: to the file's folder (setupEM 0.22.0, klayout_em_export 0.4.0); setupEM writes it relative again when it was relative. |
| `SubstrateFile` | string | The stackup XML. Same rule for relative paths. If it is not found, setupEM also looks in the file's folder and among the stackups bundled with gds2palace. |
| `cellname` | string | The cell to read from `GdsFile`. |
| `purpose` | array of int | The GDS datatypes to read (gds2palace's `purposelist`). |
| `unit` | number | The layout's unit in m. |
| `boundary` | string or 6 strings | Boundary per side, in the order xmin, xmax, ymin, ymax, zmin, zmax: `"ABC"`, `"PEC"`, `"PMC"` or `"PORTWALL"`. One string: all sides. |
| `margin` | number or 4 numbers | Dielectric around the layout, per side xmin, xmax, ymin, ymax. |
| `air_around` | number or 6 numbers | Air around the model, per side as `boundary`. |
| `reference_plane_shift` | object | Per port wall side (`"xmin"`, ...): the de-embedding reference plane shift. Only sides with a value other than 0. |
| `port_wall_extension` | object | Per port wall side: the extension, a number or `"auto"`. |
| `model_basename`, `sim_path` | string | Where Create Model writes the model: script name and folder. |

## `ports`

One object per port, in port number order:

| Key | Type | Meaning |
| --- | --- | --- |
| `portnumber` | int | The port's number, from 1; also its place in the `.snp`. |
| `source_layernum` | int | The GDS layer of the port's shape, by convention 200 + `portnumber` (see [layout_markup.md](layout_markup.md)). |
| `direction` | string | `X`, `Y`, `Z`, `-X`, `-Y` or `-Z` (setupEM upper-cases it). With `Z`: a via port between two layers; otherwise an in-plane port. |
| `target_layername` | string or null | In-plane port: the stackup layer it sits on. Via port: null. |
| `from_layername`, `to_layername` | string or null | Via port: the layers it connects. In-plane port: null. |
| `port_Z0` | number | Reference impedance in Ω. Missing: 50. |
| `voltage` | number | Excitation voltage. Missing: 1. |

## `pieces`: a split region

klayout_em_export's Export All writes a region that is split into pieces as one set file, `<export>.simcfg`, with
this section, and one ordinary `.simcfg` per piece in `<export>_pieces/`. setupEM runs the pieces and joins their
results into one `.snp` (`join_pieces`).

```json
"pieces": {
    "version": 1,
    "folder": "<export>_pieces",
    "cell": "TOP",
    "stackup": "D:/stackups/SG13G2_FEM_200um.xml",
    "pieces": [
        {"name": "p1", "box": [0, 0, 400, 300], "gds": "<export>_pieces/p1.gds", "simcfg": "<export>_pieces/p1.simcfg",
         "portmap": "<export>_pieces/p1_portmap.json", "fingerprint": "<sha256>", "ports": {"1": 1, "2": 5}}
    ],
    "links": [{"ports": [["p1", 2], ["p2", 1]], "cut": [400, 120, 400, 180], "line": ["TopMetal2", 120, 180],
               "layer": "TopMetal2"}],
    "external": [{"port": 1, "piece": "p1", "piece_port": 1, "layout_port": 1}],
    "ground": [[8, 10.0, 10.0]],
    "full": "<export>_pieces/full.simcfg"
}
```

- `pieces[]`: each piece's name (`p1`, `p2`, ...; the name of its box on layer 800/0), box in µm, its files
  (relative to the set file's folder), fingerprint, and `ports`: piece port number to layout port number.
- `links[]`: two piece ports that face each other across a cut, the cut's line in µm and its layer.
- `external[]`: the ports of the joined result, and which piece port each one is.
- `ground[]`: ground marks, `[layer, x, y]`.
- `full`: a model of the whole region, for comparison.
- `version`: 1. No reader checks it yet.

setupEM rewrites the set file's `saved_values` and each piece's file, never the `pieces` section.

## Writers and readers

| Program | Reads | Writes |
| --- | --- | --- |
| setupEM | everything above | everything; Save keeps top-level keys it doesn't know, Save Config to another file doesn't |
| klayout_em_export | `application`, `saved_values` (to keep them), `pieces` (Import Pieces) | a new file: `application`, `data_format`, `saved_values` (`unit`, `purpose`, `GdsFile`, `SubstrateFile`, `cellname`, `boundary` for port walls), `ports`; an existing setupEM file is updated in place, all other keys kept |
| EMStudio (Export EM Layout) | an existing file's `saved_values`, to keep them | as klayout_em_export, without removing port walls that are no longer there |

## Known gaps

- No reader checks `data_format` or `pieces.version`. The rules of [README.md](README.md) need it before either
  changes meaning.
- klayout_em_export writes absolute `GdsFile` and `SubstrateFile` (`simcfg.write_simcfg`, also the thermal export),
  although a comment in `simcfg.py` says relative and its test fixture has relative paths. Every reader accepts both.
- A key `ground` at the top level is read by klayout_em_export's Import Pieces but written by nobody; the writer
  puts `ground` inside `pieces`.
- EMStudio keeps a port wall side in `boundary` after its port is gone; klayout_em_export removes it and its
  per-side settings.
