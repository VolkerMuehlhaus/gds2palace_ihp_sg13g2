# Palace smoke test model

A ready-made gds2palace model for `python -m gds2palace.scripts.check_palace`, the smoke test of a
Palace installation: a 120 µm thru line on TopMetal2 over a Metal1 ground with via ports at both
ends, IHP SG13G2 stackup with a 25 µm chip and 40 µm of air, two frequencies (1 and 60 GHz), coarse
mesh. It solves in about 10 s on one core.

Files: `config.json` and `smoke_line.msh` (the Palace input), `port_information.json` (for the
Touchstone conversion), `smoke_line.gds` (the layout, written by code), `port-S.csv`, the expected
result, and `expected.json`, which names the Palace version that wrote it (v0.20.0). Another Palace
version may differ: 0.19.0 by less than 1e-3 dB, 0.18.1 by 0.1 dB in |S11|; check_palace reports
that as a version effect, not as a failure.

The model is built by `tests/golden/palace/make_models.py` in the gds2palace repository, where the
same model is also one of the reference models of the `palace` tests. See the README there.
