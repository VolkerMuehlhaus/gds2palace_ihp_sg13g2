# Accurate modelling of MIM capacitors

It all began with an attempt to unify the stackups for gds2palace (FEM) and gds2openEMS (FDTD). The stackup for FDTD had a workaround in the MIM dielectric to avoid creating the very thin dielectric, because that would result in a small FDTD timestep that would slow down simulation a lot. On the other hand, the original FDTD stackup didn't mesh properly in the FEM workflow, so we had to keep two separate stackups for the same technology. Now the idea was to create a unified stackup that combines everything and works for both flows. This investigation started to check the difference in resulting MIM capacitance due to artificial extra thickness in the MIM dielectric (as used/required for FDTD) due to fringing field. But it turned out that there is more ...

**The short version:**

1. The thicker dielectric is mostly harmless. It changes the capacitance by about half a percent for a capacitor of normal size, and by about 3 % for a very small one.
2. The real surprise was the loss. With gds2palace's default conductor model, the series resistance of the MIM capacitor was about 370 % too high at 5 GHz: 1.49 Ω instead of 0.31 Ω with the most accurate model. So the simulated capacitor had almost five times the loss it should have. The cause is the thin MIM plate, not the dielectric.
3. Merging the via array, the next suspect, is harmless too. It changes the series resistance by about 1 %.
4. With the modified FDTD stackup, openEMS and Palace give the same capacitance and the same loss. openEMS needs a fine mesh at the plate edge and a good end criterion for this.

## The test case

Our main test case is the RF MIM capacitor `cap_rfcmim` from the IHP SG13G2 PDK, 30 × 15 µm, about 0.7 pF. The ports and the feed lines are removed by calibration, so all results are for the capacitor alone. How that works is described in [`calibrated_boxwall_ports`](../calibrated_boxwall_ports), which uses the same layout.

![Layout of the MIM capacitor with ports and reference planes](../calibrated_boxwall_ports/layout_and_ports.png)

The capacitor is the area between Metal5 and a thin extra metal, the MIM plate. Many small vias (Vmim) connect this plate to TopMetal1 above. The two stackups describe this region differently, and both are simplified:

![Cross section of the MIM capacitor: real process and both stackups](two_stackups.png)

- **In the real process**, the dielectric is 40 nm thick. With the specified 1.5 fF/µm², its permittivity must be about 6.8, higher than that of the oxide around it.
- **The FEM stackup** uses the normal oxide (SiO2) between the plates instead. Then no extra material is needed there, which keeps the model and the mesh simple and efficient. To get the same capacitance per area, the oxide must be thinner than the real dielectric: 24 nm. The MIM plate is a thin metal, as in reality.
- **The FDTD stackup** goes the other way: the dielectric is thicker than in reality, 100 nm, with a higher permittivity, again for the same capacitance per area. We modified it so that it can be meshed in the FEM workflow: the MIM plate is now a resistive sheet on top of the dielectric, with the vias as a separate layer.

We simulated both in Palace first. This way, only the stackup differs and not the solver. The openEMS simulation comes at the end.

## Effect 1: Fringing field at the plate edge

**The question:** Below the plate, both dielectrics have the same capacitance per area. But at the edge of the plate, the field bulges out to the side. With a thicker dielectric, we expected more of this fringing field, and so more capacitance.

**The answer:** It is the other way round, and for this capacitor the effect is tiny. The FDTD stackup with the thicker dielectric has about 0.5 % less capacitance than the FEM stackup.

![Calculated field lines at the edge of the MIM plate](fringing_field.png)

*Calculated field lines at the plate edge, true to scale. Each line stands for the same charge. Red lines end on Metal5 outside the plate: this is the fringing field.*

**Why is it less?** The picture shows two reasons, and each is responsible for about half of the difference:

- **The distance is larger.** The high permittivity exists only below the plate. Next to the plate there is normal oxide in both stackups, and the field has a longer way through it when the plate sits higher.
- **The side wall is missing.** The real plate has a thickness, and field lines also start from its side wall. A sheet has no side wall.

**And the real capacitor?** We did the same field calculation for the real 40 nm dielectric. Its fringing capacitance lies between the two stackups, closer to the FEM stackup. For both, the difference in fringing is less than 0.5 % of the total capacitance.

### A very small capacitor

