# Conductor models: which one to use, and why

`settings['conductor_model']` decides how gds2palace models the metals. It hardly matters for inductance, coupling, resonance and match. It matters a lot for loss: on the coils of this study, the peak Q differs by up to 30 % from one model to the next.

This page starts with the recommendation. The next sections explain where the difference comes from, and then show the evidence, one step at a time.

- [Which model should I use?](#which-model-should-i-use)
- [1. The four models](#1-the-four-models)
- [2. Why the surface model gets the loss wrong](#2-why-the-surface-model-gets-the-loss-wrong)
- [3. How `'hybrid'` corrects this](#3-how-hybrid-corrects-this)
- [4. Evidence, from a single line to complete baluns](#4-evidence-from-a-single-line-to-complete-baluns)
- [5. Where `'hybrid'` reaches its limits](#5-where-hybrid-reaches-its-limits)
- [6. What it costs](#6-what-it-costs)
- [7. Do I have to repeat older simulations?](#7-do-i-have-to-repeat-older-simulations)
- [How the study was run](#how-the-study-was-run)
- [Files](#files)

## Which model should I use?

`'hybrid'` is new in gds2palace 0.18.0 and experimental: this study is what it was checked on. Check a result that matters against `'solve_inside_skin'`.

| you need | `settings['conductor_model']` |
|---|---|
| inductance, coupling, resonance, match and balance | `'surface'` (the default), the fastest |
| Q and insertion loss while designing | `'hybrid'`: close to the volume models, mostly 1.0-1.4x the run time of `'surface'` |
| Q and insertion loss, final numbers | `'solve_inside_skin'`: the most accurate, and the most expensive |
| loss of coplanar lines with a narrow gap | `'solve_inside_skin'` (see [section 5](#5-where-hybrid-reaches-its-limits)) |
| Q and loss with Elmer as the solver | `'solve_inside'` or `'solve_inside_skin'`: `'hybrid'` is for Palace only (0.18 and newer) |

![Error of the coil Q, error of the insertion loss and run time, one row per model](results/plots/overview.png)

Every row is one model, and every dot one structure: four coils (left), two baluns (middle), and all six (right). The numbers give the range. All runs use a 2 µm mesh. The reference is `'solve_inside_skin'` with a 1 µm mesh, for one of the coils (L6n2) the measurement.

The surface model is fast, but its coil Q is 22-30 % too high. `'hybrid'` is 1-3 % too low instead, for 0.7-1.4x the run time.

For the insertion loss of the two baluns, the surface model looks good, too. On one of them this is luck: two errors with opposite signs cancel ([step 4](#step-4-baluns-with-both-errors-at-once)).

## 1. The four models

![The conductor models on a TopMetal2 trace, cross sections to scale](results/plots/sketch_conductor_models.png)

- **`'surface'`** leaves the metal hollow. Its faces get a surface impedance that stands for the metal behind them. This saves the many small cells that the skin effect would need.
- **`'hybrid'`** also leaves thick traces hollow, but with a surface impedance that fits the width of each trace. Thin layers and planes are meshed inside.
- **`'solve_inside'`** meshes the inside of all conductors, with cells of about `refined_cellsize`.
- **`'solve_inside_skin'`** adds thin layers along all faces, where the skin effect puts the current. Their depth follows from the highest frequency, not from `refined_cellsize`. Metal thinner than 4 skin depths gets none.

## 2. Why the surface model gets the loss wrong

A surface impedance is exact for one case: a wide, flat metal sheet with the same current on both faces. Two common situations are different, and their errors have opposite signs.

![The two loss errors of the surface model, cross sections to scale](results/plots/sketch_surface_model_errors.png)

**(a) Too little loss in thick traces.** At low frequency, the current fills the whole cross section. The surface model lets all four faces conduct as if each were a wide sheet, the side walls too, so the trace looks wider than it is. At high frequency, the real current crowds into the edges and corners, which adds loss. The surface model doesn't know about that either.

**(b) Too much loss in thin layers with current on one face.** The return current in a ground plane is on the face toward the line. The surface model expects half of it on the other face, so the plane gets up to twice its real resistance. The same happens in the plates of a MIM capacitor.

So the surface model can be too optimistic or too pessimistic, and on a complete circuit, the two errors can add up or cancel. Its loss is neither an upper nor a lower limit.

## 3. How `'hybrid'` corrects this

![How the hybrid model treats thick traces, thin layers and planes](results/plots/sketch_hybrid.png)

**1. Thick traces get an impedance for their width.** The impedance is chosen so that all four faces together have the resistance of a real trace with this width and thickness, from DC to high frequency. It comes from a table of 2D field calculations (`lines/make_impedance_table.py`). The table only knows ratios, width to thickness and thickness to skin depth. That makes it valid for every non-magnetic metal and every thickness, not only for the aluminium layers of SG13G2. gds2palace finds the width from the layout, at every place of a layer.

**2. Thin layers are meshed inside.** For layers thinner than 2.5 skin depths at the highest frequency, no impedance on hollow faces is right for every current. Meshing them inside is, and with few cells across the thickness it costs little.

**3. Thick planes are meshed inside, too.** A thick layer can also be a ground plane with its current on one face. gds2palace looks for metal that is more than 3 times wider than its distance to the metal above or below that it runs along. Such a layer gets the mesh of `'solve_inside_skin'`. So does a layer that is more than 100 skin depths thick at the highest frequency, where the table ends.

There is nothing to set. The model script prints what it found, here for the MIM-loaded balun:

```
Hybrid conductor model: layers meshed inside, thinner than 2.5 skin depths at 22 GHz: Metal3, Metal4, Metal5, MIM
Hybrid conductor model: surface impedance by local width
  TopMetal1: width 3.78, 480 triangles
  TopMetal1: width 7, 12090 triangles
  ...
```

## 4. Evidence, from a single line to complete baluns

### Step 1: one trace on its own

![Line resistance of the conductor models against the 2D calculation, for four trace widths](results/plots/lines_R.png)

These straight TopMetal2 lines run over an ideal ground, so only the trace has loss. That isolates error (a). The black line is a separate 2D calculation of the resistance; the grey band marks ±5 %, about the accuracy of this comparison.

The surface model has too little resistance at every width. The 2 µm trace is the worst: 40 % of the real value at 1 GHz, because a trace that is narrower than it is thick has more side wall than top. `'hybrid'` stays within 7 % at all widths, from 1 to 150 GHz, almost as good as `'solve_inside_skin'`. `'solve_inside'` is right at low frequency and up to 16 % high at 30-150 GHz, because 2 µm cells are too large for the skin effect.

### Step 2: coils

![Q of the coils against frequency for the conductor models](results/plots/coil_q.png)

Coils are made of such traces, so error (a) decides their Q. The surface model gives 22-30 % too much at the peak. With `'hybrid'`, the curves lie on those of `'solve_inside_skin'`, 1-3 % below the reference. The turns are only 2-5 µm apart here, and the impedance of a single trace still works.

Inductance and coupling are within about 1 % for all models.

### Step 3: against a measurement

![Differential Q of L6n2 for the conductor models and the measurement](results/plots/l6n2_q.png)

L6n2 is a measured inductor with 4 turns. The surface model's peak Q is 29 % above the measurement, `'hybrid'` 2.5 % and `'solve_inside'` 2 % below it. Inductance and self-resonance are within about 2 % for all models. (`'solve_inside_skin'` builds the same model as `'solve_inside'` here: up to 14 GHz, no layer is thicker than 4 skin depths.)

The stackup matters as much as the conductor model here: this one includes the conformal passivation, see the [L6n2 v5 study](../measured_vs_simulated/more_accurate_models_L6n2_v5/README.md).

### Step 4: baluns, with both errors at once

![Insertion loss of the two baluns for the conductor models](results/plots/balun_il.png)

The **MIM-loaded balun** has thick coil traces and thin MIM plates. The surface model is within 0.02 dB of the reference, but by luck: too little loss in the coils and too much in the MIM plates cancel. Another layout with the same parts can come out differently. `'hybrid'` treats both correctly and is 0.07 dB high, between the two volume models.

The **D-band balun** has only thin planes and thick traces. The surface model is 0.06 dB low, `'hybrid'` 0.09 dB high. This is an effect of the 2 µm mesh, as with `'solve_inside'` (0.16 dB): with a 1 µm mesh, `'hybrid'` is within 0.02 dB.

### Step 5: other metals, planes and neighbours

The structures above are all from SG13G2. To see whether `'hybrid'` also works elsewhere, we made up some cases: copper coils, 3 and 6 µm thick, and lines close to planes and to other lines.

![Error of the resistance against frequency for the made-up cases](results/plots/synthetic_R.png)

- **Copper coils.** The peak Q is 14 % too high (3 µm thick) and 10 % too high (6 µm) with the surface model, and 3 % too low with `'hybrid'` in both cases. So the table also works for copper and for thicker metal.
- **A line over a Metal1 ground plane** shows error (b): the thin plane makes the surface model up to 48 % too lossy. `'hybrid'` meshes Metal1 inside and stays within 6 %.
- **A line over a thick plane, and a thick plane between two lines.** Here the plane rule is at work: `'hybrid'` meshes the plane and the wide line inside, and is within about 2 %. The surface model is between 18 % too low and 21 % too high, depending on frequency.
- **Two lines on top of each other.** These lines are too narrow for the plane rule, so they stay hollow. `'hybrid'` is at most 9 % too high in resistance, the surface model 11-33 % too low. With opposite currents, the inductance of `'hybrid'` is 10 % too high at 0.5 GHz and right from about 5 GHz.
- **A coplanar line with a 3 µm gap** is the case that `'hybrid'` doesn't cover, see section 5.

### Step 6: port walls

Ports on a [port wall](../../doc/userguide_md_format/gds2palace_workflow_userguide.md#port-walls) are calibrated with two short lines that gds2palace cuts out of the layout and simulates as models of their own. They must have the same loss as the line in the model, or the calibration is wrong. So they use the same conductor model, and the same layers are meshed inside.

The last two panels of the figure above check this, with the 200 µm line after de-embedding. With `'hybrid'`, its resistance is within 6 % of the reference over an ideal ground, where the line is hollow, and within 2 % over a thick plane, where line and plane are meshed inside. That is about the same as without port walls.

## 5. Where `'hybrid'` reaches its limits

**Coplanar lines with a narrow gap.** The table describes a trace on its own. Next to other metal on the same layer, the current moves to the edge that faces it, and `'hybrid'` doesn't know that. For the line with a 3 µm gap to the ground beside it, the resistance is 19 % too low at 0.5 GHz, 8 % at 5-10 GHz, and within 3 % from 40 GHz. The surface model is 8-34 % too low. Use `'solve_inside_skin'` for such lines. The model script prints a note when a trace has metal at least 3 times wider beside it on the same layer, closer than its own width and along 5 widths. The turns of a coil have neighbours of their own width and get no note.

**Wide metal just below the plane limit.** The rule for planes switches at a width of 3 times the distance. Metal a little narrower than that stays hollow. In the 2D calculations made for this rule, its loss is then up to about 11 % off. The model script prints a note for metal from 2 times the distance up to the limit.

**Range of the table.** It was calculated for widths from 0.25 to 500 times the thickness, and for metal up to 20 skin depths thick. Up to 100 skin depths it follows the trend of the calculated values, and there it ends: a layer that is thicker at the highest frequency is meshed inside with skin layers, like a plane. For 35 µm copper on a board, this means calculated values up to 1.4 GHz, the trend up to 36 GHz, and widths up to 17 mm. A trace narrower than 0.25 times its thickness is taken turned by 90 degrees, which is the same trace. Metal wider than 500 times its thickness gets the values of the widest entry.

**Surface roughness and magnetic metals.** The table is for smooth, non-magnetic metal. The extra loss of rough copper on a board, or of a nickel plating, is not included.

**A fine mesh is still needed.** `'hybrid'` corrects the impedance, not the mesh. The cells must not be larger than the smallest gap or trace width, as for all models.

**Palace only.** The boundary condition needs Palace 0.18 or newer. For Elmer models, the script stops with an error.

## 6. What it costs

Run time and peak memory compared with the surface model of the same structure, at the same 2 µm mesh:

| structure | `'surface'` | `'hybrid'` | `'solve_inside'` | `'solve_inside_skin'` |
|---|---|---|---|---|
| spiral inductor | 0.4 min, 4.1 GB | 1.0x, 1.0x | 1.3x, 1.2x | 3.6x, 2.4x |
| transformer | 0.7 min, 3.3 GB | 1.4x, 1.1x | 1.6x, 1.2x | 3.9x, 2.2x |
| 2:1 balun | 1.4 min, 7.4 GB | 1.3x, 1.2x | 1.8x, 1.4x | 3.5x, 2.2x |
| D-band balun | 0.3 min, 2.9 GB | 1.4x, 1.2x | 1.6x, 1.3x | 4.2x, 2.4x |
| MIM-loaded balun | 2.3 min, 8.2 GB | 0.7x, 1.1x | 0.9x, 1.3x | 1.2x, 1.8x |
| L6n2 | 2.9 min, 12.6 GB | 0.9x, 1.0x | 1.4x, 1.2x | (same model) |
| lines, 2-20 µm | 0.4-0.5 min, 2.9-3.1 GB | 0.9-1.3x, 1.0x | 1.1x, 1.0-1.1x | 1.6-2.0x, 1.3-1.5x |

`'hybrid'` has about as many unknowns as `'surface'`, because only the thin layers get cells inside. It needs a few more solver iterations, which gives 1.0-1.4x the run time on most structures. On the MIM-loaded balun and L6n2 it was even faster than the surface model. For L6n2 that is partly chance: the frequency sweep needed 14 solves instead of 16 here, but 10 (1.9 minutes) and 27 (4.9 minutes) in two earlier runs of the same model. So take these factors as a rough guide.

These factors are for structures where the thick metal is traces. A thick layer that is meshed inside (point 3 in section 3: a plane, or metal beyond the table) gets the cells of `'solve_inside_skin'`, and the model costs accordingly. Example: the board filter `workflow/palace_pcb_lowpass.py`, copper on both sides of a board, has about 3 times the mesh cells of its surface model with `'hybrid'`. It was not run in this study.

`'solve_inside'` costs up to 1.8x, `'solve_inside_skin'` 1.2-4.2x the run time. Skin layers double the unknowns of a coil model, because they add thin cells along all faces of the thick metals:

![Mesh of the transformer with 'solve_inside_skin' at a 2 µm mesh, cross-section through the TopMetal2 (top) and TopMetal1 (bottom) traces](results/plots/mesh_skin.png)

A coarser mesh can pay back the cost, but only where traces and gaps are wide enough. The spiral inductor (5 µm gaps) with skin layers at 5 µm was 5 % low in Q, at 1.3x the run time of the surface model at 2 µm. The MIM balun with skin layers at 3 µm was within 0.08 dB, at 0.9x. Where traces are 2 µm apart, the mesh must stay at 2 µm for every conductor model.

## 7. Do I have to repeat older simulations?

Mostly not. `'surface'` is the default of gds2palace, and the usual way to model good conductors in a 3D EM solver: HFSS, too, uses an impedance boundary unless Solve Inside is switched on.

- **Inductance, coupling, self-resonance, match, amplitude and phase balance** are fine. All models agree within about 1 % in L and k.
- **Insertion loss** of the baluns here is off by 0.02-0.16 dB. That matters where every tenth of a dB counts, e.g. at an LNA input or a PA output.
- **Coil Q** from the surface model is an optimistic value, not a design value. Repeat the simulation with `'hybrid'` where Q sets a design decision, e.g. the phase noise of a VCO.

## How the study was run

Six SG13G2 structures from earlier studies, straight lines, and the made-up cases, each with its most accurate model as the reference:

| structure | what we look at | reference |
|---|---|---|
| spiral inductor, 4 turns, 0-50 GHz | peak Q, L, R at 1 GHz | `'solve_inside_skin'` at 1 µm |
| transformer, 30 GHz | Q, L and k at 30 GHz, peak Q | `'solve_inside_skin'` at 1 µm |
| 2:1 balun, 1-50 GHz | peak Q, L, k, peak \|Sdd21\| | `'solve_inside_skin'` at 1 µm |
| D-band balun, 140-170 GHz | insertion loss, match, balance | `'solve_inside_skin'` at 1 µm |
| MIM-loaded balun, 17-22 GHz | insertion loss, match | `'solve_inside_skin'` at 1 µm |
| L6n2 inductor | L, peak Q, SRF | the measurement |
| straight TopMetal2 lines, 2-20 µm wide | line resistance R', attenuation in dB/mm | 2D calculation of R' (`lines/peec2d.py`), filled metals at 0.25 µm for the attenuation |
| made-up cases | R, L, peak Q of the coils | `'solve_inside_skin'` at 1 µm |

**Models.** The structures and their setups, including the size of the simulation box, are those of the [mesh convergence studies](../mesh_convergence/README.md) and of the L6n2 v5 study. Only the conductor model and, for a few runs, the mesh size change. All runs except the references use a 2 µm mesh (`refined_cellsize`).

**Solver.** All runs, references included, used Palace 0.20.0 on the same machine (hpz2, AMD Ryzen AI Max+ 395) with 16 MPI processes, one run at a time. So their run times can be compared. The `'hybrid'` models and the made-up cases come from gds2palace 0.18.0, the other models from 0.10.6 and 0.10.7. The version made no difference to the results where we checked it. The `'hybrid'` models were built and run once more with the released code of 0.18.0, after a correction of the width search: no result changed by more than the last digit shown.

**Palace 0.18.** `'hybrid'` needs the `RationalImpedance` boundary, which Palace has from 0.18.0. As a check, the 500 pH coil of `workflow/inductor_500pH_2port.py` was run with `'hybrid'` and with `'surface'` on Palace 0.18.0 and 0.20.0. The two versions differ a little, in the same way for both models (Q at 40 GHz 2.8 % and 3.2 % lower with 0.18.0), so this is not from the new boundary. `'hybrid'` lowers the Q of the surface model at 40 GHz by 15 % in both versions.

**De-embedding.** The inductor, the transformer, the D-band balun and the 2:1 balun are port de-embedded before the comparison (as `combine_extend_snp.py` does), references included. The MIM balun is compared without de-embedding, as in its mesh study.

**Box size and Palace version.** An earlier version of this report used Palace 0.18 and smaller boxes. With Palace 0.19, a boundary only 20 µm from the spiral inductor gave about 5 % more peak Q on the same mesh. The reason is a change of the second-order absorbing boundary, not of the conductor loss: with a first-order boundary or a PEC box, both versions give identical results, and with the boundary 350 µm or more from the coil they differ by less than 1 %. The coils now use larger boxes. The comparison of the conductor models is not affected, because all runs of a structure use the same box and the same Palace version. Palace 0.20 gives the same accuracy figures as 0.19.

These results come from a limited number of structures. Other layouts can show other numbers.

## Files

| file | content |
|---|---|
| `make_variants.py` | writes the model scripts of the coil and balun structures and of L6n2 from their base scripts |
| `inductor/`, `transformer/`, `balun2x1/`, `dband_balun/`, `mim_balun/`, `l6n2/` | model scripts, one per conductor model (`python <script> nogui`) |
| `lines/make_line_models.py`, `lines/peec2d.py`, `lines/reference/` | straight line models, the 2D reference calculation, and the reference runs (filled 0.25 µm, ideal conductors) |
| `lines/make_impedance_table.py`, `lines/fem2d.py` | the 2D calculation behind the impedance table of `'hybrid'` |
| `synthetic/make_synthetic_models.py` | the made-up cases, port walls included |
| `build_models.py`, `remote_runs.py` | build all models; upload, run (one at a time, 16 processes) and collect on the simulation machine |
| `study_data.py`, `analyze.py`, `analyze_lines.py`, `analyze_l6n2.py`, `analyze_synthetic.py` | accuracy against the references and cost; [`results/tables.md`](results/tables.md) has all numbers |
| `plots.py`, `results/sketch_conductor_models.py` | the figures and the sketches of this page |
| `results/` | results of every run (`port-S.csv`, `palace.json`, `config.json`, `port_information.json`, and `cost.json`: unknowns, run time, memory and solver iterations from Palace's log), tables and plots |
