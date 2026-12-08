# Layout markup: layers, datatypes and properties in the GDS

Besides the drawn metal, via and dielectric layers of the stackup, the tools of this workflow put extra
information into the GDS itself: port shapes on their own layers, the EM region box, heat source markers, and
GDS properties on some shapes. This document lists these conventions, who writes them and who reads them.

The layer numbers of the stackup itself (Metal1 = 8, ...) are defined by the stackup XML, see the
[XML stackup format](../XML_stackup_format/XML_stackup_format.md).

## Overview

| Layer / datatype | Meaning | Written by | Read by |
| --- | --- | --- | --- |
| 201..299 / 0 | Ports, one layer per port (for gds2palace any layer outside the stackup) | the designer, klayout_em_export (ports at devices and at the region edge), EMStudio | gds2palace, gds2openEMS, klayout_em_export, EMStudio |
| 201..299 / 0 | In thermal exports: heat source and region outline markers | klayout_em_export (thermal export) | gds2palace through the `.tsimcfg` |
| 300 / 0 | `REF_FOR_TRANSISTOR`, a PEC reference sheet for ports at replaced devices | klayout_em_export (Replace devices) | gds2palace (as a stackup layer) |
| 320, 321, 322 | `HEAT_TRANSISTOR`, `HEAT_RESISTOR`, `EMITTER_CONTACT`: target layers of thermal models | klayout_em_export (thermal export) | gds2palace (as stackup layers) |
| 800 / 0 | The EM region: one box, or several boxes for a split region | the designer, klayout_em_export | klayout_em_export, EMStudio |
| any via layer | property `fill_factor=...` on merged vias | gds_prepare_for_EM 1.10.0 and newer | gds2palace 0.13.3 and newer, gds2openEMS |

The numbers 300 and 320..322 are those of the latest IHP stackups. The tools find these layers by their names in
the stackup, never by number (except as noted below).

## Ports: layers 201 to 299

- **One layer per port.** Several shapes on one layer are one port with several elements in parallel (Palace
  only).
- **Port number and layer are separate.** gds2palace takes both from the model script or the `.simcfg`
  (`portnumber`, `source_layernum`): any layer that the stackup doesn't use can hold any port. Layer 200 + *n* for
  port *n* is the usual choice, not a rule. klayout_em_export and EMStudio find ports only on 201..299, and in the
  source layout they number a port by its layer, layer − 200.
- **Datatype 0.** klayout_em_export and EMStudio read port shapes on datatype 0 only. gds2palace reads port layers
  on the datatypes of `purposelist`, which is `[0]` for IHP layouts.
- **Stackup layers come first.** A layer in this range that the stackup uses (e.g. `SUBGND` on 250 and
  `BACKSIDEGND` on 251 in the IHP stackups) is a stackup layer, never a port: gds2palace takes a shape as a port
  only when its layer is not in the stackup; klayout_em_export skips these layers when it collects and numbers
  ports.
- **Shape:**
  - A via port is a zero-width box (a line). A box whose short side is up to 10 % of its long side is a line too;
    gds2palace puts the port sheet at its left edge (xmin) if it is taller than wide, else at its bottom edge
    (ymin).
  - A via port with a larger short side is a tube port: the four side walls of its bounding box (gds2palace 0.12.0
    and newer).
  - An in-plane port is a box with area. A zero-width line is allowed only on the edge of the EM region: a port on
    a port wall.
- **Numbering on export.** klayout_em_export numbers the exported ports 1, 2, 3, ... without gaps and records the
  layout's numbers in the [port map](portmap.md). In the exported GDS, port *n* is on the *n*-th free layer from
  201 on: layer 200 + *n*, unless a stackup layer below it was skipped. Readers find a port's GDS layer in
  its `source_layernum` entry in the `.simcfg`; they never compute it from the port number.

### Properties on port shapes

klayout_em_export keeps a port's settings in the source layout itself, as GDS properties on the port's shapes:
they are where the plug-in stores the ports between sessions, and its export writes the `.simcfg` ports from them.
EMStudio reads property 200 when it imports a layout marked up in KLayout. The exported GDS keeps a copy (the
export copies port shapes unchanged), which matters only when the export is opened in KLayout or EMStudio again.
gds2palace and setupEM ignore the properties: they take the port settings from the model script or the `.simcfg`.

| Property | Value | Meaning |
| --- | --- | --- |
| 200 | `port:dir=-Z;from=Metal3;to=TopMetal2;z0=50;v=1` (via port), `port:dir=X;target=Metal5;z0=50;v=1` (in-plane port) | The port's settings. `dir` is `X`, `Y`, `Z`, `-X`, `-Y` or `-Z`. Kept short, since some tools cut property values after 126 characters. |
| 201 | `boundary` | A port that klayout_em_export made at the region edge or at a cut. |
| 202 | `device:<device id>:<terminal>` | A port at a terminal of a replaced device (see the [port map](portmap.md) for the device id). |
| 204 | `<piece name>` | On a port at a cut between pieces: the piece that owns it. |

