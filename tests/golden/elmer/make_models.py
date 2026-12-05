"""Build the Elmer smoke test models (gds2palace/testdata/elmer_smoke) and store their expected results.

Two small models, so that each solves in seconds:

- em/: the thru line of the Palace smoke test (tests/golden/palace/make_models.py, smoke_line), written
  with create_elmer() for Elmer's EM solver, same mesh settings and frequencies;
- thermal/: the same layout with create_elmer_thermal(): 10 mW in the TopMetal2 line, the chip backside
  at 300 K.

The gmsh meshes are stored, not regenerated, so check_elmer isolates Elmer from gmsh; check_elmer runs
ElmerGrid and ElmerSolver on them. Rebuild when the sif files that gds2palace writes change:

    python tests/golden/elmer/make_models.py            # model files only
    python tests/golden/elmer/make_models.py --store    # also solve with the installed Elmer and store the results

--store needs ElmerGrid and ElmerSolver (ELMER_HOME or PATH) with MUMPS. It writes expected_* files and
expected.json with the Elmer version.
"""
import datetime
import platform
import json
import os
import shutil
import sys
import tempfile

import gdstk

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "palace"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import make_models as palace_models  # noqa: E402  (tests/golden/palace)
from gds2palace import gds_reader, simulation_setup, stackup_reader  # noqa: E402

TARGET = os.path.join(REPO, "workflow", "gds2palace", "testdata", "elmer_smoke")
POWER_W = 0.01
FIXED_K = 300.0
SMOKE = palace_models.MODELS["smoke_line"]
VARIABLES = SMOKE["variables"]                     # 25 um chip, 40 um air
KEEP = {"em": (".sif", ".dat", ".msh", ".json", "ELMERSOLVER_STARTINFO"),
        "thermal": (".sif", ".msh", "ELMERSOLVER_STARTINFO")}


def read(gds_path, extra_layers):
    materials, dielectrics, metals = stackup_reader.read_substrate(palace_models.STACKUP, variable_overrides=VARIABLES)
    layernumbers = metals.getlayernumbers()
    layernumbers.extend(extra_layers)
    polygons = gds_reader.read_gds(gds_path, layernumbers, purposelist=[0], metals_list=metals, merge_polygon_size=0,
                                   gds_boundary_layers=dielectrics.get_boundary_layers())
    return dict(materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                layernumbers=layernumbers, allpolygons=polygons)


def build_em(sim_path):
    gds = palace_models.make_smoke_gds(os.path.join(sim_path, "smoke_line.gds"))
    ports = simulation_setup.all_simulation_ports()
    for p in SMOKE["ports"]:
        ports.add_port(p)
    settings = dict(unit=1e-6, margin=SMOKE["margin"], fpoint=SMOKE["fpoints"], refined_cellsize=SMOKE["refined_cellsize"],
                    cells_per_wavelength=10, meshsize_max=SMOKE["meshsize_max"], order=2, no_gui=True,
                    simulation_ports=ports, sim_path=sim_path, model_basename="smoke_line", **read(gds, ports.portlayers))
    simulation_setup.create_elmer(ports.all_active_excitations(), settings)


def build_thermal(sim_path):
    gds = palace_models.make_smoke_gds(os.path.join(sim_path, "smoke_heat.gds"))
    lib = gdstk.read_gds(gds)
    cell = lib.top_level()[0]
    cell.add(gdstk.rectangle((0, -5), (120, 5), layer=203))          # heat source: the TopMetal2 line
    cell.add(gdstk.rectangle((-40, -30), (160, 30), layer=204))      # fixed temperature: the chip backside
    lib.write_gds(gds)
    thermal = simulation_setup.all_thermal_objects()
    thermal.add_heatsource(simulation_setup.heatsource(power=POWER_W, source_layernum=203, target_layername="TopMetal2"))
    thermal.add_consttemp(simulation_setup.constanttemp(temp=FIXED_K, source_layernum=204, target_layername="BACKSIDEGND"))
    settings = dict(unit=1e-6, margin=20, refined_cellsize=10, meshsize_max=50, elmer_thermal=True, no_gui=True,
                    thermal_objects=thermal, sim_path=sim_path, model_basename="smoke_heat",
                    **read(gds, thermal.layers))
    simulation_setup.create_elmer_thermal(settings)


def copy_kept(src, dst, keep):
    os.makedirs(dst, exist_ok=True)
    for name in sorted(os.listdir(src)):
        if os.path.isfile(os.path.join(src, name)) and name.endswith(keep):
            shutil.copy(os.path.join(src, name), dst)


def store():
    import check_elmer
    solver, grid = check_elmer.find_elmer_program("ElmerSolver"), check_elmer.find_elmer_program("ElmerGrid")
    if solver is None or grid is None:
        sys.exit("ElmerSolver or ElmerGrid not found (ELMER_HOME or PATH)")
    work = tempfile.mkdtemp(prefix="elmer_store_")
    results = {"thermal": ["thermal_results.dat", "thermal_heatflow.dat"],
               "em": [os.path.join("mesh", "scalar_results")]}
    version = None
    for part, files in results.items():
        workdir = os.path.join(work, part)
        check_elmer.copy_model(os.path.join(TARGET, part), workdir)
        assert check_elmer.convert_mesh(grid, workdir, 1, 600), f"ElmerGrid failed on {part}"
        code, seconds, text = check_elmer.solve(solver, workdir, 1, None, 600)
        assert code == 0, f"ElmerSolver failed on {part}:\n{text[-2000:]}"
        for rel in files:
            name = "expected_" + os.path.basename(rel)
            shutil.copy(os.path.join(workdir, rel), os.path.join(TARGET, part, name))
            shutil.copy(os.path.join(workdir, rel + ".names"), os.path.join(TARGET, part, name + ".names"))
        version = check_elmer.elmer_version(os.path.join(workdir, files[0] + ".names"))
        print(f"[make_models] {part}: solved in {seconds:.1f} s with Elmer {version}")
    expected = {
        "elmer_version": version,
        "elmer_build": f"{platform.system()} build, one process",   # say if it is self-built
        "date": datetime.date.today().isoformat(),
        "thermal": {"power_w": POWER_W, "fixed_temperature_k": FIXED_K},
        "note": "expected_* were written by this Elmer version. The Ubuntu package of Elmer 26.2 (in WSL) gave the "
                "same results to 1e-7 dB as a self-built Windows Elmer 26.2; other versions are not measured.",
    }
    with open(os.path.join(TARGET, "expected.json"), "w", newline="\n") as f:
        json.dump(expected, f, indent=2)
        f.write("\n")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    build = tempfile.mkdtemp(prefix="elmer_build_")
    for part, builder in (("em", build_em), ("thermal", build_thermal)):
        sim_path = os.path.join(build, part)
        os.makedirs(sim_path)
        builder(sim_path)
        copy_kept(sim_path, os.path.join(TARGET, part), KEEP[part])
        print(f"[make_models] {part}: {sorted(os.listdir(os.path.join(TARGET, part)))}")
    shutil.rmtree(build, ignore_errors=True)
    if "--store" in sys.argv:
        store()
