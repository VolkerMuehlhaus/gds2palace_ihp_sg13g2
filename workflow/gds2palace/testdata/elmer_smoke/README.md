# Elmer smoke test models

Two ready-made gds2palace models for `python -m gds2palace.scripts.check_elmer`, the smoke test of an
Elmer FEM installation. Both use the layout of the Palace smoke test, a 120 µm line on TopMetal2 over
a Metal1 ground, with the IHP SG13G2 stackup with a 25 µm chip and 40 µm of air, and a coarse mesh.

- `thermal/`: written by `create_elmer_thermal()`. 10 mW heat source in the TopMetal2 line, the chip
  backside at 300 K. Solves in under a second.
- `em/`: written by `create_elmer()`. The thru line with via ports at both ends, two frequencies (1 and
  60 GHz), FEM order 2, direct solver MUMPS. Solves in a few seconds.

Each folder holds the sif files, `ELMERSOLVER_STARTINFO` and the gmsh mesh; check_elmer converts the
mesh with ElmerGrid and solves with ElmerSolver. The expected results are the `expected_*` files
(Elmer's own output files, renamed), and `expected.json` names the Elmer version that wrote them
(26.2) and the heat source power. They come from a self-built Windows Elmer 26.2 with MUMPS; the
Ubuntu package of Elmer 26.2 gave the same results to 1e-7 dB. Another Elmer version may differ,
which check_elmer reports as a version effect, not as a failure. The public Windows download of
Elmer has no MUMPS: with it, the thermal part passes and the EM part fails with that message.

The models are built by `tests/golden/elmer/make_models.py` in the gds2palace repository
(`--store` also solves them and stores the results).
