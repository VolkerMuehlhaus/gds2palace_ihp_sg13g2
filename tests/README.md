# Tests

```
python -m pytest tests                  # everything without meshing the examples, about 1.5 min
python -m pytest tests -m examples      # the model files of the examples, with meshing, about 5 min
python -m pytest tests -m palace        # solves the stored reference meshes with the installed Palace, 1 to 3 min
python -m pytest tests -m elmer         # the Elmer smoke test (check_elmer) with the installed Elmer, seconds
```

Needs `pytest` and `scikit-rf` in addition to gds2palace. The first two run no Palace and open no gmsh
window; they run on GitHub for every push and pull request (`.github/workflows/tests.yml`). The third
needs `run_palace` on PATH and is skipped without it; it is the maintainer's check of a Palace
installation or a new Palace version, see "The Palace tests" below. The fourth needs Elmer (`ELMER_HOME`
or PATH) and is skipped without it.

## What is tested

| File | Subject |
|---|---|
| `test_gds_reader.py`, `test_reader_fixtures.py` | Polygon repair of the GDS reader, on layouts with awkward hole encodings |
| `test_examples_reader.py` | GDS reader on the shipped examples |
| `test_examples_geometry.py` | gmsh model of the shipped examples, without meshing |
| `test_examples_model.py` | Model files of the shipped examples, with meshing (marker `examples`) |
| `test_port_walls.py`, `test_deembedding.py` | Port walls and calibrated de-embedding |
| `test_hybrid_conductor.py` | Conductor model `'hybrid'`: impedance by width and thickness (DC resistance, flat metal, passive), local width of a layout, which layers are meshed inside, the boundaries in the model files, the calibration lines of port walls |
| `test_tube_port.py` | Via port shapes: line gives a sheet, shape with area gives a tube port; tube ports are not de-embedded |
| `test_low_frequency_point.py` | The frequency that replaces fstart = 0: 10 MHz, higher for a very fine mesh |
| `test_dc_point.py` | The `_dc` file of `combine_extend_snp.py`: a 0 Hz point in front of the unchanged simulated data |
| `test_via_merge_ring.py` | Via array merging keeps a ring of vias around an opening (a guard ring) whole |
| `test_derived_vias.py` | Vias on derived layers (on a plate, and the rest): merged per plate, fill factors, all datatypes of an operand, the note about datatypes not read |
| `test_stored_fill_factor.py` | Via fill factor stored on vias merged before reading (gds_prepare_for_EM 1.10.0 and newer): read, used without merging, weighted when merged again at run time |
| `test_stacked_edges.py` | Elmer thermal: finding conductor edges of several layers on one line (axis-parallel, 45° and any angle, with rounded end points), which get a finer mesh |
| `test_mesh_repair.py` | Repairs of the 3D mesh (`util_mesh_repair.py`): a surface node that lies exactly on a triangle edge is moved into the triangle, and the saved 1D and 2D mesh is restored unchanged for a further 3D attempt |
| `test_stackup_reader.py` | Stackup reader edge cases: sheets by numeric Zmin/Zmax, negative Substrate Offset, sorted table points, unique layer names |
| `test_elmer_loss_tangent.py` | Loss tangent of dielectrics, of the stack and drawn: Elmer EM models write it as imaginary permittivity, Palace models as `LossTan`, both without the conductivity of the material |
| `test_elmer_order.py` | Elmer EM models: FEM order 3 runs as order 2, with a warning |
| `test_palace_runs.py` | Stored reference meshes solved with the installed Palace, compared with stored results (marker `palace`) |
| `test_shared_outlines.py` | Conformal passivation: TopMetal2 and the oxide made around it keep the same outline, without gaps and overlaps, also with holes and slanted edges; shapes that only touch themselves are repaired |
| `test_package_data.py` | Files that ship in the wheel: AGENTS.md, the smoke test models |
| `test_elmer_smoke.py` | The Elmer smoke test `check_elmer`: its result readers on the stored results, finding Elmer, the message without Elmer; with marker `elmer` the whole check with the installed Elmer. The models are built by `tests/golden/elmer/make_models.py` (`--store` solves them and stores the results) |
| `test_sibling_copies.py` | Files copied by hand between the sibling repositories (stackup reader, Stackup Editor, run scripts, bundled stackups, PDF build) have not drifted apart, and the functions that the GDS readers of gds2palace and gds2openEMS share still have the same code. Intended differences are recorded in `tests/sibling_copies/`; `UPDATE_SIBLING_COPIES=1` rewrites them. Skipped when the sibling repositories are not next to this one |