The fringing field lives at the edge, so it should matter more for a small capacitor, which has a lot of edge and little area. To check this, we also simulated a MIM capacitor of only 2.3 × 2.3 µm, with a single via. For this one, we also built the real 40 nm dielectric in Palace.

![Cross section of both capacitors with their fringing field, and their capacitance compared with the real dielectric thickness](two_capacitors.png)

*Left: every edge has the same fringing field, but the small plate has much less area below it. Right: the zero line is the capacitor with the real dielectric thickness, the grey area is the process tolerance of the MIM capacitance. The small capacitor was simulated in Palace, the values for the large one are from the field calculation.*

The effects are the same as before, only larger, because the edge now has a much larger share. The FEM stackup stays close to the real capacitor. The FDTD stackup loses some fringing field.

All of this is small compared with the process tolerance of ±10 %. So the original worry is settled. Both simplified dielectrics are good models, and only for very small capacitors, where a few percent count, the FEM stackup is the better one.

> **Side finding: the mesh.** The very thin dielectric in the FEM stackup needs a finer mesh at the plate edge than the thick one. With a normal mesh, its capacitance came out about 1 % too high for both capacitors. If that matters, refine only this layer, e.g. `settings['refined_cellsize_override'] = [['MIM', 0.125]]`.

## Effect 2: Current through the thin plate

**The surprise:** The capacitance was fine, but the loss was not. We had used the default conductor model, `conductor_model = 'surface'`. With it, the FEM stackup gave a series resistance of 1.5 Ω, where the PDK model has 0.3 Ω. The same model with the FDTD stackup was much closer.

![Series resistance of the MIM capacitor in different models](series_resistance.png)

*All three Palace models use the FEM stackup. Blue is the resistance with filled metal, orange is what the hollow plate adds. The references are the PDK model and an older Sonnet simulation from the development of the rfcmim PDK model.*

**Why?** The surface model doesn't mesh the inside of a conductor. Every conductor is an empty shell, and its loss is calculated on the surface. This is fast, and for thick metals at RF it is a good idea, because the skin effect keeps the current near the surface anyway.

But in a MIM capacitor, the current must go *through* the plate: it arrives at the bottom face and leaves through the vias on the top face. In the real plate, this is a way of only 0.15 µm. In an empty shell, there is no way through. The current has to flow along the bottom face to the edge of the plate, around the edge, and back along the top face to the vias.

![Current path through the MIM plate in three models, with the resulting series resistance](current_path.png)

This detour would not hurt much in a thick metal. But the MIM plate is thin and made of a poor conductor: its sheet resistance is about 150 times that of Metal5. So the detour alone costs about 1 Ω.

**The proof:** We took the FEM stackup and changed only the plate from a thin metal to a resistive sheet. A sheet has no inside, so the current goes straight to the vias. The orange part of the resistance was gone. The thin dielectric was still there, so it has nothing to do with it.

The other way to cure it is to mesh the inside of the conductors, with `conductor_model = 'solve_inside'`. This agrees best with the references. It also removes the small error that is left with the sheet (green). That rest most likely comes from Metal5, where the current flows on one face only, see [`conductor_models`](../conductor_models).

**And the small capacitor?** It has the same problem, and the detour costs even more there: 9.5 Ω instead of 4.3 Ω at 10 GHz. Its single via sits in the middle of the plate, so the current must first flow out to the edge and then all the way back to the center.

**What does it mean for a circuit?** An extra 1 Ω is a lot for a capacitor. The Q factor at 5 GHz drops from more than 100 to less than 30. As a series capacitor in a 50 Ω line, that is only 0.1 dB more insertion loss, but in a resonator or a narrowband matching network it can be much more.

**What about earlier simulations with the surface model?** Capacitance and matching are still valid, and the self-resonance is only a few percent too low. A rerun makes sense where the loss of the MIM capacitor matters: the Q of a tank, the insertion loss of a matching network, or a noise figure. The error is always in the same direction here: the simulated capacitor is worse than the real one.

## Effect 3: Merged via arrays

**The next suspect:** The capacitor has more than 500 small Vmim vias. To save mesh cells, we merge them into one solid block. In reality, the vias fill only a quarter of that area, so the block conducts better than the real vias. Does this hide some loss?

![Vmim vias as drawn and merged into one block](merged_vias.png)

