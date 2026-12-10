# Conventions inside the GDS file

A GDS file for a simulation contains more than the drawn layout. The programs of this workflow add ports, the
region to simulate, heat source markers and some notes attached to shapes. This document describes these
additions: which layers they use, what they mean, and which program writes and reads them.

The layer numbers of the drawn layout (Metal1 on layer 8, and so on) are defined in the stackup XML file. See the
[XML stackup format](../XML_stackup_format/XML_stackup_format.md).

## Overview

| Layer / datatype | Meaning | Written by | Read by |
| --- | --- | --- | --- |
| 201 to 299 / 0 | Ports, one layer per port | the designer, klayout_em_export, EMStudio | gds2palace, gds2openEMS, klayout_em_export, EMStudio |
| 201 to 299 / 0 | In thermal exports: heat sources and the outline of the region | klayout_em_export | gds2palace, through the `.tsimcfg` file |
| 300 / 0 | `REF_FOR_TRANSISTOR`, the reference sheet for ports at replaced devices | klayout_em_export | gds2palace |
| 320, 321, 322 | `HEAT_TRANSISTOR`, `HEAT_RESISTOR`, `EMITTER_CONTACT`, layers for thermal models | klayout_em_export | gds2palace |
| 800 / 0 | The region to simulate: one box, or several boxes for a split region | the designer, klayout_em_export | klayout_em_export, EMStudio |
| via layers | A note `fill_factor=...` on merged vias | gds_prepare_for_EM | gds2palace, gds2openEMS |

Layers 300 and 320 to 322 have these numbers in the latest IHP stackups. The programs find them by their names in
the stackup, not by their numbers. Only the port layers and layer 800 have fixed numbers.

## Ports

### Layers and numbers

Each port has its own GDS layer. If a layer holds several shapes, they form one port with several parts in
parallel. Palace supports this, Elmer does not.

gds2palace does not tie the port number to the layer number. The model script, or the `.simcfg` file, gives both
for each port, as `portnumber` and `source_layernum`. Any layer that the stackup does not use can hold any port.
The usual choice is layer 201 for port 1, layer 202 for port 2, and so on, but this is only a habit.

klayout_em_export and EMStudio are stricter. They look for ports only on layers 201 to 299, and in the layout they
take the layer number minus 200 as the port number.

A layer that the stackup uses is never a port layer, even when its number is between 201 and 299. The IHP stackups,
for example, use layer 250 for `SUBGND` and 251 for `BACKSIDEGND`. gds2palace treats a shape as a port only if its
layer is not in the stackup. klayout_em_export skips the stackup's layers when it looks for ports and when it
numbers them.

### Numbers in an exported region

When klayout_em_export exports a region, it numbers the ports in the region 1, 2, 3 and so on, without gaps. It puts
port 1 on the first free layer from 201 on, port 2 on the next free layer, and so on. Usually this is layer 200 +
port number. It differs only when a layer of the stackup lies in between. The [port map](portmap.md) records which
exported port was which port of the layout.

Programs that read an exported region take each port's layer from `source_layernum` in the `.simcfg` file. They
do not calculate it from the port number.

### Datatype of port shapes

klayout_em_export and EMStudio read port shapes on datatype 0 only. gds2palace reads port layers on the datatypes
in `purposelist`, which is `[0]` for IHP layouts.

### Shapes

- A via port connects two metal layers vertically. It is drawn as a line, that is a box with zero width. A box
  whose short side is at most a tenth of its long side also counts as a line. gds2palace then puts the port at the
  box's left edge if the box is taller than wide, and at its bottom edge otherwise.
- A via port drawn as a wider box is a tube port. It becomes the four side walls of the box (since gds2palace
  0.12.0). Use it for a conductor with a real cross section, such as a copper pillar.
- An in-plane port lies on one metal layer and is drawn as a box with an area. A line is allowed only on the edge
  of the simulated region. There it makes a port on a port wall.