## The example tests

The examples are run as they are. `example_runner.py` executes a model script with `read_gds()` and
`create_palace()` (or `create_elmer...()`) recorded, the output in a temporary folder and no gmsh
window. A script may build several models; each is checked.

`examples.toml` lists the scripts and what is checked for each:

- all scripts in `workflow/`. One that is not listed fails a test, so a new example cannot be left out.
- from `more_examples/`, one script per distinct structure or feature: several models from one
  script, conformal passivation, transistor ports to a reference sheet, resistors from derived layers,
  conductors solved inside (with and without skin layers), via fill factor, SG13CMOS5L, MIM balun,
  transformer, Elmer thermal. The other mesh, order and conductor model variants of the same layouts
  are left out, and so are the study drivers and the synthesis scripts; `examples.toml` says which.

Three levels, each against its own reference:

1. **Reader** (`reader`). Every layer that `read_gds()` returns must be the shape drawn in the GDSII
   file. The reference is computed in the test from the file. Merged via arrays must cover the drawn
   vias. Differences thinner than 2 nm are rounding and are ignored.
2. **Geometry** (`geometry`). The model is built up to the gmsh geometry. Every layer must be in the
   model with the size that follows from layout and stackup: conductor surface = 2 x area +
   perimeter x thickness, via volume = area x thickness, sheet area, bounding box, port area. The
   number of separate conductor nets in the model must be that of the drawn layout.
3. **Model files** (`model`). The model is meshed. The files must be there, every attribute in
   `config.json` must exist in the mesh with elements, every volume must have a material, and the ports
   must be those of the script. `config.json`, the mesh groups and `port_information.json` are compared
   with `tests/golden/`; the number of tetrahedra may differ by 25 %.

Levels 1 and 2 need no stored results: they fail when the model is wrong. Level 3 fails when the model
files change. If the change is intended, update the stored files and commit them; the diff shows what
changed:

```
UPDATE_GOLDEN=1 python -m pytest tests -m examples
```

## The Palace tests

`tests/golden/palace/` holds small reference models, each a folder with `config.json`, a coarse
`.msh`, `port_information.json` and `port-S.csv`, the expected result. The meshes are stored, not
regenerated, so a difference comes from Palace and not from gmsh. `test_palace_runs.py` solves each
model through `run_palace` and compares with the stored result, within 5e-3 dB and 0.05 degrees (the
tolerances of `check_palace`). Two builds of the same Palace version agree to about 1e-6, and Palace
0.19.0 against 0.20.0 differed by about 1e-3 dB on these models; the tolerance leaves room for such
version differences in the direct solvers. The test prints the largest differences. When a new Palace version
is accepted, store its results:

```
UPDATE_GOLDEN=1 python -m pytest tests -m palace
```

`make_models.py` in that folder rebuilds the models from the example layouts with gds2palace; needed
only when the config schema that gds2palace writes changes. The README there records the Palace
version of the stored results. The `smoke_line` model also ships in the package as
`gds2palace/testdata/palace_smoke`, for `python -m gds2palace.scripts.check_palace`, the smoke test of
a Palace installation (`scripts/README.md`).

## Fixtures in `tests/data`

- `dipole_port_sg13_forPalace_em.gds`, `dipole_model.py`: a slot antenna as exported by KLayout. Its
  ground plane has a strip that reaches into each slot. gds2palace before 0.10.3 lost one of them.
- `keyholes_klayout.gds`, `keyholes_gdspy.gds`, `keyholes.json`: nine shapes with holes, written by
  KLayout and by gdspy. GDSII has no holes; a writer encodes one as a boundary with a slit, and the two
  place the slit differently. `make_keyhole_fixtures.py` writes them.
- `via_bridge.gds`, `via_bridge_model.py`: two lines with via rows within the merging distance.

## Tests of the tests

For each silent failure that was fixed, one test switches the fix off (or alters the data) and
requires the checks to fail: the lost strip (`test_checks_catch_the_lost_strip`), a via array merged
across two lines, a shape missing in the model (`test_examples_geometry.py`), and model files that
don't fit the script (`test_checks_catch_model_files_that_do_not_fit` in `test_examples_model.py`).

## Adding an example

Add the script to `examples.toml`. Start with all three levels, run
`UPDATE_GOLDEN=1 python -m pytest tests -m examples` once and commit the new file in `tests/golden/`.
Leave a level out only with a `note` that says why.
