# The port map: `<name>_portmap.json`

When the KLayout plug-in klayout_em_export exports a region, it gives the ports of the export new numbers: 1, 2, 3
and so on, without gaps. The designer may have numbered the ports in the layout differently, and some ports belong
to devices that the plug-in replaced by ports. The port map records this. For each exported port, it gives the
port's number in the layout and, where it applies, the device and terminal it belongs to.

The plug-in's SPICE wrapper uses the port map to build a circuit from the EM result: it connects the device models
to the right ports of the `.snp` file. gds2palace and setupEM do not read the port map.

The plug-in writes the port map next to the exported GDS file. The general rules in [README.md](README.md) apply to
it. The port map has no format number yet.

## Example

Shortened from `klayout_em_export/examples/cascode/em_result/cascode_em_portmap.json`:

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

Port 1 is an ordinary port on a pad. Port 3 is the base terminal of a transistor that the plug-in replaced by
ports. Its entry in `devices` gives the transistor's type and parameters.

## Top-level keys

| Key | Content |
| --- | --- |
| `note` | A short explanation for a human reader. Programs ignore it. |
| `ports` | One entry per exported port, described below. |
| `devices` | The devices that the plug-in replaced by ports. Each device has an id of the form `<cell>@<x>,<y>`: the name of the device's cell and its position in database units of the layout. The cell name is the pcell name, or for a fixed cell a name such as `rhigh_CDNS_...`. For each device, `pcell` gives the device type and `params` its parameters. The parameter values are strings, as the layout has them (`"0.9u"`). Fixed cells have only a `label`. |
| `technology` | The plug-in's technology module for the layout: `ihp_sg13` for SG13G2 and SG13CMOS5L, `generic` for others. Port maps from before klayout_em_export 0.2.1 do not have it; readers then assume `ihp_sg13`. |

## Each port: the entries of `ports`

| Key | Content |
| --- | --- |
| `port` | The port's number in the `.simcfg` file and in the `.snp` file. |
| `layer` | The GDS layer of the port in the exported file. Usually this is 200 + `port`, but the plug-in skips layers that the stackup uses, such as 250 and 251 in the IHP stackups. |
| `layout_port` | The port's number in the layout. |
| `layout_layer` | The port's GDS layer in the layout. `layout_port` is always `layout_layer` − 200. |
| `in_simcfg` | `true` if the port is in the `.simcfg` file. `false` if its settings are incomplete: the plug-in then exports its shapes, but not the port. |
| `settings` | The port's settings as readable text. This is for information only. Programs take the settings from the `.simcfg` file. |
| `direction` | `"Z"` or `"-Z"`, the direction of a via port. The plug-in chooses it so that all via ports have their signal side at the same end. Missing if the plug-in could not tell which side is the signal side. |
| `device`, `terminal` | Only for a port at a replaced device: the device id (a key of `devices`) and the terminal name, such as `B`, `C`, `E`, `PLUS` or `MINUS`. A port without these keys is an ordinary port, usually on a pad. |
| `net` | A number for the net the port is on. Ports on the same net have the same number. |
| `ground_net` | `true` if the port is on the ground net. |
| `signal_layer` | The metal at the port's signal side. `null` if the plug-in could not tell. |
| `net_name` | The name of the port's net, from the text labels in the layout (since klayout_em_export 0.5.0). |

## Which program reads and writes what

klayout_em_export writes the port map with every EM export. For a split region, it writes one port map per piece,
`<export>_pieces/p<N>_portmap.json`.

The plug-in's SPICE wrapper reads the ports with `in_simcfg` set to `true`, and from them `device`, `terminal`,
`net`, `ground_net`, `net_name` and `signal_layer`. It also reads `devices` and `technology`.

The plug-in's Import Pieces command reads `port` and `layout_layer`.

EMStudio writes a port map of its own, which differs; see below.

## Known problems

- The port map has no format number. It needs one before any key changes its meaning.
- Nothing keeps the port map and the `.simcfg` file in step. Right after the export, both have the same port
  numbers, and setupEM keeps them when it opens the file. But if the user then deletes, adds or moves a port in
  setupEM, the `.snp` file follows the new numbers while the port map keeps the old ones. The SPICE wrapper uses
  `port` as the position in the `.snp` file and only checks that the number of ports matches. A moved port
  therefore connects a device to the wrong port of the `.snp` file, without a message. The fix is for the SPICE
  wrapper to match the port map and the `.simcfg` file by the GDS layer (`layer` against `source_layernum`) and to
  stop when they do not agree.
- `layout_port` is always the layer number minus 200. If the designer has a setupEM model of the layout that
  numbers the ports differently, the plug-in does not use those numbers.
- EMStudio's port map differs from the plug-in's in several ways. Its `settings` holds the coded text of GDS
  property 200 (see [layout_markup.md](layout_markup.md)) instead of readable text. `layer` is always 200 + `port`.
  `direction` is always written. `devices` is always empty. The keys `net`, `ground_net`, `signal_layer`,
  `net_name` and `technology` are missing. It adds a key `exported_by` with the value `"EMStudio"`.
- EMStudio puts exported port n on layer 200 + n without skipping the layers of the stackup. With the IHP stackups,
  its port 50 or 51 would land on the stackup layer `SUBGND` or `BACKSIDEGND`.
