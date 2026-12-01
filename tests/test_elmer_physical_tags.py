"""Elmer models number their gmsh physical groups per dimension: volumes 1, 2, 3, ... and surfaces 1, 2, 3, ...

ElmerGrid keeps the name of a physical group only below a fixed tag number (volumes 1000, surfaces 4000: MAXBODIES and
MAXBCS in its egtypes.h) and ignores the others with "Index ... too high". With gmsh's automatic tags, which count
surfaces and volumes together, a thermal model with unmerged vias had about 3400 surface groups, so its dielectrics
and heat sources got volume tags above 3400: their names were lost, and case.sif, which finds bodies by name, lost
their materials and heat (2026-12-01, an npn13G2 cascode with merge_polygon_size 0). The test reads the physical
names of the written .msh file, as ElmerGrid does. A small resistor model, meshed in a few seconds.

    python -m pytest tests/test_elmer_physical_tags.py
"""
import glob
import os

import gmsh

from gds2palace import simulation_setup
from test_thermal_interior_faces import settings_for


def physical_names(msh):
    """[(dim, tag, name)] of the $PhysicalNames section of a gmsh 2.2 file."""
    with open(msh, encoding="utf-8", errors="replace") as f:
        lines = iter(f)
        for line in lines:
            if line.startswith("$PhysicalNames"):
                count = int(next(lines))
                return [(int(d), int(t), n.strip().strip('"'))
                        for d, t, n in (next(lines).split(None, 2) for _ in range(count))]
    return []


def test_volumes_and_surfaces_numbered_separately_from_one(tmp_path):
    settings = settings_for(tmp_path)
    settings["preview_only"] = False
    try:
        simulation_setup.create_elmer_thermal(settings)
    finally:
        if gmsh.isInitialized():
            gmsh.finalize()
    msh = glob.glob(os.path.join(settings["sim_path"], "*.msh"))
    assert len(msh) == 1, msh
    names = physical_names(msh[0])
    volumes = sorted(tag for dim, tag, _ in names if dim == 3)
    surfaces = sorted(tag for dim, tag, _ in names if dim == 2)
    assert volumes == list(range(1, len(volumes) + 1)), volumes
    assert surfaces == list(range(1, len(surfaces) + 1)), surfaces
    volume_names = {name for dim, _, name in names if dim == 3}
    assert "source_202" in volume_names and "Substrate" in volume_names, volume_names