### Notes on port shapes (GDS properties)

A GDS file can attach short texts to a shape. These are called properties, and each has a number. klayout_em_export
uses them to store each port's settings in the layout itself, on the port's shapes. When the designer opens the
layout again, the ports and their settings are still there. When the plug-in exports a region, it writes the ports
of the `.simcfg` file from these properties. EMStudio reads property 200 when it imports a layout that was marked up
in KLayout.

| Property | Example value | Meaning |
| --- | --- | --- |
| 200 | `port:dir=-Z;from=Metal3;to=TopMetal2;z0=50;v=1` for a via port, `port:dir=X;target=Metal5;z0=50;v=1` for an in-plane port | The port's settings. `dir` is `X`, `Y`, `Z`, `-X`, `-Y` or `-Z`. The text is kept short because some programs cut property texts after 126 characters. |
| 201 | `boundary` | The plug-in made this port at the edge of the region or at a cut between pieces. |
| 202 | `device:<device id>:<terminal>` | The plug-in made this port at a terminal of a replaced device. The device id is explained in the [port map](portmap.md). |
| 204 | `<piece name>` | A port at a cut between two pieces of a split region: the piece it belongs to. |

Ports drawn by hand carry only property 200. Properties 201, 202 and 204 mark the ports that the plug-in made
itself, so that it can update them later. When the user moves the region box, the plug-in uses them to find its
ports that are no longer on the edge. When the user undoes the replacement of a device, it uses them to remove
that device's ports and reference sheet.

The exported GDS file keeps these properties, because the plug-in copies the port shapes unchanged. This matters
only when the exported file is opened in KLayout or EMStudio again. gds2palace and setupEM ignore the properties.
They take the port settings from the model script or the `.simcfg` file.

Properties 202 and 203 are also used on other shapes, as described below.

## The reference sheet for devices: `REF_FOR_TRANSISTOR`

klayout_em_export can replace a device, such as a transistor or resistor, by ports. The EM model then contains the
wiring up to the device's terminals, and the circuit simulator adds the device model later.

Each of these ports needs a reference, a "ground" close to the device. For this, the plug-in draws a rectangle
under each replaced device on the stackup layer `REF_FOR_TRANSISTOR`. The rectangle covers the device's pins plus
0.2 µm on each side. It carries property 202 with the value `device:<device id>`. Each terminal of the device gets a
via port from its pin down to this rectangle. Rectangles that touch form one shared reference.

The plug-in finds the layer by its name in the stackup, and uses the datatype that the stackup gives for it, or 0.
gds2palace treats the layer like any other PEC sheet of the stackup. Thermal models ignore PEC sheets, and the
plug-in leaves this layer out of thermal exports.

## Thermal exports

