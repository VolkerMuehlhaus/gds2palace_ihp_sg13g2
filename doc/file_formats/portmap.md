# The port map: `<name>_portmap.json`

The KLayout EM Export plug-in (klayout_em_export) numbers the ports of an export 1, 2, 3, ... without gaps, but the
designer may have used any layers from 201 to 299 in the layout. The port map records how each exported port
relates to its port in the layout and, for ports at replaced devices, to which device terminal it belongs. The
plug-in's SPICE wrapper (`tools/spice_wrapper.py`) and its circuit tools need it to connect an EM result to the
devices again. gds2palace and setupEM don't read it.

The rules for all files in [README.md](README.md) apply. The port map has no format number yet (see
"Known gaps").

## Example

From `klayout_em_export/examples/cascode/em_result/cascode_em_portmap.json`, shortened:

```json
{
  "note": "port = number in the .simcfg and .snp, layer = its layer in the exported GDS; ...",
  "ports": [
    {"port": 1, "layer": 201, "layout_port": 1, "layout_layer": 201, "in_simcfg": true,
     "settings": " Z TopMetal2 -> Metal5, Z0 50 Ohm", "direction": "Z",
     "net": 0, "ground_net": false, "signal_layer": "TopMetal2", "net_name": "Cas_out"},
    {"port": 3, "layer": 203, "layout_port": 3, "layout_layer": 203, "in_simcfg": true,
     "settings": " Z Metal1 -> REF_FOR_TRANSISTOR, Z0 50 Ohm", "direction": "Z",
     "device": "npn13G2@-7230,590", "terminal": "B",
     "net": 2, "ground_net": false, "signal_layer": "Metal1", "net_name": "Cas_in"},
    {"port": 15, "layer": 215, "layout_port": 15, "layout_layer": 215, "in_simcfg": true,
     "settings": " Z Metal2 -> Metal5, Z0 50 Ohm", "direction": "-Z",
     "net": 4, "ground_net": false, "signal_layer": "Metal2", "net_name": "Cas_Bias"}
  ],
  "devices": {
    "npn13G2@-7230,590": {"pcell": "npn13G2",
                          "params": {"model": "npn13G2", "Nx": "8", "Ny": "1", "le": "0.9u", "we": "0.07u"}},
    "rhigh_CDNS_785835985924@-28550,6940": {"pcell": "rhigh", "params": {"label": "rhigh r=2.997k"}}
  },
  "technology": "ihp_sg13"
}
```

## Top-level keys

| Key | Type | Meaning |
| --- | --- | --- |
| `note` | string | Fixed explanatory text for a human reader. |
| `ports` | array | One row per exported port, by exported layer. |
| `devices` | object | Only devices that were replaced by ports: `<device id>` → `{"pcell": ..., "params": {...}}`. The device id is `<cell>@<x>,<y>`, the device's cell name (the pcell's name, or a static cell's such as `rhigh_CDNS_...`) and its position in database units of the layout. `pcell` is the device type. Every parameter value is a string, as the layout has it (`"0.9u"`); static cells have only their `label`. |
| `technology` | string, optional | The plug-in's technology module of the layout (`ihp_sg13` covers SG13G2 and SG13CMOS5L, `generic` otherwise). Readers assume `ihp_sg13` when it is missing (maps from before klayout_em_export 0.2.1). |

## Per port, in `ports`

| Key | Type | Meaning |
| --- | --- | --- |
| `port` | int | The port number in the `.simcfg` and the `.snp`. |
| `layer` | int | The port's GDS layer in the exported file. Usually `200 + port`, but layers of the stackup in that range are skipped (e.g. 250 and 251 in the IHP stackups). |
| `layout_port`, `layout_layer` | int | The port's number and layer in the source layout (`layout_port = layout_layer - 200`). |
| `in_simcfg` | bool | `true`: the port is complete and in the `.simcfg`. `false`: its shapes are exported, but its settings are missing. |
| `settings` | string or null | The port's settings as a human-readable text, for information only. Programs read the settings from the `.simcfg`. |
| `direction` | string, optional | `"Z"` or `"-Z"`: a via port's direction as exported, chosen so that every via port has its signal metal (`signal_layer`) on the same end. Only when the signal end is known. |
| `device`, `terminal` | string, optional | For a port at a replaced device: the device id (a key of `devices`) and the terminal name (`B`, `C`, `E`, `PLUS`, `MINUS`, ...). Missing: an ordinary port (a pad). |
| `net` | int, optional | Net number. Ports on the same net share it. |
| `ground_net` | bool, optional | `true` if the net is the ground net. |
| `signal_layer` | string or null, optional | The metal at the port's signal end; `null` when ambiguous. |
| `net_name` | string, optional | The net's text label in the layout (klayout_em_export 0.5.0 and newer). |

## Writers and readers

| Program | Writes | Reads |
| --- | --- | --- |
| klayout_em_export, EM export (`ports.port_map`) | `<name>_portmap.json` next to the exported GDS, and `<export>_pieces/p<N>_portmap.json` for each piece of a split region | |
| klayout_em_export, SPICE wrapper | | `ports[]` with `in_simcfg`, `device`, `terminal`, `devices`, `net`, `ground_net`, `net_name`, `signal_layer`, `technology` |
| klayout_em_export, Import Pieces | | `ports[].port`, `layout_layer` |
| EMStudio (Export EM Layout) | its own port map, see "Known gaps" | |

## Known gaps

- No format number. A change of meaning needs one first (see [README.md](README.md)).
- **Nothing keeps the port map and the `.simcfg` in step.** The export writes the same numbers into both, and
  setupEM keeps them (port *n* in row *n*). But when a user deletes, adds or moves a port in setupEM afterwards,
  the `.snp` follows the new numbers and the port map keeps the old ones. The SPICE wrapper takes the port map's
  `port` as the `.snp` index and checks only the number of ports, so a moved port connects device terminals to
  the wrong `.snp` port without a message. The fix: join the port map and the `.simcfg` by the exported GDS layer
  (`layer` against `source_layernum`) and stop on a mismatch.
- A re-export from KLayout replaces the `.simcfg`'s whole `ports` list: port edits made in setupEM are lost
  without a warning (the other settings are kept).
- `layout_port` is always `layout_layer - 200`. A setupEM model of the source layout that numbers its port layers
  differently is not read for port numbers (only for its datatypes).
- EMStudio puts exported port *n* on layer `200 + n` without skipping the stackup's layers in that range (e.g.
  `SUBGND` on 250, `BACKSIDEGND` on 251), so its port 50 or 51 would land on a stackup layer.
- EMStudio writes a port map that differs: `settings` holds the encoded property text (`port:dir=...`, see
  [layout_markup.md](layout_markup.md)) instead of the readable form, `layer` is always `200 + port`, `direction`
  is always written, `devices` is always empty, the net keys and `technology` are missing, and a key
  `exported_by: "EMStudio"` is added.