The plug-in reads 201, 202 and 204 to manage the ports it made itself: it finds the ports at the region edge
that no longer lie on the edge after the box was moved, and removes a device's ports and REF patch when the
replacement is undone. Ports drawn by hand carry only property 200.
Properties 202 and 203 are also used on other shapes, see below.

## Layer 300: `REF_FOR_TRANSISTOR`

When klayout_em_export replaces a device (transistor, resistor) by ports, it draws one rectangle per device on the
stackup layer named `REF_FOR_TRANSISTOR`: the bounding box of the device's pins, 0.2 µm larger, with property 202
`device:<device id>`. Each terminal gets a via port from its pin metal down to this sheet. Rectangles that touch are
one shared reference.

- The plug-in finds the layer by its name in the stackup, with the stackup's datatype for it, else 0.
- gds2palace treats it as an ordinary PEC sheet. Thermal models ignore PEC sheets.
- klayout_em_export leaves it out of thermal exports.

## Thermal exports

A thermal export (klayout_em_export) writes the heated devices as marker shapes and writes the
[thermal map](thermal_model_files.md#2-the-thermal-map-gds-stem_thermalmapjson) next to it.

- **Marker layers:** from 201 upward, skipping every layer the stackup uses (drawn, derived and boundary layers)
  and the designer's own markers. The first is the region outline (a constant-temperature boundary whose target the
  user still has to choose); each further layer holds the heat source of one device. All on datatype 0.
- **Thermal-only stackup layers:** a resistor's unheated poly goes on the stackup layer `HEAT_RESISTOR`, an npn's
  emitter windows on `EMITTER_CONTACT`, each with the stackup's datatype for it, else 0. The heat sources themselves
  are markers whose target layer (`HEAT_TRANSISTOR`, `HEAT_RESISTOR`) is set in the `.tsimcfg`.
- **The designer's own markers** (shapes on 201..299 without port settings, or on layers that the layout's own
  `.tsimcfg` uses) keep their layers.
- Port shapes, the `REF_FOR_TRANSISTOR` sheet, texts and properties are not exported.

## Layer 800/0: the EM region

- **One box:** the region to export, the bounding box of the shapes on 800/0. klayout_em_export takes a selection
  first, then the box, then the whole cell.
- **Several boxes:** the pieces of a split region (klayout_em_export Export All). Each box is a rectangle with
  property **203** = its piece name, `p1`, `p2`, ... Unnamed boxes get the lowest free numbers in reading order
  (top to bottom, then left to right). A single box carries no name.
- A port on the edge of a region box is a port-wall port.
- EMStudio reads the bounding box of all 800/0 shapes as one region; it doesn't read piece names.
- gds2palace doesn't read layer 800.

## Fill factor of merged vias

gds_prepare_for_EM (1.10.0 and newer), and setupEM's Simplify GDS through it, merge via arrays into one polygon.
Each merged polygon gets a GDS property with the fill factor of the vias it replaces:

- Attribute 1, value `fill_factor=0.1770`: the area of the original vias divided by the merged polygon's area, four
  decimals.
- gds2palace (0.13.3 and newer) and gds2openEMS read any attribute whose value starts with `fill_factor=`, clamp it
  to 0..1, and scale the via's conductivity (and thermal conductivity) with it when
  `settings['fill_factor_correction']` is on, with or without `merge_polygon_size`.
- Vias merged by an older gds_prepare_for_EM have no property and stay solid (fill factor 1).

## Datatypes

- gds2palace reads the datatypes of `purposelist` (default `[0]`) for every layer, except a stackup layer with a
  `Datatype` in the XML (stackup format 3.2, gds2palace 0.13.0 and newer): that layer is read from its own
  datatype only. A `<DerivedLayers>` operand can have a `Datatype` too, a dielectric a `BoundaryDatatype`.
  `read_gds()` prints a note when a stackup layer has shapes on datatypes that were not read.
- klayout_em_export keeps a stackup layer on its stackup datatype (else on the export's purposes) and a port layer
  on the export's purposes. The export's purposes are those of the previous `.simcfg` or the layout's own
  `.simcfg`/`.tsimcfg`, else `[0]`. A thermal export always keeps the IHP thermal datatypes 0 and 20. The export
  reports every (layer, datatype) pair it drops.

## Kept in the layout, not in the export

klayout_em_export also stores settings in the source layout as KLayout meta info (saved with the layout, in OASIS
and in GDS as KLayout's context cell): `klayout_em_export.stackup`, `.output`, `.thermal_output`, `.lvsdb` and
`.ground` (a JSON list `[[layer, x, y], ...]` in database units: points inside the shapes marked as ground). The
exported GDS contains only polygons and the port properties above: no meta info and no texts.

klayout_em_export reads, but never writes, the layout's net labels: texts on the metal layers, datatypes 25 and 2
in IHP layouts (any datatype in other technologies).

## Known gaps

- klayout_em_export reads port shapes on datatype 0 only, but its export keeps a port layer on every datatype of
  the export's purposes.
- EMStudio writes port shapes without properties, so a layout exported by EMStudio and opened in KLayout has no
  port settings on its shapes; they are in the `.simcfg` and in EMStudio's own `<model>.markup.json`.