A thermal export of klayout_em_export writes each heated device as a marker shape on a layer of its own. It also
writes the [thermal map](thermal_model_files.md#2-the-thermal-map-gds-stem_thermalmapjson), which tells which device
each marker layer belongs to.

The marker layers start at 201. The plug-in skips every layer that the stackup uses and every layer that the
designer already uses for markers. The first marker layer holds the outline of the region. It becomes a boundary
with a fixed temperature, and the user still has to choose where it lies in the stack. Each further marker layer
holds the heat source of one device. All markers are on datatype 0.

Some parts of the devices go on special layers of the stackup instead. The parts of a resistor that are not heated
go on `HEAT_RESISTOR`. The emitter windows of an npn transistor go on `EMITTER_CONTACT`. The plug-in uses the
datatype that the stackup gives for these layers, or 0. The heat sources themselves stay on their marker layers.
The `.tsimcfg` file says which stackup layer each of them is placed in, such as `HEAT_TRANSISTOR`.

If the designer has drawn markers of their own, the export keeps them on their layers. These are shapes on layers
201 to 299 without port settings, or shapes on layers that the designer's own `.tsimcfg` file uses.

A thermal export contains no port shapes, no `REF_FOR_TRANSISTOR` sheet, no texts and no properties.

## The region to simulate: layer 800, datatype 0

The designer can draw a box on layer 800, datatype 0, to mark the region that klayout_em_export exports. If shapes
are selected, the plug-in exports the selection instead. Without a selection and without a box, it exports the
whole cell.

Several boxes on layer 800 split the region into pieces, which are simulated separately and joined afterwards.
Each box must be a rectangle. Each carries property 203 with its name, `p1`, `p2` and so on. Boxes without a name
get the lowest free numbers, counted from top to bottom and then from left to right. A single box has no name.

A port on the edge of a box is a port on a port wall.

EMStudio reads layer 800 too, but it takes the area around all boxes as one region and does not read piece names.
gds2palace does not read layer 800.

## Fill factor of merged vias

A via array has many small vias. To keep the mesh small, gds_prepare_for_EM (and setupEM's Simplify GDS, which uses
it) can merge such an array into one large polygon. The merged polygon has more metal than the array had. Since
gds_prepare_for_EM 1.10.0, each merged polygon therefore carries a property that says how much of it was metal:

- property number 1, with a value such as `fill_factor=0.1770`. This is the area of the original vias divided by
  the area of the merged polygon, with four decimals.

gds2palace (since 0.13.3) and gds2openEMS read every property whose value starts with `fill_factor=`. When
`settings['fill_factor_correction']` is on, they reduce the via's electrical and thermal conductivity by this
factor. Values outside 0 to 1 are clipped. Vias merged by an older version of gds_prepare_for_EM have no such
property and keep their full conductivity.

## Datatypes

gds2palace reads each layer on the datatypes in `purposelist`, which is `[0]` by default. The exception is a
stackup layer that has its own `Datatype` in the stackup XML (stackup format 3.2, since gds2palace 0.13.0). Such a
layer is read on that datatype only. The same applies to the operands of derived layers, which can have a
`Datatype` too, and to dielectrics, which can have a `BoundaryDatatype`. When a stackup layer has shapes on
datatypes that were not read, gds2palace prints a note.

klayout_em_export decides per layer which datatypes it exports. A stackup layer is exported on the datatype that
the stackup gives for it, and otherwise on the export's datatypes. Port layers are exported on the export's
datatypes. The export's datatypes are those of the previous `.simcfg` file for this export, or of the designer's
own `.simcfg` or `.tsimcfg` file for the layout. If there is neither, they are `[0]`. A thermal export always adds
datatypes 0 and 20, which IHP uses for thermal shapes. The plug-in reports each layer and datatype it leaves out.

## Settings kept in the layout

klayout_em_export also saves its own settings in the layout file, as KLayout meta information. KLayout stores it
with the layout, in a GDS file as part of a hidden context cell. The keys are:

- `klayout_em_export.stackup`: the stackup file.
- `klayout_em_export.output`: the last EM export.
- `klayout_em_export.thermal_output`: the last thermal export.
- `klayout_em_export.lvsdb`: the LVS database used for device names.
- `klayout_em_export.ground`: the shapes marked as ground, as a list of points `[[layer, x, y], ...]` in database
  units. Each point lies inside one marked shape.

None of this is copied into an exported GDS file. An export contains only polygons and the port properties
described above, without meta information and without texts.

The plug-in also reads the net names that the designer wrote into the layout as text labels on the metal layers.
In IHP layouts these texts are on datatypes 25 and 2. In other technologies any datatype counts. The plug-in never
writes such labels.

## Known problems

- klayout_em_export reads port shapes on datatype 0 only. Its export, however, keeps port layers on all of the
  export's datatypes.
- EMStudio writes port shapes without properties. A layout exported by EMStudio and opened in KLayout therefore
  shows the ports without their settings. The settings are in the `.simcfg` file and in EMStudio's own file
  `<model>.markup.json`.
