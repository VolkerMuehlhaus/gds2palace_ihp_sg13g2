# Reference models for the Palace tests

Small ready-made Palace models, each in its own folder:

| Folder | What it is | Mesh | Frequencies |
|---|---|---|---|
| `smoke_line` | A 120 µm thru line on TopMetal2 over a Metal1 ground, via ports at both ends. The layout is written by code (`smoke_line.gds`), the chip is 25 µm thick and the air 40 µm, so that it solves in seconds. This model also ships in the package as `gds2palace/testdata/palace_smoke` for the smoke test `python -m gds2palace.scripts.check_palace`. | 0.16 MB | 1, 60 GHz |
| `inductor_L2n0` | The example inductor `workflow/L_2n0_twoport.gds`: merged via arrays, ports to the substrate ground sheet. | 0.74 MB | 1, 20, 60 GHz |
| `capacitor_rfcmim` | The example MIM capacitor `workflow/rfcmim_30x15x10_full.gds`: thin dielectric, via arrays. | 0.41 MB | 1, 20, 60 GHz |

Each folder holds `config.json`, the mesh `<model>.msh`, `port_information.json`, `port-S.csv`, the
expected result, and `expected.json`, which names the Palace version that wrote it. `tests/test_palace_runs.py` (marker `palace`) solves each model through
`run_palace` and compares with `port-S.csv`. The meshes are stored, not regenerated, so a difference
comes from Palace and not from gmsh.

## Expected results

`port-S.csv` in each folder was written by **Palace v0.20.0** (`palace_0200_x86_64_v3.sif`, see
`doc/building-palace-apptainer.md`), 2 MPI ranks, on 2026-12-04. Store the results of another
Palace version with

```
UPDATE_GOLDEN=1 python -m pytest tests -m palace
```

and update this line and `expected.json`.

Measured on 2026-12-04 (AMD Ryzen 9 workstation): all three models with Palace 0.20.0 on 16 ranks
in 19 s; with the palace-solver 0.19.0 wheel on 4 ranks in 82 s. Differences from the stored 0.20.0
values: Palace 0.19.0 up to 6e-4 dB and 0.011 degrees (capacitor), Palace 0.18.1 up to 0.09 dB in
|S11| and 2.4 degrees (smoke line): a real change between 0.18 and 0.19, well outside the tolerance.
Two builds of 0.19.0 (Spack image and pip wheel) agree exactly.

## Rebuilding the models

```
python tests/golden/palace/make_models.py [output_dir] [model ...]
```

builds the models with gds2palace (gmsh meshing, no window) from the latest IHP stackup
`SG13G2_FEM_200um.xml`, with coarse mesh settings and discrete frequency points only (no adaptive
sweep). Needed only when the config schema that gds2palace writes changes. Copy the files from the
output folder here and into `workflow/gds2palace/testdata/palace_smoke` (the smoke model), then store
new expected results. A rebuilt mesh differs from the stored one whenever gmsh changed, so the
expected results must be stored again after a rebuild.
