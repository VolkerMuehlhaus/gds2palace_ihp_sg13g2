# Evolution of the Stackup File Format

Volker Mühlhaus, volker@muehlhaus.com

---
Document version: 2026-12-21

## Contents
[About this document](#about-this-document)  
[Generation 1: the legacy format (schemaVersion "2.0")](#generation-1-the-legacy-format-schemaversion-20)  
[Generation 2: Reference-relative positioning (schemaVersion "3.0")](#generation-2-reference-relative-positioning-schemaversion-30)  
[Generation 3: Variables and expressions (schemaVersion "3.1")](#generation-3-variables-and-expressions-schemaversion-31)  
[Overriding Variables from a model script](#overriding-variables-from-a-model-script)  
[Also arriving with schemaVersion "3.0": Derived Layers](#also-arriving-with-schemaversion-30-derived-layers)  
[Beyond schemaVersion: Thermal Conductivity Tables](#beyond-schemaversion-thermal-conductivity-tables)  
[Generation 4: Priority for overlapping volumes (schemaVersion "3.2")](#generation-4-priority-for-overlapping-volumes-schemaversion-32)  
[Also arriving with schemaVersion "3.2": Thermal conductivity per direction](#also-arriving-with-schemaversion-32-thermal-conductivity-per-direction)  
[Also arriving with schemaVersion "3.2": Allowed values of Variables](#also-arriving-with-schemaversion-32-allowed-values-of-variables)  
[Also arriving with schemaVersion "3.2": Datatype per layer](#also-arriving-with-schemaversion-32-datatype-per-layer)  
[Generation 5: Thermal-only layers, temperature coefficients, simulators (schemaVersion "4.0")](#generation-5-thermal-only-layers-temperature-coefficients-simulators-schemaversion-40)  
[Trying it yourself](#trying-it-yourself)  

## About this document

The stackup XML format (materials, dielectric stack, drawn metal/via layers) has grown several
times since its original design, each time to remove a real limitation the previous format had.
This document walks through that growth generation by generation, using screenshots from the
**Stackup Editor** GUI (part of [setupEM](https://github.com/VolkerMuehlhaus/setupEM)) to show
exactly which fields on which tab were added at each step, why the previous generation fell
short, and how the new fields solve it. Every field discussed is outlined in **red** in its
screenshot.

This is a narrative companion to [`XML_stackup_format.md`](XML_stackup_format.md), which is the
complete, authoritative attribute reference — use that document to look up an attribute's exact
rules; use this one to understand why the format looks the way it does and where to find each
piece in the editor.

Every screenshot in this document was taken from one of the five example files in
[`../../more_examples/XML_stackup_format_examples/`](../../more_examples/XML_stackup_format_examples/),
which walk through the same generations as real, loadable XML files (`01_...` through `05_...`,
plus a `README.md` covering the same ground from the XML side rather than the GUI side). Open any
of them yourself in the Stackup Editor to follow along.

## Generation 1: the legacy format (schemaVersion "2.0")

The original format positions everything two ways. A `<Dielectric>` has no position field at
all — dielectrics are read top-to-bottom in file order, and each one's `Thickness` simply stacks
it on top of the one below:

![](./images/01_legacy_dielectrics_thickness.png)

A `<Layer>`, on the other hand, needs an absolute `Zmin`/`Zmax` — a real coordinate, not a
thickness — and since the drawn metal stack usually needs to sit on top of the dielectric stack
computed above, a single `<Substrate Offset="...">` value shifts every Layer's `Zmin`/`Zmax` up
by a fixed amount to land in the right place:

![](./images/02_legacy_layers_absolute_zminmax.png)

### Shortcomings

This works, but it is fragile in two specific ways once a stackup needs to change:

- **Every absolute `Zmin`/`Zmax` must be hand-recomputed** whenever anything below it changes.
  Increase `SiO2`'s `Thickness` by 2 µm in the Dielectrics tab above, and every single `Zmin`/
  `Zmax` pair in the Layers tab that sits above `SiO2` — which, in this stackup, is nearly all of
  them — is now wrong until you manually add 2 to each one.
- **`Substrate Offset` is one global fudge factor.** It has to account for the exact combined
  thickness of every dielectric between the Layers' own local origin and wherever the substrate
  actually sits — one number standing in for a calculation that exists nowhere in the file. If
  that calculation was ever done on paper and the dielectric stack changes later, there is no way
  to tell from the file itself that `Offset` is now stale.

Both problems have the same root cause: a value's *position* is stored as an absolute number,
with the dependency on everything below it existing only in whoever's head computed that number —
not in the file.

## Generation 2: Reference-relative positioning (schemaVersion "3.0")

The fix is to let a Dielectric or Layer name what it is positioned *against*, instead of storing
an absolute coordinate. Two new columns, **Reference** and **Ref. Edge**, appear on both the
Dielectrics and Layers tabs:

![](./images/03_reference_dielectrics_reference_columns.png)

`Reference` names another Dielectric (for a `<Dielectric>`) or another Dielectric/Layer (for a
`<Layer>`); `Ref. Edge` says whether that's measured from the reference's top or bottom edge.
`Zmin`/`Zmax` (or `Thickness`, for a Dielectric) are then just small offsets from that edge,
instead of absolute coordinates — most of the time literally `0` and the element's own thickness.
The same mechanism replaces `Substrate Offset` on the Layers tab: instead of one global shift,
`LBE`/`BACKSIDEGND` here reference the `Substrate` dielectric's own bottom edge directly.

![](./images/04_reference_layers_reference_columns.png)

Notice the two green **"(resulting)"** columns on the right of both tabs — `Zmin (resulting)`/
`Zmax (resulting)` on Dielectrics, the same pair on Layers. These are read-only, computed live by
the editor from whatever `Reference` chain is currently in effect, so you can always see the
actual absolute position a Reference-based element resolves to, without doing the arithmetic
yourself. Change `SiO2`'s `Thickness` now, and every Layer that references it (directly or
through a chain of other references) updates its own resolved position automatically — the
exact hand-recomputation problem from Generation 1 is gone.

### Remaining shortcoming

Reference-relative positioning solves *where* something sits relative to its neighbor, but every
number still has to be typed in as a literal, everywhere it's needed. The same conductivity value
is repeated on `TopMetal1` and `TopVia1`'s `<Material>` entries because they happen to share a
value in this particular technology; a chip's total height is baked separately into the `AIR`
dielectric's thickness *and* the substrate's thickness *and* (in the legacy format) into
`Substrate Offset`. There is still no single place to change a value once and have every use of
it follow — and no way to tell, just from reading the file, that two identical-looking numbers
in different places are supposed to stay identical.

## Generation 3: Variables and expressions (schemaVersion "3.1")

The next generation adds a dedicated **Variables** tab, appearing first (before Materials) in
the tab order:

![](./images/05_variables_tab_value_resolved.png)

A `<Variable>` has a `Name`, a `Value`, and an optional `Type`. The **Value** column is where the
actual value or formula goes — either a plain literal (`200.0000`, `ffe6bf`), or, once you start
typing `=`, a small arithmetic expression that can reference other variables by name
(`=total_thickness-20`). The **Resolved Value** column, like the "(resulting)" columns on the
Dielectrics/Layers tabs, is read-only and computed live — it shows what a `=`-expression
*actually* evaluates to right now, and its type (`number`/`string`), so a typo or a circular
reference is obvious immediately instead of only failing later at Save.

The real payoff, though, is that this `=` syntax works in **any** attribute value anywhere else
in the file — not just inside `<Variables>`. Here is the same Dielectrics tab from Generation 2,
now using expressions in its `Thickness` column instead of hardcoded literals:

![](./images/06_variables_dielectrics_expression_thickness.png)

`AIR`'s thickness is `=air_thickness`; `Substrate`'s is `=bulk_thickness`, itself defined on the
Variables tab as `=total_thickness-20`. Change `total_thickness` once, on the Variables tab, and
both the substrate's thickness and everything computed from it (its own resolved Zmin/Zmax, and
any Layer referencing it) follow — the "one source of truth" problem from the end of Generation 2
is solved the same way the positioning problem was solved in Generation 2 itself: by replacing a
copied literal with a named reference to where the value actually lives.

## Overriding Variables from a model script

Once a stackup's dimensions live in `<Variables>` instead of scattered literals, a model
`.py` script can override any of them at run time — no XML edit needed for something as
routine as sweeping the substrate thickness or the air box height between runs.
`read_substrate()`/`parse_substrate()` in `util_stackup_reader.py` take an optional
`variable_overrides` dict, applied to the file's `<Variables>` before anything else is
resolved.

This mechanism is identical in both workflow repos — `gds2palace_ihp_sg13g2` and
`openems_ihp_sg13g2`. 

An override key must name a `<Variable>` that actually exists in the file's
`<Variables>` section — an unknown name is an error (`read_substrate()` prints an error
and exits), so a typo or a stale override left over from a renamed variable fails fast
instead of silently doing nothing.

### gds2palace

```python
XML_filename = "SG13G2_resistors_200um.xml"          # stackup

# override the "total_thickness" <Variable> from XML_filename, in microns.
# Set to None to use the value declared in XML_filename as-is.
total_thickness = 300
air_thickness = 50

variable_overrides = {}
if total_thickness is not None:
    variable_overrides['total_thickness'] = total_thickness
if air_thickness is not None:
    variable_overrides['air_thickness'] = air_thickness

materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    XML_filename, variable_overrides=variable_overrides)
```

### openEMS

The openEMS flow calls the very same function, only the surrounding import (`from modules import
*` instead of `from gds2palace import *`) differs:

```python
XML_filename = "SG13G2_resistors_200um.xml"          # stackup

# override the "total_thickness" <Variable> from XML_filename, in microns.
# Set to None to use the value declared in XML_filename as-is.
total_thickness = 50
air_thickness = 20

variable_overrides = {}
if total_thickness is not None:
    variable_overrides['total_thickness'] = total_thickness
if air_thickness is not None:
    variable_overrides['air_thickness'] = air_thickness

materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    XML_filename, variable_overrides=variable_overrides)
```

The override isn't limited to numeric variables — a string-typed `<Variable>` (like
`thermal_table_choice` from file 04, see below) overrides the same way, just with a
string value in the dict instead of a number. See
[`../../more_examples/XML_stackup_format_examples/README.md`](../../more_examples/XML_stackup_format_examples/README.md#using-variable_overrides-from-a-gds2palace-model-script)
for that variant end to end.

## Also arriving with schemaVersion "3.0": Derived Layers

Reference-relative positioning was not the only feature that bumped the format to
`schemaVersion="3.0"` — a completely independent feature, **Derived Layers**, arrived at the
same schema version. Some GDSII layers used in a simulation don't exist as drawn geometry at
all — they need to be *computed* from other layers, e.g. an on-chip resistor recognized as
"poly AND implant AND NOT contact". The **Derived Layers** tab defines these as boolean
operations on other layer numbers:

![](./images/07_derivedlayers_tab_operands.png)

**Operation** is one of `AND`/`OR`/`XOR`/`NOT`/`SIZE` (a pure resize); **Operands** lists the
native GDSII or other-derived-layer numbers it combines, comma-separated, in order (order matters
for `NOT`, which subtracts every operand after the first from the first). A file can use Derived
Layers, Reference-relative positioning, both, or neither — whichever of the two it actually uses
(if any) is what decides whether it needs `schemaVersion="3.0"`, same as `"3.1"` is decided by
whether `<Variables>`/expressions are used at all, independent of everything else in the file.
See [`derived_layers.md`](derived_layers.md) for the full operation reference, including
chaining derived layers off each other and how self-touching ("keyhole") results are handled
downstream.

## Thermal Conductivity Tables

`ThermalConductivity`, `ThermalConductivityTable`, and `Density` are material parameters that only matter for a *thermal* simulation (the Elmer thermal flow). Note that the optional `Density` parameter is passed through to the Elmer solver but has no effect on a steady-state
thermal simulation. 

A plain constant `ThermalConductivity` is often not good
enough for that thermal flow — silicon's thermal conductivity,
for example, drops by roughly a factor of two between 250 K and 450 K, and a temperature-dependent
lookup curve matters for an accurate result. Instead of a constant, a `<Material>`'s **Thermal
Table** column can reference a named temperature/conductivity table by name:

![](./images/08_materials_thermal_table_dropdown.png)

The dropdown lists every table declared on the new **Thermal Tables** tab — and, like the
Reference and Material dropdowns on other tabs, it also accepts a
`"=variable"` expression instead of a literal table name (`Substrate` and `EPI` both show
`=thermal_table_choice` here — a string Variable, so a script can switch both materials to a
different measured dataset by overriding one Variable, with no XML edit at all). Notice row 24
onward: the dropdown is grayed out and disabled for `Resistor`-type materials, since a
zero-thickness sheet resistor has no volume to conduct heat through in the first place.

The Thermal Tables tab itself is a master/detail view: the top grid lists every named `<Table>`,
with a computed **Number of data points** column so you can see each curve's size without
opening it:

![](./images/09_thermaltables_master_tab.png)

Selecting a table shows its individual temperature/value points in the grid below:

![](./images/10_thermaltables_points_detail.png)

Each `<Point>` has a **Temperature (K)** and a **Value** (conductivity, in W/(m·K)); like every
other numeric field in this format, either can itself be a `=`-expression. Points don't need to
be entered in temperature order — the editor sorts every table's points ascending by Temperature
automatically the moment the file is saved, since the downstream Elmer solver reads them as a
piecewise-linear lookup curve and needs them in order to interpolate correctly.


### Remaining shortcomings

With Variables and Thermal Tables, a single chip is described well. Two limits show up as soon
as a model goes beyond one chip, e.g. a die in a package:

- **Dielectrics must not overlap.** Every `<Dielectric>` fills its whole box. A die in mold
  compound needs the mold around and above the die, but not inside it. With boxes that must not
  overlap, the mold has to be split by hand into pieces around the die, and every piece has to
  follow the die size by hand. Two boxes that do overlap stop the model setup with "overlapping
  dielectrics in XML stackup file, that is not allowed".
- **One thermal conductivity for all directions.** A package laminate or a mold compound with
  oriented fillers conducts heat better along the board than through it. One value per material
  can't describe both.

## Generation 4: Priority for overlapping volumes (schemaVersion "3.2")

The fix is to let overlapping volumes say which one wins, instead of forbidding the overlap. A
new column, **Priority**, appears on the Dielectric Stack tab, shown here with example file 05,
a die in mold compound on a laminate:

![](./images/11_priority_dielectrics_priority_column.png)

`Mold` now simply spans the whole package (Boundary 301, the package outline), the same as
`Laminate`, and overlaps `Die` (Boundary 302). `Mold` has Priority `-1`, `Die` keeps the default
(empty, i.e. 0), so the die keeps the overlap: the mold fills the space around and above it,
and nobody has to compute its pieces. Change the die size in the layout, and the mold follows.

![](../userguide_md_format/images/priority_a_mold.png)

The Layers tab has the same column (gray for sheets, which aren't volumes). Priority only
compares dielectrics among themselves and metals among themselves; a metal always wins over a
dielectric. Without Priority, the order of the earlier generations decides, so a file from an
earlier generation builds the same model as before. The rules and five use cases, from copper
pillars in underfill to a via drawn into its landing pad, are in
[Priority: overlapping volumes](XML_stackup_format.md#priority-overlapping-volumes).

## Also arriving with schemaVersion "3.2": Thermal conductivity per direction

The second limit is solved in the same schema version. A material can have one thermal
conductivity for the lateral directions (x and y) and another for the vertical direction (z):
`ThermalConductivity.xy` and `ThermalConductivity.z`, or a table per direction with
`ThermalConductivityTable.xy` and `ThermalConductivityTable.z`. In file 05, the laminate has
both. On the Materials tab, its Thermal Cond. and Thermal Table cells show a summary and a
**…** button:

![](./images/12_directional_materials_summary_cells.png)

The button, or a double-click on the summary, opens the dialog for the values per direction:

![](./images/13_directional_dialog.png)

**Lateral and vertical** shows a field for each direction. A field takes a number, an
`=` expression, or a table from its list. An empty field uses the
**All directions** value, the plain `ThermalConductivity`, and shows it in gray. That plain
value keeps its meaning from the earlier generations, so a file without the new attributes means
the same as before. A reader older than 1.11.0 warns about the newer `schemaVersion` and uses
only the plain value. The rules are in
[Direction-dependent thermal conductivity](XML_stackup_format.md#direction-dependent-thermal-conductivity).

## Also arriving with schemaVersion "3.2": Allowed values of Variables

Generation 3 made the stackup's dimensions overridable from a model script or from setupEM, but
any value was accepted. Override `mold_thickness` in file 05 to 150, thinner than the 200 µm die,
and the model is built without complaint: the mold no longer covers the die. Nothing in the file
said that the mold has to be at least as thick as the die.

`schemaVersion="3.2"` lets a Variable say which values it accepts. On the Variables tab, two new
columns appear, both optional:

![](./images/14_variables_allowed_values_columns.png)

**Allowed values** shows a summary, and its **…** button opens a dialog with three choices:
**Any value**, a **Range** (`Min`, `Max`, `Step`) or a **List** of values. In file 05,
`mold_thickness` has `Min="=die_thickness"`: a limit that is itself an expression, so it follows
the die thickness.

![](./images/15_variables_allowed_values_dialog.png)

The value in the file and every override are checked. The override of 150 now stops the model
setup with `Variable "mold_thickness": the override 150 is below its minimum 200`. In setupEM's
override grid, the allowed values are shown next to each variable, and a List becomes a
dropdown. **Description** holds a help text such as the unit, shown as tooltip there. The rules
are in [Allowed values](XML_stackup_format.md#allowed-values).

## Also arriving with schemaVersion "3.2": Datatype per layer

Every generation so far named a layer by its GDSII layer number alone. Which datatype of that
number is read was not in the file: the model script passed it to `read_gds()`, normally datatype
0. That works for IHP SG13G2, but not for a technology that puts a metal and its keepout on one layer
number with different datatypes, and a script with the wrong datatype reads the wrong shapes
without a message.

`schemaVersion="3.2"` lets a `<Layer>` name its datatype: `Layer="68" Datatype="20"`. Such a layer
is read from that datatype, whatever the script passes, and two layers can share a layer number.
The Layers tab has a new **Datatype (optional)** column; an empty cell means "as set for the
model", as before. The operands of a derived layer are written as `68/20`. The rules are in
[Datatype](XML_stackup_format.md#datatype-which-gds-datatype-a-layer-is-read-from).

## Generation 5: Thermal-only layers, temperature coefficients, simulators (schemaVersion "4.0")

Until now, every drawn layer was in every model: EM and thermal. That fails where the two need different things from
the same shape. A thin film resistor is best a resistive sheet in an EM model: its resistance then comes from the
sheet resistance, and the mesh doesn't have to resolve a film of 80 nm. But a sheet has no volume, so a thermal model
can't put a heat source into it. The same goes for layers that only hold heat sources, such as `HEAT_TRANSISTOR` and
`HEAT_RESISTOR`: in an EM model, a shape drawn there would be a conductor that doesn't exist.

`schemaVersion="4.0"` adds a fifth layer type, `thermal`. Such a layer exists only in Elmer thermal models, as a body
like a conductor that can take a heat source. Palace, Elmer EM and openEMS models leave it out. It may share its GDS
layer with an EM layer, so one drawn resistor is a sheet for EM and a body for heat:

```xml
<Layer Name="TFR"      Type="sheet"   Reference="Metal4" ReferenceEdge="Top" Material="TFR"         Layer="146" Zmin="0.1" Zmax="0.1" />
<Layer Name="HEAT_TFR" Type="thermal" Reference="Metal4" ReferenceEdge="Top" Material="TFR_thermal" Layer="146" Zmin="0.1" Zmax="0.18" />
```

A thermal-only layer needs a thickness and a material with a thermal conductivity. The rules are in
[Thermal-only layers](XML_stackup_format.md#thermal-only-layers).

Three more items arrive with 4.0:

- **Temperature coefficients.** The resistance of metals and resistors rises with temperature. Before, a file could
  only write that as an expression with a temperature variable in each `Conductivity`, which gives a value, not a
  function of temperature. Now a material carries `TC1`, `TC2`, `TNom` and the valid range `TMin`..`TMax` in °C, as
  in a SPICE resistor model, and `settings['temperature']` sets the temperature of a model. See
  [Temperature coefficients](XML_stackup_format.md#temperature-coefficients).
- **Simulators.** `<Stackup Simulators="FDTD FEM_EM FEM_thermal">` names the kinds of simulation a stackup is made
  for: FDTD, FEM for EM models, MoM, FEM for thermal models. Before, only the file name said it (FEM, FDTD). A model of
  another kind gives a warning.
- **Temperature unit of tables.** The points of a thermal conductivity table were always in kelvin, while designers
  and PDKs think in °C. `<Table TemperatureUnit="C">` now gives them in °C. A table without the attribute stays in
  kelvin, so no older table changes its meaning, also when it is copied into a newer file. See
  [Tables](XML_stackup_format.md#tables-thermal-conductivity).

## Trying it yourself

The example files in
[`../../more_examples/XML_stackup_format_examples/`](../../more_examples/XML_stackup_format_examples/)
correspond exactly to the generations in this document. `01_...` (schemaVersion `"2.0"`) through
`04_...` (schemaVersion `"3.1"`, full featureset) describe the same, physically identical
IHP SG13G2 stackup at every step, so the differences you see between them are only ever the
feature being introduced at that point. `05_...` (schemaVersion `"3.2"`) needs a structure where
volumes overlap, so it describes a die in mold compound on a laminate, with its layout
`layout/05_die_in_mold.gds`. That folder's own `README.md` covers the same progression from the raw XML
side.

To open any of them in the Stackup Editor GUI shown throughout this document: from within
setupEM or setupThermal, use **Tools > Edit Stackup XML...**; or, standalone (no gds2palace
model/simulation setup involved), run `stackupEditor` from a terminal with the venv activated,
optionally with a filename: `stackupEditor 04_full_featureset_schemaVersion3.1.xml`.
