# gds2palace FAQ

This FAQ is written for readers who already know a commercial EM tool such as
HFSS, ADS Momentum, Sonnet, or AWR. It focuses on where gds2palace works
differently from those tools, not on syntax you can already find in the
[workflow user's guide](userguide_md_format/gds2palace_workflow_userguide.md)
(the full settings/API reference) or by reading
[`util_simulation_setup.py`](../workflow/gds2palace/util_simulation_setup.py)
directly. If setupEM (the PySide6 GUI front-end) is more your speed than
writing Python, see [its own FAQ](https://github.com/VolkerMuehlhaus/setupEM/blob/main/doc/FAQ.md)
instead — much of the conceptual ground (ports, stackup Variables, mesh
philosophy) is shared, and this document cross-links back to it rather than
repeating it.

The short version of the biggest mindset shift: **gds2palace has no GUI of
its own.** It is a Python package that turns a GDSII file plus an XML
"stackup" file into a [gmsh](https://gmsh.info/)-meshed 3D FEM model and an
[AWS Palace](https://awspalace.org/) (or Elmer FEM) input file, driven
entirely by a script you write or generate. There is no project database, no
port editor, no built-in optimizer — and no assumption that a human is
sitting at a keyboard clicking through it, which is precisely what makes it
straightforward to drive from automation or an AI coding agent (see that
section below).

## Contents

[Getting started](#getting-started)  
[Input files](#input-files)  
[Ports](#ports)  
[Frequencies](#frequencies)  
[Simulation settings](#simulation-settings)  
[Mesh](#mesh)  
[Running the solver](#running-the-solver)  
[Output and results](#output-and-results)  
[Elmer FEM alternative](#elmer-fem-alternative)  
[Starting from scratch for a new technology](#starting-from-scratch-for-a-new-technology)  
[Automation and AI-agent-driven workflows](#automation-and-ai-agent-driven-workflows)  
[Other topics](#other-topics)

## Getting started

### Do I need setupEM, or any GUI at all, to use gds2palace?

No. setupEM is one optional GUI front-end that generates the same kind of
model script you could write by hand; EMStudio plays the same role for the
openEMS flow. Every example under [`more_examples/`](../more_examples/) and
[`workflow/`](../workflow/) is a plain `.py` file you run with `python
model.py` — there is no requirement that it was ever opened in a GUI.

### What's the minimum I need to build a model?

A GDSII layout, an XML stackup file describing the process's metal/via/
dielectric stack, and a script that: builds a `settings` dict (mesh size,
frequency sweep, margins, ...), defines `simulation_ports` (which GDS marker
layers are ports and which metal layers they connect), calls
`stackup_reader.read_substrate()` and `gds_reader.read_gds()`, then
`simulation_setup.create_palace(excite_ports, settings)`.
[`workflow/palace_line_viaport.py`](../workflow/palace_line_viaport.py) is
about as short as this gets in practice; the ["Simulation model file in
detail"](userguide_md_format/gds2palace_workflow_userguide.md#simulation-model-file-in-detail)
chapter of the user's guide walks through every part of it.

### What actually gets generated when I run a model script?

`palace_model/<script_basename>_data/` next to the script: `config.json`
(the Palace input file), the `.msh` mesh file, `port_information.json`
(exact port geometry in microns), and a `run_sim` script. After the solver
runs, that directory also gets an `output/<script_basename>/` subtree with
`palace.json` (DOF, solve time, peak RAM), `port-S.csv`, and — if adaptive
mesh refinement was used — one `iterationN/` subfolder per refinement pass.

## Input files

### Why two separate files (GDS + XML) instead of one project database?

Geometry lives in plain GDSII and the process stackup lives in a separate
XML file; the two are combined only when the model script runs. This keeps
the same GDSII layout reusable across `gds_viewer`, `gds_prepare_for_EM`,
and the independent openEMS flow, which needs its own, differently-modeled
stackup file for the same technology (see below).

### Which stackup XML format should I use — the legacy one or the newer one?

Whichever an example you're copying already uses works fine; the reader
supports every format generation back to the original absolute-position
`schemaVersion="2.0"`. For a new stackup, prefer the current
Reference-relative + `<Variables>`/`"="`-expression format
(`schemaVersion="3.1"`) — it's order-independent and lets you parameterize
values instead of hand-computing absolute Z positions. [`more_examples/XML_stackup_format_examples`](../more_examples/XML_stackup_format_examples)
is a tutorial walking through each generation with real before/after
snippets; [`doc/XML_stackup_format/evolution_of_stackup_file_format.md`](XML_stackup_format/evolution_of_stackup_file_format.md)
and [`XML_stackup_format.md`](XML_stackup_format/XML_stackup_format.md) are
the full references.

### How do I override a stackup Variable from my script, without editing the XML?

`stackup_reader.read_substrate(XML_filename, variable_overrides={'Name': value})`.
[`more_examples/derived_layers_and_resistors/palace_resistors_rsil.py`](../more_examples/derived_layers_and_resistors/palace_resistors_rsil.py)
uses this for chip thickness; [`more_examples/EM_temperature_coefficient`](../more_examples/EM_temperature_coefficient)
uses the identical mechanism to sweep an operating temperature that every
temperature-dependent metal's `Conductivity` expression depends on — a good
template if you want a "vary one stackup parameter across runs" script of
your own.

### What if a simulation layer isn't drawn directly in the GDSII, like a foundry resistor formed from process layers?

Use a `<DerivedLayer>`: a boolean (`AND`/`OR`/`NOT`) or resize operation on
other GDSII or derived layer numbers, resolved automatically by
`gds_reader.read_gds()`. [`doc/XML_stackup_format/derived_layers.md`](XML_stackup_format/derived_layers.md)
is the full reference; [`more_examples/derived_layers_and_resistors`](../more_examples/derived_layers_and_resistors)
is a complete worked example (IHP `Rsil`/`Rppd`/`Rhigh` recognized from
poly/implant/contact layers).

### Why is my IHP rhigh or rppd resistor about 10 % lower in Palace than its PDK value?

The resistor sheet in the EM model has the drawn size and the nominal sheet
resistance. The PDK adds two corrections: an effective width that differs
from the drawn one (rhigh 0.04 µm narrower), and an end resistance at each
contact head (rhigh 80 Ω·µm, rppd 35 Ω·µm). The EM model has neither, except
for what the contacts contribute. Both are fixed amounts, so small resistors
are affected most. Palace tests of PDK cells as drawn: rhigh and rppd 9 % to
13 % low, rsil within 2 % (its contacts make up for most of its end
resistance). If the value matters, replace the resistor by ports at its two
Metal1 heads and use the PDK model in the circuit simulator. The user's guide
explains it in "Accuracy of IHP SG13G2 PDK resistors as sheets".

### Can I reuse the openEMS stackup file here, or the other way round?

No. The Palace/Elmer FEM stackup and the openEMS FDTD stackup encode
different modeling assumptions — for example how the MIM capacitor
dielectric is handled, and whether conductors get a surface-impedance
boundary condition or a solid meshed volume. Using the wrong one for a given
solver can cause meshing errors or silently wrong results.

### Two conductor layers stacked directly on top of each other cause a meshing error. Why?

Two `Type="conductor"` layers must always be separated by a `Type="via"`
layer. With the default conductor model, `'surface'`, conductors are meshed
as hollow surface shells, not solid volumes (`'solve_inside'` and
`'solve_inside_skin'` mesh them as volumes, `'hybrid'` only the thin layers and planes; see ["Understanding volumes and surfaces created from GDSII"](userguide_md_format/gds2palace_workflow_userguide.md#understanding-volumes-and-surfaces-created-from-gdsii)),
so two of them touching directly leaves the mesher nothing solid to connect
through.

## Ports

### There's no port editor. What exactly goes in the GDS, and how does the script pick it up?

A port is an ordinary GDSII polygon on a marker layer number not used by the
process stackup (usually 201 and up). In the script, `simulation_ports.add_port(simulation_setup.simulation_port(portnumber=..., source_layernum=..., ...))`
maps that layer number to a port. In-plane ports are drawn as rectangles
(`target_layername=...`, `direction='x'/'y'` etc.); via ports are drawn as a
zero-width line — a box with zero size in x or y — (`from_layername=...`,
`to_layername=...`, `direction='z'`).
[`workflow/palace_line_viaport.py`](../workflow/palace_line_viaport.py) is
the simplest real example of the latter. A via port shape with an area (short
side more than 10 % of the long side) becomes a tube port instead: the four
side walls of its bounding box, as one port (gds2palace 0.12.0 and newer).
It is meant for a port that stands for a real conductor, e.g. a copper
pillar between two chips simulated separately; see
[`more_examples/chiplet_split_at_pillars`](../more_examples/chiplet_split_at_pillars).

### Can a port reference an artificial ground plane instead of a real metal layer?

Yes — declare a zero-thickness `Type="sheet"` stackup layer with
`Material="PEC"` (a reserved name, no `<Materials>` entry needed) positioned
wherever you need it, and use it as a via port's `to_layername`. [`more_examples/core_transistor_3port_bce`](../more_examples/core_transistor_3port_bce)
does exactly this to get 3 independent via ports onto a transistor's
Base/Collector/Emitter terminals, which have no shared physical ground plane
nearby. Because it's a zero-thickness sheet, Palace represents `PEC` there
as an exact ideal-conductor boundary condition, not an approximation — the
approximation only applies when `PEC` is used on a real 3D conductor/via
*volume* (see that example's README for the distinction).

### Why does a port have a "voltage" setting, and why would I set it to zero?

Palace doesn't use port voltage as a physical quantity; this workflow
repurposes it as an excite/don't-excite flag. `simulation_ports.all_active_excitations()`
returns the port numbers with nonzero voltage, and `create_palace(excite_ports, settings)`
takes that whole list in one call — Palace solves each active excitation as
part of the same run. A port left at voltage 0 is still present and
terminated, but its row/column in the output S-parameter file is padded
with zeros rather than holding real simulated data.

### Can I define a balanced/differential port directly?

Not as a built-in feature — every excited port is its own row/column in the
n-port Touchstone output, and a single-ended-to-mixed-mode reduction is your
own postprocessing (typically with scikit-rf). Getting the reference-
impedance convention right when doing this by hand is a real, easy-to-get-
subtly-wrong step — [`more_examples/mesh_convergence/AGENTS.md` §2.6](../more_examples/mesh_convergence/AGENTS.md#26-analyze-the-results)
has a detailed writeup of the "engineering" vs. Bockelman-Eisenstadt
mixed-mode conventions and a real bug this caused, with a from-scratch
derivation method for a mixed single-ended/differential port set.

### Are results de-embedded to the port reference plane, like a calibration standard would do?

Yes, for ports at a port wall: a box side set to `'PORTWALL'`, where the
lines leave the layout. gds2palace writes two calibration standards per port
wall (thru lines of length L and 2 L with the layout's cross-section at the
wall), `run_sim` solves them, and `combine_snp` removes the port and the
coupling between the ports on that wall. See "Calibrated de-embedding at port
walls" in [the user's guide](userguide_md_format/gds2palace_workflow_userguide.md#calibrated-de-embedding-at-port-walls).

Ports inside the layout get an estimate instead: `combine_extend_snp.py`
calculates the port's series inductance from its size and removes it. That is
a geometric correction, not a calibration: it doesn't know the way of the
return current. For a via port in the de-embedding study it was about 45 % too
low (with the formula used until 0.18.0, which for such ports is close to
today's). Tube ports are not de-embedded: they stand
for a conductor, and its inductance belongs to the result.

The `_deembedded` Touchstone file says in its first lines which method was
used at each port.

### Can I use wave ports for a more accurately calibrated reference plane?

No — Palace itself supports wave ports, but this workflow only implements
lumped ports; see [the user's guide](userguide_md_format/gds2palace_workflow_userguide.md#using-wave-ports-instead-of-lumped-ports-not-supported).
For a calibrated reference plane, use ports at a port wall (previous question).

### Can I split a large layout into smaller models and combine the results?

Yes, at port walls. The KLayout plug-in klayout_em_export splits the region into
pieces (several region boxes) and exports each piece as its own model; setupEM
runs them and joins their results. Where two pieces meet, a line crossing the cut
gets a port wall port in each piece. Both are calibrated with the reference plane
on the cut, so the two results meet at the same plane and connect directly,
without an overlap or an estimated correction.

What the joined result leaves out: coupling between the pieces other than through
the lines that cross the cuts, because the cut is a metal wall in both models. Cut
across simple feed lines, at least D from devices (the same rule as for any port
wall), not between parts that couple. The wall runs through the whole stack, the
substrate included, so a line whose return current flows in the substrate (no
ground metal near it at the cut) sees a changed return path; the join was checked
with ground metal along the cut lines. In a test with a 480 µm coplanar line on
TopMetal2 with a wide and a narrow section, cut in the middle, the joined result
agreed with the full model within 0.01 in |S| up to 50 GHz; joining the uncalibrated
results was off by 0.1.

## Frequencies

### What is the adaptive frequency sweep, and how does it compare to HFSS's interpolating sweep?

The same idea: Palace solves a limited number of actual frequency points and
interpolates a dense output sweep from them (a reduced-order model), enabled
by default with `settings['adaptive_mesh_iterations']`-independent
`amr_tol`/`amr_max_dof` controlling the underlying adaptive mesh refinement
rather than the frequency interpolation itself. More output frequency points
still generally costs more time, since each interpolation point needs
solved data nearby.

### Can I simulate specific fixed frequencies, or get a field dump at one frequency?

`settings['fpoint']` adds discrete frequencies on top of the `fstart`/
`fstop`/`fstep` sweep; `settings['fdump']` additionally writes a field dump
at each listed frequency, for viewing in ParaView or in setupEM's built-in
3D field viewer (also available as the `fieldViewer` command, which can
render a screenshot without a window). See ["Adaptive mesh refinement at selected frequencies
only"](userguide_md_format/gds2palace_workflow_userguide.md#adaptive-mesh-refinement-at-selected-frequencies-only)
for how these interact.

### Why can't I simulate at 0 Hz, and how is DC handled?

FEM frequency-domain solvers can't solve at exactly 0 Hz. Ask for `fstart=0`
and gds2palace nudges the actual start frequency up slightly instead — you'll
see something like `WARNING: Start frequency changed from DC to 0.01 GHz!`
in the console — and `combine_snp` extrapolates a DC value into a separate
`_dc` Touchstone file from the low simulated points. Always check that file
before trusting it; it's an extrapolation, not a simulated data point.

The two low points are normally 10 MHz and 20 MHz. A full-wave solver can't
go arbitrarily low: the lower the frequency and the smaller the mesh cells,
the less the frequency-dependent part of the equations counts against the
rest, until it is lost in rounding. Palace then stops with
`SuperLUSolver: Found a singular matrix`, or the solver doesn't converge.
In our tests this started where frequency times cell size fell below about
2 MHz·µm, so 10 MHz is fine for the usual cell sizes of 1 µm and more. For a
`refined_cellsize` (or a `refined_cellsize_override` value) below 0.5 µm,
gds2palace 0.10.7 and newer moves the two points up: the first one is
5 MHz·µm divided by the smallest cell size, e.g. 25 MHz and 50 MHz for
0.2 µm cells. The same limit applies to a low `fstart` or `fpoint` that you
set yourself: gds2palace doesn't change those.

## Simulation settings

### Where's the full reference for what goes in the `settings` dict?

The code is the complete list — read [`util_simulation_setup.py`](../workflow/gds2palace/util_simulation_setup.py)
directly for a key you're unsure about (search for `get_optional_setting`
calls, which show the default). The most commonly used keys: `fstart`/
`fstop`/`fstep`/`fpoint`/`fdump`, `refined_cellsize`/`refined_cellsize_override`,
`meshsize_max`, `cells_per_wavelength`, `adaptive_mesh_iterations`/`amr_tol`/
`amr_max_dof`, `order`, `margin`/`air_around`, `boundary`,
`merge_polygon_size`, `preview_only`/`no_preview`/`no_gui`. The table in
[`AGENTS.md`](../AGENTS.md#settings) lists the optional keys a model
script normally uses, with their defaults. The [user's
guide's `settings` chapter](userguide_md_format/gds2palace_workflow_userguide.md#settings)
covers the everyday ones with examples.

### What does mesh/FEM order mean, and which should I use?

The polynomial degree of the FEM basis functions — order 1 (faster, less
accurate), order 2 (Palace's default, recommended), order 3 (slowest, most
accurate, Palace-only — Elmer has no cubic solver). Order 1 is fine for a
quick sanity check of port setup or layout, not for a number you'd report;
see the [mesh convergence studies](../more_examples/mesh_convergence/README.md)
for real order-1-vs-2 error data on actual structures.

### Which conductor model should I use: surface, hybrid, solve_inside or solve_inside_skin?

One setting chooses how conductors are modeled:

```python
settings['conductor_model'] = 'surface'            # default: surface impedance on all conductor faces
settings['conductor_model'] = 'hybrid'             # surface impedance by local trace width; thin layers and planes as volumes
settings['conductor_model'] = 'solve_inside'       # conductors meshed as volumes
settings['conductor_model'] = 'solve_inside_skin'  # volumes + thin layers along the faces for the skin effect
```

| | `'surface'` | `'hybrid'` | `'solve_inside'` | `'solve_inside_skin'` |
|---|---|---|---|---|
| In HFSS | impedance boundary (Solve Inside off) | – | Solve Inside | Solve Inside with a skin-depth-based mesh operation |
| Peak Q of coils on TopMetal1/2 | 18–30 % too high | 1–3 % too low | 4–8 % too low | 2–3 % too low |
| Insertion loss (baluns) | 0.02–0.15 dB too low | 0.07–0.09 dB too high | 0.03–0.15 dB too high | up to 0.05 dB too high |
| Unknowns at the same mesh | 1× | up to 1.1× | about 1.2× | 1.75–2.5× |
| Run time at the same mesh | 1× | 0.7–1.4× | 1.15–1.9× | 1.8–4.2× |

The Q errors are for the peak Q of coils with 2–8 µm traces. Below the peak, the surface model is even more optimistic: 24–37 % at half the peak frequency. Coils with wider traces were not tested. Their error is probably smaller, because the side walls and edges carry a smaller part of the current.

Errors are relative to `'solve_inside_skin'` at a 1 µm mesh, from the
[mesh convergence studies](../more_examples/mesh_convergence/README.md)
(five SG13G2 structures, 2 µm mesh); those of `'hybrid'` and the run times are for coils and baluns,
from the [conductor model study](../more_examples/conductor_models/README.md),
which ran all models on one machine, one run at a time; on straight lines, the
volume models cost less (1.0–1.1× and 1.4–2.0×). `'surface'` is fine for inductance,
coupling, match and balance, which hardly depend on the conductor model. For
Q and loss, use `'hybrid'` while designing and `'solve_inside_skin'` for final
numbers. `'hybrid'` is new and still experimental, runs with Palace only (0.18 or newer), and is not for coplanar lines with a
narrow gap: its impedance is that of a single trace without neighbours. The surface model has three known errors: too little loss in thick
conductors (side walls at low frequency, edges and corners at high
frequency), and up to twice the loss in thin layers that carry current on
one face only (Metal1-Metal5 ground planes, MIM capacitor plates). On a
given layout, these can add up or cancel, so its loss error is hard to
predict.

Earlier results with the surface model stay valid for inductance, coupling,
resonances, match and balance. Only where Q or loss sets a design decision,
e.g. VCO phase noise or LNA noise figure, is it worth rerunning a model with
`'hybrid'` or one of the volume models.

What the errors mean for typical designs (2 µm mesh; reference
`'solve_inside_skin'` at 1 µm; for the line, R' against a 2D calculation and the
attenuation against the most accurate run, with skin layers also in the Metal1
ground plane; without `'hybrid'`, which is newer than these runs):

| Design | Figure of merit | `'surface'` | `'solve_inside'` | `'solve_inside_skin'` |
|---|---|---|---|---|
| LC VCO tank, coil on TopMetal1/TopMetal2 with 2–8 µm traces | coil Q at its peak; phase noise ~ 1/Q² where the coil sets the tank Q | Q +18…+30 %: phase noise 1.4–2.3 dB too optimistic | Q -4…-8 %: phase noise 0.35–0.7 dB pessimistic | Q -2…-3 % |
| LNA input match, baluns, matching networks | insertion loss, adds 1:1 to the noise figure of an LNA | 0.02–0.14 dB too optimistic | 0.03–0.15 dB pessimistic | up to 0.05 dB pessimistic |
| MIM capacitor in a tank or matching network | series resistance, capacitor Q | series R about 2x (`palace_rfcmim.py`, 10 MHz: 1.88 instead of 0.87 Ω), capacitor Q about half | right | right |
| TopMetal2 line over a Metal1 ground plane (`palace_line_viaport.py`) | attenuation (dB/mm), line resistance R' | up to 0.09 dB/mm too lossy (+9…+39 %); R' +21…+41 % | up to 0.03 dB/mm too lossy (+8 %); R' up to +11 % | within 0.01 dB/mm (+1 %); R' -0.5…+6.4 % |
| any structure | inductance, coupling, SRF, match, amplitude and phase balance | all models within about 1 % of each other | | |

- **The surface model's loss error has no fixed sign.** It gives too little loss in thick conductors (coils on TopMetal1/TopMetal2) and too much in thin layers that carry current on one face (Metal1-Metal5 ground planes, MIM capacitor plates). On the MIM-loaded balun of the mesh convergence studies, both errors cancelled to 0.02 dB. So a surface model result is neither an upper nor a lower bound for the loss.
- **Loss errors in dB hide the relative error.** 0.05 dB on a balun with 1.2 dB insertion loss is 4 % of its loss, 0.1 dB on 1.1 dB is 9 %. At a PA output, 0.1 dB is 2.3 % of the output power.
- **The reference is converged FEM, not measurement.** Against measurement, the stackup matters as much as the conductor model: in the L6n2 inductor study (`more_examples/measured_vs_simulated/more_accurate_models_L6n2_v3`), filled metals at 2 µm with the planar stackup gave peak Q -8.4 % and SRF -9.0 %, with conformal passivation over TopMetal2 Q -4.6 % and SRF -1.6 %, and at 1 µm Q -3.3 % and SRF -1.0 %.

`'solve_inside_skin'` sets its skin layers for the highest simulation frequency, so
there is no need to tune anything when the sweep runs far beyond the band of
interest (skin layers sized for 200 GHz on a 30 GHz transformer changed Q by
1 %). The cell size must not exceed the smallest gap or trace width, for
every conductor model: where traces are about 2 µm apart,
`'solve_inside_skin'` at 4-5 µm was worse than `'solve_inside'` at 2 µm.
Where they are wider (5 µm in the spiral inductor), `'solve_inside_skin'` at
5 µm was within 4 % in Q.

**Scripts from earlier versions.** Before gds2palace 0.9.0, the setting was
`settings['filled_metals']`. It still works: `True` is the same as
`'solve_inside'`, `False` the same as `'surface'`, and the model script prints
a note. Don't give both settings with different meanings: the script stops
with an error.

**How the skin layers are placed.** `'solve_inside_skin'` adds thin layers
along all faces of the conductors, so that the mesh resolves the skin effect
without a fine mesh along the surface. There is nothing to set; these are the
rules:

1. The depths are 0.4 and 1 skin depth at the highest simulation frequency
   (the largest of `fstop`, `fpoint`, `fdump`), from each layer's
   conductivity, e.g. 0.094 and 0.236 µm for TopMetal2 at 150 GHz.
2. Layers thinner than 4 skin depths at the highest frequency get no skin
   layers. They gain little, but their very thin skin layers cost much solver
   effort. In SG13G2 these are Metal1-Metal5 up to about 1 THz, TopMetal1
   below about 35 GHz and TopMetal2 below about 15 GHz. So at low GHz
   frequencies, `'solve_inside_skin'` builds the same model as `'solve_inside'`.
3. Vias, sheet layers, PEC layers and layers with a conductivity above
   1e8 S/m (a stand-in for a perfect conductor, e.g. SUBGND in older
   stackups) get no skin layers.
4. A depth is only used if a core of at least 1/3 of the layer thickness
   remains.

The model script prints the depths used per layer, or why a layer got none.

See also "Accuracy at high frequency" in the [user's
guide](userguide_md_format/gds2palace_workflow_userguide.md#accuracy-at-high-frequency).

### Why is my simulated DC/low-frequency resistance wrong for a narrow trace?

Conductors here are meshed as hollow surface shells with a surface-impedance
boundary condition — a skin-effect/high-frequency approximation. For a trace
whose width is only on the order of its own metal thickness, the side-wall
contribution that approximation can't resolve becomes a large fraction of
the cross-section, giving an inaccurate DC/low-frequency resistance. It's
not an issue at high frequency (genuinely in the skin-effect regime) or for
a normally-proportioned trace. [`more_examples/EM_temperature_coefficient`'s
README](../more_examples/EM_temperature_coefficient/README.md) walks through
hitting this with a 2 µm-wide test line and switching to the standard,
much-wider `line_simple_viaport` structure instead. See also ["Limits of
conductor loss calculation"](userguide_md_format/gds2palace_workflow_userguide.md#limits-of-conductor-loss-calculation).
`settings['conductor_model'] = 'hybrid'` (or `'solve_inside'`, `'solve_inside_skin'`) gives the
correct DC/low-frequency resistance for any trace width.

### What boundary condition types are available?

Each of the six outer box faces independently: `ABC` (absorbing, plays the
role of a radiation boundary), `PEC`, or `PMC`. PML isn't implemented in AWS
Palace yet; `'PML'` is accepted and treated as `'ABC'`. On the four sides
(xmin, xmax, ymin, ymax), `'PORTWALL'` makes a port wall: a PEC wall at the
layout edge whose ports are calibrated (see the de-embedding question above;
Palace only).

## Mesh

### Why is the mesh so much coarser here than in openEMS?

By default this FEM workflow models conductors as hollow shells with a
surface impedance boundary condition, so there's no need to mesh into skin
depth the way a solid-conductor FDTD tool (like openEMS) does. 2-5 µm is a
good `refined_cellsize` starting point for most IHP SG13G2 models. With
`conductor_model = 'solve_inside'` (conductors as volumes), the second order
elements still follow the skin effect reasonably with 2 µm cells (loss up to
about 18 % too high above 50 GHz for TopMetal2), and `'solve_inside_skin'` removes most
of that error without a finer mesh. `'hybrid'` (Palace only) keeps thick traces hollow and
gets their loss from the trace width.

### Can I refine one layer more finely than the global mesh setting?

`settings['refined_cellsize_override'] = [['LayerName', value_um], ...]`
pins specific metal layers to their own fixed cell size regardless of what
the rest of the sweep varies — used in the mesh convergence balun_mim study
to keep a wide reference layer coarse while refining everything else.

### How fine does my mesh actually need to be, and is adaptive mesh refinement worth it?

Don't guess — [`more_examples/mesh_convergence`](../more_examples/mesh_convergence)
is six worked convergence studies on real IHP structures (a coil, a
transformer, three different couplers/baluns on SG13G2, and a MOM capacitor
on SG13CMOS5L) with concrete
mesh-size/order/AMR-iteration recommendations and the actual Max|ΔS| numbers
behind them; [`palace_summary.py`](../scripts/README.md) can render the
AMR convergence chart for a run of your own with one command.

## Running the solver

### Palace is Linux-only. What actually happens on Windows?

gds2palace generates model files (`config.json`, the mesh) on any platform,
including Windows — that part has no Palace dependency. The Palace *solver*
itself needs Linux: WSL, a native Linux machine, or a remote Linux host
reachable over SSH. The install script for Windows
([`scripts/install_windows`](../scripts/install_windows/README.md)) sets up
both sides: gds2palace and setupEM on Windows, Palace in WSL. On a Linux
machine without sudo, the Linux install script installs Palace as the pip
package palace-solver instead of the Apptainer container
(`python -m gds2palace.scripts.install_palace --install` does this step on
its own). To install Palace by hand, see the
[top-level README](../README.md)'s system requirements and [`building-palace-apptainer.md`](building-palace-apptainer.md)/
[`building-palace-spack.md`](building-palace-spack.md) for installing it.

### How do I actually run a model once it's generated?

Every generated `_data` directory gets a `run_sim` script
(`utilities.create_run_script()`), which calls a `run_palace config.json`-
style wrapper followed by `combine_snp` for Touchstone conversion. The
directory also holds `combine_extend_snp.py`, the result script of the
gds2palace that wrote the model, and the `combine_snp` wrapper from
`scripts/` runs that copy, so a stale `~/scripts` copy can't silently skip
e.g. the port wall calibration (`run_sim` warns about a wrapper that would) — see
[`scripts/README.md`](../scripts/README.md) for `run_palace` (local/
apptainer) and `run_palace_remote` (scp the model over, run it, scp results
back over SSH). Passwordless SSH (key-based auth) is required for the
remote variant to work non-interactively.

### How do I know that Palace (or Elmer) is installed correctly?

Run the installation check on the machine where the solver runs
(gds2palace 0.13.2 and newer): `python -m gds2palace.scripts.check_palace`
for Palace, `python -m gds2palace.scripts.check_elmer` for Elmer. Each one
solves a small model that ships with gds2palace, through the same scripts a
real model uses, and compares the results with stored values. It ends with
`Palace <version> is ready` (or the same for Elmer) or names what failed.
The Elmer check also tells whether your Elmer build has MUMPS, which Elmer EM
models need. When a model fails but the check passes, look for the problem
in the model. In setupEM, **Simulator > Check Solver Installation** runs the
check for the selected solver. See [`scripts/README.md`](../scripts/README.md).

### My `run_sim` script can't find `run_palace`/`combine_snp` when run from a remote script, but it works fine when I SSH in interactively. Why?

A non-interactive `ssh host "command"` typically does **not** source
`~/.profile` or `~/.bashrc` — so a PATH extension that lives there (common
for a `scripts/` directory holding `run_palace`/`combine_snp`) is invisible
to that command, even though the exact same command works fine once you're
actually logged in. Fix it by sourcing the profile explicitly in the remote
command, e.g. `ssh host "source ~/.profile && ./run_sim"`.

### Can this scale out to a cluster or run multiple MPI ranks?

Yes — Palace supports MPI-parallel runs (`palace -np N config.json`, however
your `run_palace` wrapper invokes it), whether from an apptainer container,
a native/spack build or the pip package palace-solver. The `run_palace` that
the installers write (container or pip package) takes the number of processes
from `PALACE_NP`, else from the Slurm allocation. Scaling to a full cluster
(several nodes) is possible the same way it would be for any Palace install,
but not with the pip package, which runs on one machine; this workflow only
generates the input files and a simple run wrapper, not cluster job
submission.

### What's the difference between `preview_only`, `no_preview`, and `no_gui`?

All three suppress some part of gmsh's interactive FLTK window:
`preview_only=True` shows the unmeshed geometry and stops there (no
meshing/solve at all — useful for a quick geometry/port sanity check);
`no_preview=True` skips *just* the unmeshed-geometry preview but still
meshes and shows the meshed model; `no_gui=True` suppresses every gmsh
window and proceeds straight through meshing and config generation with no
display at all — the one you want for a fully headless/automated run. A
common typo (`settings['nogui']` instead of `settings['no_gui']`) is
silently ignored rather than erroring, which can leave a "hung" headless run
actually blocked in a GUI event loop with no visible window — see
[Automation and AI-agent-driven workflows](#automation-and-ai-agent-driven-workflows)
for how to spot this.

### Palace's log says "GMRES solver did NOT converge". What does that mean?

The linear solver hit its iteration limit (`settings['solver_maxits']`,
default 400) at that frequency. Palace does not stop: it carries on and
still writes S-parameters for that frequency, but they are unreliable.
setupEM flags these frequencies in its log; from a script, search the
Palace output for `did NOT converge`.

The usual cause is Palace's default preconditioner, which factorizes only
the real part of the system and leaves absorbing boundaries, port
resistances and losses out. It can fail at high frequency, where the model
radiates, but also at a single low frequency: an inductor failed at 2.4 GHz
and gave 1.1 nH instead of 2.5 nH, while it converged at 0.1 and 10 GHz.
gds2palace therefore sets `settings['complex_coarse_solve'] = True` by
default, for every model, which factorizes the full complex system. In the
failing test cases this cut the iterations from 400 to 1-31 per frequency
and the run time by 3.5-6x. It costs peak RAM, depending on the model
1.0-1.6x at order 2 and 1.5-1.9x at order 1. If a model still doesn't
converge with it, raise `settings['solver_maxits']`, and check the model
and mesh. If you turned it off to save memory, turn it back on first.

### When should I make `settings['solver_tol']` smaller than its default 1e-6?

Palace's linear solver is iterative: it stops when the remaining error of
the equations (the residual) is below `solver_tol` times its start value.
The S-parameters then carry a small error of their own, roughly in
proportion to `solver_tol`. With the default 1e-6, this error was far below
the mesh error in the models we checked, so usually there is no reason to
change it.

Two cases where it can show up:

- **Small loss of short lines with a coarse skin-layer mesh.** The loss of a
  100 to 300 µm line is a small difference between large numbers, so a
  small error in S is a larger error in the loss. In our test lines
  (`conductor_model = 'solve_inside_skin'`, 5 µm mesh), 1e-6 left the loss
  about 1 to 2 % off; 1e-7 brought it within 0.4 %, 1e-8 within 0.05 %.
  For the 300 µm line with a 2 µm mesh, the loss was within 0.3 % at 1e-6
  already, with the surface model within 0.1 %. For inductors,
  transformers, baluns and MIM capacitors we saw no such effect.
- **The lowest frequency point of an adaptive sweep.** The sweep must
  reproduce the extra low frequency points (e.g. 10 MHz) from its few
  samples. If it can't, the Palace log says `the PROM did not reproduce it
  to the tolerance (and still does not)`, and the result at that frequency
  is the interpolated value. For an inductor on 10 processes this made the
  series inductance at 10 MHz 7 % too high (5.40 instead of 5.03 nH);
  1e-7 halved the error, 1e-8 removed it (the log message stayed, the
  result was right). It depends on the number of
  processes: the same model on 16 processes was fine at 1e-6. The DC point
  that `combine_snp` extrapolates from the lowest frequencies inherits
  such an error.

A smaller tolerance costs run time: in these tests 1e-7 took 1.2 to 1.5
times as long, 1e-8 1.5 to 2.2 times, 1e-9 2.3 to 3.4 times. Use it for the
model where it matters, not as a general setting.

## Output and results

### Palace writes CSV. Where does the Touchstone file come from?

`combine_snp` (which runs `combine_extend_snp.py`) scans the output
directory and converts Palace's raw `port-S.csv` (or Elmer's
`scalar_results`) into standard `.sNp` Touchstone files, including the de-embedded variant. `run_sim` already
calls this automatically as its last step. See [`scripts/README.md`](../scripts/README.md).

### What are the `_dc` and `_deembedded` files next to my main result?

`_dc` is the DC-extrapolated variant (see [Frequencies](#frequencies)
above); `_deembedded` has the port parasitics removed: calibrated at port
walls, an estimated port inductance at the other ports (see
[Ports](#ports)). Its first lines say which, per port, and with port walls a
`_deembedding.json` next to it has the details. The plain result has neither
suffix.

### How do I check whether a run actually finished, from a script?

`python scripts/palace_summary.py <path>` prints DOF, mesh size, solve time,
peak RAM, GMRES iterations per solve and (for AMR) error indicators, and — usefully for automation —
**exits with a nonzero status if any run it looked at has no results yet**,
so it can be chained after `run_palace` to detect completion without parsing
`palace.json` yourself.

### How do I plot results without setupEM?

[`plot_snp.py`](https://github.com/VolkerMuehlhaus/plot_snp) (a standalone,
separate scikit-rf-based script/repo) for a quick look, or load the
Touchstone file with `skrf.Network`
directly and plot with matplotlib yourself — use the `Agg` backend
(`matplotlib.use("Agg")` before importing `pyplot`) and `fig.savefig(...)`
instead of `plt.show()` for a headless/scripted run.

### Is there a circuit-model extraction tool?

`snp2le` (a separate open-source tool, which setupEM's Model Fit button
wraps) extracts a lumped-element SPICE/Spectre netlist from an S-parameter
result. For narrowband, device-specific fits the `lumpedmodel` project has
simple calculation-based extractors, and a scikit-rf vector-fit script
handles arbitrary n-port black-box fitting.

## Elmer FEM alternative

### When would I use Elmer instead of Palace?

Elmer is a second, independently-implemented FEM solver this workflow can
target instead of Palace — useful for cross-checking a result, or if you
specifically need thermal simulation (Palace doesn't do that). It solves
every frequency point directly rather than interpolating, has no
zero-voltage-port excitation shortcut (its constraint-modes analysis solves
every defined port in one run regardless of voltage), doesn't yet support
sheet-resistor layers, and generally runs slower for a large sweep.
See ["Using gds2palace with Elmer FEM for EM
simulation"](userguide_md_format/gds2palace_workflow_userguide.md#using-gds2palace-with-elmer-fem-for-em-simulation)
in the user's guide.

### Can I do thermal (heat conduction) simulation with this workflow?

Yes, via Elmer — [`more_examples/thermal_simulation_using_Elmer`](../more_examples/thermal_simulation_using_Elmer)
is the complete worked example (GDSII + stackup thermal material properties
→ Elmer mesh → `ElmerSolver` → temperature field), including the setupThermal
GUI alternative and how to define heat sources/constant-temperature
boundaries.

## Starting from scratch for a new technology

### How do I build a stackup for a foundry PDK that isn't already provided?

Hand-write (or copy and adapt) an XML stackup file following [`doc/XML_stackup_format/XML_stackup_format.md`](XML_stackup_format/XML_stackup_format.md) —
every dielectric's thickness/permittivity, every metal/via layer's GDSII
layer number/thickness/conductivity/Z-position, and loss tangent data if
available. setupEM's Stackup Editor (`Tools > Edit Stackup XML...`, with a
live cross-section preview, and an ADS Momentum `*.subst`/`*.ltd` importer)
is a GUI convenience for this — gds2palace itself has no importer of its
own; you're editing the XML directly or via that GUI.

### How do I validate a brand-new stackup before trusting it on a real design?

Simulate something with a known answer first — a microstrip line sized for
50 Ω on a known layer pair, checked against hand calculation — before
trusting the stackup on a real design. The single microstrip line and balun
examples in the [user's guide's Examples chapter](userguide_md_format/gds2palace_workflow_userguide.md#examples)
are a reasonable template for this kind of sanity check.

## Automation and AI-agent-driven workflows

### Is gds2palace actually suitable for driving from a script or an AI agent, not interactively?

Yes, and this is close to its native mode rather than a workaround: every
model is already "just" a Python script, gmsh's interactive window can be
fully suppressed (`settings['no_gui'] = True`), and there's no license
server or GUI state to manage. [`more_examples/EM_temperature_coefficient/palace_tcoef.py`](../more_examples/EM_temperature_coefficient/palace_tcoef.py)
is a small real example that builds two model variants (different
temperatures) in one headless script run with no user interaction.

### Can an agent generate the GDSII geometry itself, not just the stackup and ports?

Yes, with plain [gdstk](https://heitzmann.github.io/gdstk/) or
[gdspy](https://gdspy.readthedocs.io/) — no GUI needed
there either. [`more_examples/inductor_synthesis_no_external_library`](../more_examples/inductor_synthesis_no_external_library)
is the deep end of this: a fully automated pipeline that generates candidate
inductor layouts by code across a geometry sweep, runs a fast gds2palace
pass on each, refines the best candidates toward a target L/frequency, and
finalizes a full-accuracy layout — with no human decision in the loop past
setting the target and sweep ranges.

### What does a "generate several variants, simulate, compare" pipeline look like end to end?

[`more_examples/mesh_convergence/AGENTS.md`](../more_examples/mesh_convergence/AGENTS.md)
is written specifically as a step-by-step playbook for an AI coding agent
reproducing this kind of study: how to measure a layout's real feature sizes
without a GUI (KLayout in RBA batch mode), which settings to vary and how,
concrete gotchas (see the next two questions), how to hand off to a remote
Palace host, and — importantly — a checklist of what's safe to decide
autonomously versus what's design intent you should confirm with the user
first (frequency range, true port reference impedances, whether a test
structure includes its real compensation components, and so on).

### What's the most common way a headless/automated run silently breaks?

Two, both encountered in practice: (1) `settings['nogui']` (missing
underscore) is silently accepted as an unrecognized key rather than
erroring, defaulting `no_gui` back to `False` — gmsh then sits blocked in
its `gmsh.fltk.run()` GUI event loop with no visible window in a
non-interactive session, which looks like a hang; check the OS-level CPU
usage of the process (near-zero after the first few seconds is the
tell — a real meshing pass keeps the CPU busy) rather than assuming it's
just slow. (2) Python fully buffers stdout when it isn't attached to a
terminal, so a long generation run's progress can appear to print nothing
at all until it finishes when redirected to a log file — use `python -u`,
or just watch the filesystem for the expected `.msh`/`config.json` to
appear.

### How does an agent (or script) actually get a model onto a Palace solver, given Windows can't run one?

The same `run_palace`/`run_palace_remote` scp/ssh hand-off a human would use
(see [Running the solver](#running-the-solver)) — there's nothing
agent-specific about it beyond the non-interactive-shell PATH gotcha
mentioned there (`ssh host "source ~/.profile && ./run_sim"`). Run
variants sequentially rather than in parallel unless you've confirmed the
remote host actually has spare cores/RAM for concurrent solves — AMR runs in
particular can consume most of a machine's RAM on their own.

### How should an agent choose settings like frequency range or mesh size instead of guessing?

Some things are directly measurable from the GDS or inferable from the
stackup (feature size → mesh cell size, via pitch → `merge_polygon_size` —
[`AGENTS.md` §2.1](../more_examples/mesh_convergence/AGENTS.md#21-understand-the-geometry-before-choosing-any-mesh-sizes)
has concrete KLayout-batch-mode snippets for measuring both without a GUI).
Others are design intent that has to be asked rather than derived — the
target frequency band, how the user actually runs Palace, and (for a
differential structure) the *true* external reference impedances rather
than whatever `port_Z0` the simulation ports happen to use for convenience.
[`AGENTS.md` §4](../more_examples/mesh_convergence/AGENTS.md#4-questions-to-ask-the-user-before-starting-a-new-study)
is a concrete checklist of which is which.

### Can an agent verify a result without a human looking at a plot?

To a real extent, yes: confirm the expected `.msh`/`config.json` files exist
rather than trusting a clean process exit; chain `palace_summary.py` (exits
nonzero if a run has no results yet) after `run_palace` to detect completion
programmatically; and where an independent closed-form answer exists,
compare against it directly instead of only checking "did it run" —
[`more_examples/EM_temperature_coefficient`](../more_examples/EM_temperature_coefficient)
computes an expected trace resistance from the stackup's own conductivity
equation and compares it against the simulated S21, and the mesh_convergence
balun_mim study verifies a MIM capacitor's EM-simulated value against its
GDS text-label nominal value the same way.

## Other topics

### What does this cost, compared to a commercial FEM or MoM license?

gds2palace, AWS Palace, and Elmer FEM are all open source and free to use —
no license server, node-locking, or per-seat cost. You still need to build
or install the actual solver binaries yourself (see [Running the
solver](#running-the-solver)).

### Does this only work for RFIC layouts, or can I simulate a PCB the same way?

The workflow doesn't care what the geometry represents — GDSII plus an XML
stackup is the only requirement. One of the shipped examples imports a PCB
lowpass filter layout on RO4003 substrate into KLayout, saves it as GDSII,
and simulates it with a stackup built for that PCB material (see
`palace_pcb_lowpass.py` in the [user's guide's example list](userguide_md_format/gds2palace_workflow_userguide.md#list-of-examples)).

### Is there a schematic-and-layout co-simulation view, like ADS linking a schematic to Momentum?

No — this is a layout-in, S-parameters-out EM flow only, with no schematic
capture or live circuit-simulator link. Touchstone results are meant to be
imported into whatever circuit simulator you already use.