**The answer:** No, not here. With every via drawn, the series resistance goes up by about 1 %, and the capacitance doesn't change.

**Why so little?** The vias are short, there are many of them in parallel, and the current goes straight up. Even the real vias have only a small share of the total resistance. The capacitance doesn't change because the space around the vias has no field: the plate, the vias and TopMetal1 are all at the same potential.

Merging is worth it. With every via drawn, building and solving the model took about three times as long. The small error can be corrected at no cost with `settings['fill_factor_correction'] = True`, which scales the conductivity of the block to the real via area.

This is true for a via array that covers the whole plate. An array where the current enters from one side can behave differently.

## The key numbers from Palace

All simulated values in these two tables are Palace results, for both stackups. The openEMS results follow at the end, see [Back to the unified stackup](#back-to-the-unified-stackup).

**Large capacitor, 30 × 15 µm:**

| Palace model | C (fF) | R at 5.4 GHz (Ω) | Q at 5.4 GHz | R at 18 GHz (Ω) | Simulation time |
|---|---|---|---|---|---|
| FEM stackup, surface model | 691 | **1.49** | **28** | **1.62** | 1.8 min |
| FEM stackup, filled metal | 691 | 0.31 | 134 | 0.45 | 2.5 min |
| FEM stackup with the plate as a sheet, surface model | 692 | 0.41 | 104 | 0.54 | 1.9 min |
| FDTD stackup, surface model | 683 | 0.41 | 105 | 0.54 | 1.5 min |
| FDTD stackup, filled metal | 683 | 0.31 | 136 | 0.45 | 2.6 min |
| *Reference: PDK model* | *682* | *0.28* | *151* | *0.44* | |
| *Reference: Sonnet (2013)* | *682* | *0.27* | *161* | *0.39* | |

**Small capacitor, 2.3 × 2.3 µm:**

| Palace model | C (fF) | R at 10 GHz (Ω) | Q at 10 GHz | Simulation time |
|---|---|---|---|---|
| FEM stackup, surface model | 9.17 | **9.5** | **182** | 2.3 min |
| FEM stackup, filled metal | 9.17 | 4.3 | 400 | 2.8 min |
| FDTD stackup, filled metal | 8.76 | 4.0 | 456 | 2.8 min |
| real dielectric thickness, filled metal | 9.07 | 4.3 | 409 | 2.7 min |

The simulation time includes the calibration lines, but not building the mesh. Palace ran with 16 processes on a Linux server. The large capacitor has a normal mesh. With a finer mesh at the plate, the FEM stackup comes down to 686 fF, see the side finding above. The small one already has the finer mesh.

## What we learned

| Effect | How much here | Physical reason | What to do |
|---|---|---|---|
| Equivalent dielectric, thinner or thicker than the real one | 0.5 % or less in capacitance, 1 % to 3 % for a very small capacitor | slightly different fringing field at the plate edge | nothing, both are good models |
| Hollow MIM plate in the surface model | **about 370 % too much series resistance at 5 GHz** (1 Ω) | the current can't cross the plate and flows around its edge | `conductor_model = 'solve_inside'`, or the plate as a sheet |
| Merged via array | 1 % less series resistance | the block has more metal than the real vias | keep merging, set `fill_factor_correction = True` |
| Coarse mesh at the thin dielectric | about 1 % too much capacitance | the field at the plate edge is concentrated in a tiny region | refine the MIM layer only, if it matters |

Where the table doesn't say otherwise, the numbers are for the large capacitor. Other sizes have the same effects, but not the same numbers.

**For a MIM capacitor in gds2palace today, we recommend `SG13G2_FEM_200um.xml` with `conductor_model = 'solve_inside'`.** For both capacitors, it took less than a minute longer than the surface model.

## Back to the unified stackup

So can one stackup serve both flows? The part that we worried about, the thicker dielectric, is not a problem. The plate as a sheet is even an advantage: it gives realistic loss with the fast surface model.

**Does it also work in openEMS?** Yes. We simulated the large capacitor with the modified FDTD stackup in openEMS, with merged vias, and removed the ports by calibration as in Palace. Both solvers agree within 0.5 % for the capacitance, and at 5 GHz and 18 GHz they give nearly the same series resistance.

![openEMS compared with Palace: capacitance for different cell sizes, and series resistance over frequency](openems_result.png)

Two things matter to get this MIM accuracy from openEMS:

- **The cell size at the plate edge.** In openEMS, a metal edge can only sit on a mesh line. With coarse cells, the mesher can't place a line at every edge, so the simulated plate can be a bit larger or smaller than the drawn one. In addition, the cells at the edge add some capacitance outside the plate, and more if they are large. These two effects explain why the capacitance first jumps around instead of moving smoothly to its final value (black lines in the figure). With 0.25 µm cells, the plate has its drawn size, and the result is stable.
- **The end of the simulation.** openEMS sends a pulse into the model and stops when its energy has died away. If it stops too early, the series resistance shows a ripple over frequency. For the capacitance, stopping at −60 dB is enough. For the small loss of this capacitor, we needed −100 dB, and 19 minutes for the capacitor with its calibration lines. The better way is `settings['resonance_estimation'] = True`: gds2openEMS then calculates how the signal would continue, and stops openEMS when the result has converged. The ripple is gone, and it took only about 2 minutes. The series resistance stays within a few percent of the long simulation. Below about 4 GHz, the resistance is not reliable either way.

**Is this caused by our modified stackup?** No. With the original gds2openEMS stackup, the capacitance changes with the cell size in the same way, and with 0.25 µm cells it is the same within 0.1 %. The plate edge is at the same place in both stackups, and so are the edges of Metal5 and TopMetal1 close to it. These are the edges that compete for the mesh lines.

A separate report looks at MIM capacitors in openEMS in detail: [Accurate modelling of MIM capacitors in openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS/tree/main/more_examples/accurate_MIM_modelling).

**What is still in the way?** A sheet has no volume, and the MIM plate metal would be dropped when using such a stackup for thermal simulation. Not a big deal, though, because that is a very minor heat path. More relevant: Elmer EM models created by gds2palace don't support resistive sheets (yet). 

So this question stays open for now. Until it is answered, please keep using the stackup files that come with each workflow.

## Files

| File | Content |
|---|---|
| `rfcmim_surface_FEMstackup.py` | surface model, FEM stackup: the one with 1 Ω too much |
| `rfcmim_solveinside_FEMstackup.py` | filled metal, FEM stackup: the recommended model |
| `rfcmim_surface_FEMsheet.py` | surface model, only the MIM plate changed to a sheet |
| `rfcmim_surface_FDTDstackup.py`, `rfcmim_solveinside_FDTDstackup.py` | modified FDTD stackup, with both conductor models |
| `cmim_2u3_surface_FEMstackup.py`, `cmim_2u3_solveinside_FEMstackup.py`, `cmim_2u3_solveinside_FDTDstackup.py`, `cmim_2u3_solveinside_40nm.py` | the small capacitor |
| `openEMS/` | openEMS model of the large capacitor with its calibration lines (`rfcmim_openems.py`, with resonance estimation as an option), and the calibration (`calibrate.py`) |
| `SG13G2_FEM_200um.xml` | FEM stackup, a copy of the one that was current for this study |
| `SG13G2_FEM_200um_MIMsheet.xml` | FEM stackup with the MIM plate as a sheet, for Palace EM models only |
| `SG13G2_FDTD_modified.xml` | FDTD stackup, modified for this test |
| `SG13G2_MIM_40nm_check.xml` | FEM stackup with the real dielectric thickness, only for the check of the small capacitor |
| `rfcmim_boxwall.gds`, `cmim_2u3.gds` | layouts of the large and the small capacitor; the large one is the same as in `calibrated_boxwall_ports` |
| `results/` | S-parameters of all models, calibrated to the edge of the capacitor |

All stackups are copied into this folder, so that the results can be reproduced later, when the current stackup files have changed. For new designs, use the current files from [`XML_stackup/latest/IHP`](../../XML_stackup/latest/IHP).

To run a Palace model, start its script with Python and then `run_sim` in the new folder `palace_model/<model>_data` on Linux, see [`scripts/README.md`](../../scripts/README.md). Each model takes two to three minutes. We used gds2palace 0.16.0 and Palace 0.20.0, and for openEMS gds2openEMS 0.10.0 with a development version of openEMS that has the GPU engine. The small capacitor with the FDTD stackup (`cmim_2u3_solveinside_FDTDstackup.py`) needs gds2palace 0.17.0 or newer, because of a fix for vias close to a port wall.
