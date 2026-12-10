"""Coarse device heat sources (settings['device_heat_sources'] = 'coarse'): the swap of a device's heat shapes for
its footprint from the thermal map and its checks, thermal_sources.json, the temperature per heat source in case.sif,
and the results command (python -m gds2palace.util_thermal_devices <run folder>) on a stored run folder.

The layout tests/data/thermal_npn13G2_Nx4.gds is klayout_em_export's thermal export of an npn13G2 with Nx = 4 (1 mm
region); its thermal map is tests/data/thermalmap_footprints.json. The stored run folder
tests/data/thermal_run_npn13G2_Nx4 is that model, coarse at h = 2 um, 0.01 mW per emitter, solved with Elmer 26.2.

Marker `elmer` (excluded by default, `python -m pytest tests -m elmer`): builds and solves that model with the
installed Elmer and compares with the stored run: the guard for the mesh factor of the device data. Run it before a
release that touched the meshing around heat sources (THERMAL_MESH_GROWTH, the source refinement); when it fails, the
device data need a refit (thermal_data/ihp_sg13.json, see AGENTS.md).
"""

import csv
import json
import os
import shutil
import subprocess
import types

import pytest

from gds2palace import stackup_reader, gds_reader, simulation_setup, utilities, util_thermal_devices

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
GDS = os.path.join(DATA, "thermal_npn13G2_Nx4.gds")
GDS_OLD = os.path.join(DATA, "thermal_npn13G2_Nx4_gds322.gds")     # the same with the emitter windows on GDS 322
MAP = os.path.join(DATA, "thermalmap_footprints.json")
RUN = os.path.join(DATA, "thermal_run_npn13G2_Nx4")
FOOTPRINT = [-2.45, -2.43, 8.0, 2.88]      # the TRANS rectangle of the npn13G2 Nx = 4, from the map
POWER = 4e-5                               # 0.01 mW per emitter, the reference of the device data


@pytest.fixture(scope="module")
def stackup():
    return stackup_reader.read_substrate(utilities.get_stackup_path("SG13G2_FEM_200um.xml"),
                                         variable_overrides={"total_thickness": 750})


@pytest.fixture(scope="module")
def old_stackup(tmp_path_factory):
    """The stackup of gds2palace 0.13.2 to 0.13.x: with EMITTER_CONTACT (GDS 322), a copy of Cont for the emitter
    windows of an npn13G2. The thermal export of klayout_em_export 0.6 drew them there (GDS_OLD); now on Cont."""
    with open(utilities.get_stackup_path("SG13G2_FEM_200um.xml"), encoding="utf-8") as f:
        text = f.read()
    row = '<Layer Name="HEAT_TRANSISTOR"'
    assert text.count(row) == 1
    text = text.replace(row, '<Layer Name="EMITTER_CONTACT" Type="via" Reference="Activ" ReferenceEdge="Top" '
                             'Material="Cont" Layer="322" Zmin="0.0000" Zmax="0.6400" />\n      ' + row)
    path = tmp_path_factory.mktemp("old_stackup") / "SG13G2_FEM_200um.xml"
    path.write_text(text, encoding="utf-8")
    return stackup_reader.read_substrate(str(path), variable_overrides={"total_thickness": 750})


def thermal_objects(power=POWER, layer=202):
    objects = simulation_setup.all_thermal_objects()
    objects.add_heatsource(simulation_setup.heatsource(power=power, source_layernum=layer,
                                                       target_layername="HEAT_TRANSISTOR"))
    objects.add_consttemp(simulation_setup.constanttemp(temp=298.0, source_layernum=201,
                                                        target_layername="BACKSIDEGND"))
    return objects


def polygons(shapes, filename=GDS, cellname="npn13G2_Nx4", **transform):
    """An all_polygons_list stand-in: shapes = [(layer, x1, y1, x2, y2)]."""
    source = {"filename": filename, "cellname": cellname, "mirror": False, "offset_x": 0, "offset_y": 0,
              "layernumber_offset": 0}
    source.update(transform)
    polys = [types.SimpleNamespace(layernum=layer, xmin=x1, ymin=y1, xmax=x2, ymax=y2)
             for layer, x1, y1, x2, y2 in shapes]
    return types.SimpleNamespace(polygons=polys, gds_source=source)


HEAT_BARS = [(202, -0.035 + 2.5 * i, -0.45, 0.035 + 2.5 * i, 0.45) for i in range(4)]


def plan(stackup, settings, shapes=HEAT_BARS, objects=None, **kwargs):
    return util_thermal_devices.plan_sources(settings, polygons(shapes, **kwargs), objects or thermal_objects(),
                                             stackup[2], mesh_size=lambda layer: 2.0)


# --- the swap and its checks -----------------------------------------------------------------------------------


def test_detailed_by_default_with_the_device_from_the_map(stackup):
    result = plan(stackup, {"thermal_map": MAP})
    assert result["mode"] == "detailed" and result["footprints"] == {}
    (record,) = result["sources"]
    assert record["method"] == "detailed" and record["target_layer"] == "HEAT_TRANSISTOR"
    assert record["device"] == "npn13G2@0,0" and record["pcell"] == "npn13G2" and record["params"]["Nx"] == "4"
    assert "footprint_um" not in record and result["messages"] == []


def test_detailed_without_a_map(stackup, tmp_path):
    result = plan(stackup, {}, filename=str(tmp_path / "nothing.gds"))
    assert result["map"] is None and result["sources"][0]["device"] is None


def test_coarse_swaps_the_shapes_for_the_footprint(stackup):
    result = plan(stackup, {"thermal_map": MAP, "device_heat_sources": "coarse"})
    assert result["footprints"] == {202: (tuple(FOOTPRINT), "Activ")}
    (record,) = result["sources"]
    assert record["method"] == "coarse" and record["target_layer"] == "Activ" and record["body"] == "source_202"
    assert record["footprint_um"] == [10.45, 5.31] and record["footprint_from"] == "shape"
    assert record["mesh_size_um"] == 2.0 and record["power_W"] == POWER


def test_the_map_is_found_next_to_the_gds(stackup, tmp_path):
    shutil.copy(MAP, tmp_path / "chip_thermalmap.json")
    result = plan(stackup, {"device_heat_sources": "coarse"}, filename=str(tmp_path / "chip.gds"))
    assert os.path.samefile(result["map_path"], tmp_path / "chip_thermalmap.json")
    assert 202 in result["footprints"]


@pytest.mark.parametrize("settings, kwargs, message", [
    ({}, {"filename": "nowhere/chip.gds"}, "doesn't exist"),
    ({"thermal_map": MAP}, {"mirror": True}, "mirror"),
    ({"thermal_map": MAP}, {"offset_x": 5}, "offset_x"),
    ({"thermal_map": MAP}, {"layernumber_offset": 100}, "layernumber_offset"),
    ({"thermal_map": MAP}, {"cellname": "other"}, "belongs to cell npn13G2_Nx4"),
])
def test_coarse_refuses(stackup, settings, kwargs, message):
    with pytest.raises(util_thermal_devices.ThermalDeviceError, match=message):
        plan(stackup, dict(settings, device_heat_sources="coarse"), **kwargs)


def test_unknown_mode_is_refused(stackup):
    with pytest.raises(util_thermal_devices.ThermalDeviceError, match="'detailed' or 'coarse'"):
        plan(stackup, {"thermal_map": MAP, "device_heat_sources": "Coarse"})


def test_heat_shape_outside_the_footprint_is_refused(stackup):
    with pytest.raises(util_thermal_devices.ThermalDeviceError, match="outside its footprint"):
        plan(stackup, {"thermal_map": MAP, "device_heat_sources": "coarse"},
             shapes=HEAT_BARS + [(202, 20.0, 0.0, 21.0, 1.0)])


def two_devices_map(tmp_path, dx):
    """The fixture map with a second npn13G2 on layer 203, shifted by dx um."""
    with open(MAP, encoding="utf-8") as f:
        data = json.load(f)
    second = json.loads(json.dumps(data["sources"][0]))
    second["layer"], second["device"] = 203, f"npn13G2@{int(dx * 1000)},0"
    second["footprint"]["rect_um"][0] += dx
    second["footprint"]["rect_um"][2] += dx
    data["sources"].append(second)
    path = tmp_path / "two_thermalmap.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    objects = thermal_objects()
    objects.add_heatsource(simulation_setup.heatsource(power=POWER, source_layernum=203,
                                                       target_layername="HEAT_TRANSISTOR"))
    shapes = HEAT_BARS + [(203, x1 + dx, y1, x2 + dx, y2) for _, x1, y1, x2, y2 in HEAT_BARS]
    return str(path), objects, shapes


@pytest.mark.parametrize("dx", [5.0, 10.45])      # overlapping, touching
def test_footprints_that_overlap_or_touch_are_refused(stackup, tmp_path, dx):
    path, objects, shapes = two_devices_map(tmp_path, dx)
    with pytest.raises(util_thermal_devices.ThermalDeviceError, match="overlap or touch"):
        plan(stackup, {"thermal_map": path, "device_heat_sources": "coarse"}, shapes=shapes, objects=objects)


def test_footprints_apart_are_fine(stackup, tmp_path):
    path, objects, shapes = two_devices_map(tmp_path, 11.0)
    result = plan(stackup, {"thermal_map": path, "device_heat_sources": "coarse"}, shapes=shapes, objects=objects)
    assert sorted(result["footprints"]) == [202, 203]


def test_cut_or_missing_footprint_stays_detailed(stackup, tmp_path):
    with open(MAP, encoding="utf-8") as f:
        data = json.load(f)
    data["sources"][0]["footprint"]["cut_by_region"] = True
    path = tmp_path / "cut_thermalmap.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = plan(stackup, {"thermal_map": str(path), "device_heat_sources": "coarse"})
    assert result["footprints"] == {}
    (record,) = result["sources"]
    assert record["method"] == "detailed" and record["note"] == "footprint cut by the region"
    assert any("Staying detailed" in line for line in result["messages"])

    del data["sources"][0]["footprint"]
    path.write_text(json.dumps(data), encoding="utf-8")
    result = plan(stackup, {"thermal_map": str(path), "device_heat_sources": "coarse"})
    assert result["sources"][0]["note"] == "no footprint"


# --- the device blocks of a coarse npn13G2 ----------------------------------------------------------------------


def gds_shapes(layer):
    """shapely shapes of one layer of the test layout, straight from the GDS (independent of read_gds)"""
    import gdstk
    from shapely.geometry import Polygon
    cell = [c for c in gdstk.read_gds(GDS).cells if c.name == "npn13G2_Nx4"][0].flatten()
    return [Polygon(p.points) for p in cell.polygons if p.layer == layer and p.datatype == 0]


def expected_blocks():
    """The blocks as the device data define them, computed from the GDS shapes: Cont (with the emitter windows) inside the
    footprint as their bounding box with their area as fill factor; Metal1 inside the footprint as its bounding box
    with the covered fraction."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    fx1, fy1, fx2, fy2 = FOOTPRINT
    contacts = [s for s in gds_shapes(6)
                if s.bounds[0] >= fx1 and s.bounds[1] >= fy1 and s.bounds[2] <= fx2 and s.bounds[3] <= fy2]
    c_box = unary_union(contacts).bounds
    c_fill = sum(s.area for s in contacts) / box(*c_box).area
    inner = unary_union(gds_shapes(8)).intersection(box(*FOOTPRINT))
    m_box = inner.bounds
    return {"Cont": (c_box, c_fill, len(contacts)), "Metal1": (m_box, inner.area / box(*m_box).area)}


def read_layout(stackup, merge_polygon_size, gds=GDS):
    materials_list, dielectrics_list, metals_list = stackup
    objects = thermal_objects()
    return gds_reader.read_gds(gds, metals_list.getlayernumbers() + objects.layers, cellname="npn13G2_Nx4",
                               purposelist=[0, 20], metals_list=metals_list, merge_polygon_size=merge_polygon_size,
                               gds_boundary_layers=dielectrics_list.get_boundary_layers()), objects


def on_layer(allpolygons, metals_list, name):
    layer = metals_list.getbylayername(name)
    return [p for p in allpolygons.polygons if metals_list.getbylayernumber(p.layernum) is layer]


def coarse_blocks(stackup, merge_polygon_size, thermal_map=MAP, mode="coarse", gds=GDS):
    metals_list = stackup[2]
    allpolygons, objects = read_layout(stackup, merge_polygon_size, gds)
    if allpolygons.via_originals:
        allpolygons.compute_via_fill_factors()      # as create_model does before the blocks
    before = list(allpolygons.polygons)
    plan = util_thermal_devices.plan_sources({"thermal_map": thermal_map, "device_heat_sources": mode}, allpolygons,
                                             objects, metals_list, mesh_size=lambda layer: 2.0)
    blocked, messages = util_thermal_devices.device_blocks(plan, allpolygons, metals_list)
    return allpolygons, before, plan, blocked, messages


@pytest.mark.parametrize("merge_polygon_size", [0, 2.0])   # the contacts as drawn / merged by read_gds
def test_coarse_device_blocks(stackup, merge_polygon_size):
    metals_list = stackup[2]
    allpolygons, before, plan, blocked, messages = coarse_blocks(stackup, merge_polygon_size)
    expected = expected_blocks()

    (cont,) = [p for p in on_layer(blocked, metals_list, "Cont") if getattr(p, "device_block", False)]
    assert [cont.xmin, cont.ymin, cont.xmax, cont.ymax] == pytest.approx(expected["Cont"][0])
    assert cont.fill_factor == pytest.approx(expected["Cont"][1], rel=1e-6)
    (metal1,) = [p for p in on_layer(blocked, metals_list, "Metal1") if getattr(p, "device_block", False)]
    assert [metal1.xmin, metal1.ymin, metal1.xmax, metal1.ymax] == pytest.approx(expected["Metal1"][0])
    assert metal1.fill_factor == pytest.approx(expected["Metal1"][1], rel=1e-6)

    record = plan["sources"][0]["blocks"]
    assert record["Cont"]["layers"] == ["Cont"] and record["Metal1"]["layers"] == ["Metal1"]
    assert record["Cont"]["fill_factor"] == pytest.approx(expected["Cont"][1], abs=1e-4)
    assert plan["fill_factor_layers"] == ["Cont", "Metal1"]
    assert messages == ["Coarse devices: their shapes as one block per layer: Cont of 1 device(s), "
                        "Metal1 of 1 device(s)"]
    # the user's polygons stay unchanged, for other models of the same script
    assert allpolygons.polygons == before


@pytest.mark.parametrize("merge_polygon_size", [0, 2.0])
def test_coarse_device_blocks_with_an_older_export(stackup, old_stackup, merge_polygon_size):
    """An export with the emitter windows on EMITTER_CONTACT and a stackup that has that layer: the same Cont block
    as with the emitter windows on Cont."""
    (new,) = [p for p in on_layer(coarse_blocks(stackup, merge_polygon_size)[3], stackup[2], "Cont")
              if getattr(p, "device_block", False)]
    _, _, plan, blocked, _ = coarse_blocks(old_stackup, merge_polygon_size, gds=GDS_OLD)
    (old,) = [p for p in on_layer(blocked, old_stackup[2], "Cont") if getattr(p, "device_block", False)]
    assert [old.xmin, old.ymin, old.xmax, old.ymax] == pytest.approx([new.xmin, new.ymin, new.xmax, new.ymax])
    assert old.fill_factor == pytest.approx(new.fill_factor, rel=1e-6)
    assert on_layer(blocked, old_stackup[2], "EMITTER_CONTACT") == []       # joined with Cont
    assert plan["sources"][0]["blocks"]["Cont"]["layers"] == ["Cont", "EMITTER_CONTACT"]


@pytest.mark.parametrize("mode", ["coarse", "detailed"])
def test_warning_for_an_older_export_with_a_stackup_without_its_emitter_layer(stackup, old_stackup, tmp_path, mode):
    """A thermal map from before the emitter windows went to Cont (no emitter_contact_layer) with a stackup that
    has no EMITTER_CONTACT: a warning. None with the stackup of that time, none for a map that names Cont."""
    def messages(stack, thermal_map):
        allpolygons, objects = read_layout(stack, 0, GDS_OLD)
        return [m for m in util_thermal_devices.plan_sources(
            {"thermal_map": thermal_map, "device_heat_sources": mode}, allpolygons, objects, stack[2],
            mesh_size=lambda layer: 2.0)["messages"] if "emitter windows" in m]
    with open(MAP) as f:
        data = json.load(f)
    for row in data["sources"]:
        assert row.pop("emitter_contact_layer") == "Cont"
    old_map = tmp_path / "thermalmap.json"
    old_map.write_text(json.dumps(data))
    (warning,) = messages(stackup, str(old_map))
    assert warning.startswith("Warning:") and "EMITTER_CONTACT" in warning and "Export the layout again" in warning
    assert messages(old_stackup, str(old_map)) == []
    assert messages(stackup, MAP) == []


@pytest.mark.parametrize("mode, noted", [("coarse", False), ("detailed", True)])
def test_no_unmerged_note_for_vias_in_device_blocks(old_stackup, capsys, mode, noted):
    """Single vias, nothing to merge (the emitter windows of an older export, on their own layer): in a coarse
    model they go into the Cont block, so the note about vias merged before stays away; a detailed model keeps it."""
    stackup = old_stackup
    metals_list = stackup[2]
    allpolygons, _ = read_layout(stackup, 2.0, GDS_OLD)
    unmerged = allpolygons.compute_via_fill_factors(note=False)
    emitter = metals_list.getbylayername("EMITTER_CONTACT")
    (emitter_id,) = {p.layernum for p in allpolygons.polygons if metals_list.getbylayernumber(p.layernum) is emitter}
    assert emitter_id in unmerged
    assert capsys.readouterr().out.count("did not merge") == 0
    plan = util_thermal_devices.plan_sources({"thermal_map": MAP, "device_heat_sources": mode}, allpolygons,
                                             thermal_objects(), metals_list, mesh_size=lambda layer: 2.0)
    blocked, _ = util_thermal_devices.device_blocks(plan, allpolygons, metals_list)
    assert (emitter_id in blocked.drop_layers_in_device_blocks(unmerged)) == noted


def test_metal1_outside_the_footprint_stays(stackup):
    """Metal1 that reaches out of the footprint keeps its part outside, solid: the total Metal1 area outside the
    block is the same as before."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    from gds2palace.util_gds_reader import polygon_shape
    metals_list = stackup[2]
    allpolygons, before, plan, blocked, _ = coarse_blocks(stackup, 0)
    block = [p for p in on_layer(blocked, metals_list, "Metal1") if getattr(p, "device_block", False)][0]
    rect = box(block.xmin, block.ymin, block.xmax, block.ymax)
    outside_before = unary_union([polygon_shape(p) for p in on_layer(allpolygons, metals_list, "Metal1")]).difference(rect)
    rest = [p for p in on_layer(blocked, metals_list, "Metal1") if not getattr(p, "device_block", False)]
    outside_after = unary_union([polygon_shape(p) for p in rest]) if rest else box(0, 0, 0, 0)
    assert outside_after.area == pytest.approx(outside_before.area, rel=1e-6)
    assert all(p.fill_factor == 1.0 for p in rest)


def test_detailed_keeps_the_device_shapes(stackup):
    allpolygons, before, plan, blocked, messages = coarse_blocks(stackup, 0, mode="detailed")
    assert blocked is allpolygons and messages == [] and "fill_factor_layers" not in plan


def with_device_data(tmp_path, change):
    """A copy of the package's device data with change(data) applied, in tmp_path"""
    with open(os.path.join(util_thermal_devices.data_dir(), "ihp_sg13.json"), encoding="utf-8") as f:
        data = json.load(f)
    change(data)
    (tmp_path / "ihp_sg13.json").write_text(json.dumps(data), encoding="utf-8")
    return str(tmp_path)


def test_device_type_without_blocks_is_left_alone(stackup, tmp_path):
    folder = with_device_data(tmp_path, lambda data: data["devices"]["npn13G2"].pop("blocks"))
    metals_list = stackup[2]
    allpolygons, objects = read_layout(stackup, 0)
    plan = util_thermal_devices.plan_sources({"thermal_map": MAP, "device_heat_sources": "coarse"}, allpolygons,
                                             objects, metals_list, mesh_size=lambda layer: 2.0)
    blocked, messages = util_thermal_devices.device_blocks(plan, allpolygons, metals_list, data_folder=folder)
    assert blocked is allpolygons and messages == []


def test_block_layers_must_agree(stackup, tmp_path):
    """A block lies on one layer: joining a via with a conductor (another z range) is refused."""
    def change(data):
        data["devices"]["npn13G2"]["blocks"] = [["Cont", "Metal1"]]
    folder = with_device_data(tmp_path, change)
    metals_list = stackup[2]
    allpolygons, objects = read_layout(stackup, 0)
    plan = util_thermal_devices.plan_sources({"thermal_map": MAP, "device_heat_sources": "coarse"}, allpolygons,
                                             objects, metals_list, mesh_size=lambda layer: 2.0)
    with pytest.raises(util_thermal_devices.ThermalDeviceError, match="different kind, z range or material"):
        util_thermal_devices.device_blocks(plan, allpolygons, metals_list, data_folder=folder)


def test_block_layers_missing_in_the_stackup_are_skipped(stackup, tmp_path):
    """A stackup of the same technology without one of the layers (e.g. EMITTER_CONTACT, which only the stackups
    of gds2palace 0.13.2 to 0.13.x have): the block is made of the layers it has."""
    def change(data):
        data["devices"]["npn13G2"]["blocks"] = [["NO_SUCH_LAYER"], ["Cont", "EMITTER_CONTACT"]]
    folder = with_device_data(tmp_path, change)
    metals_list = stackup[2]
    allpolygons, objects = read_layout(stackup, 0)
    plan = util_thermal_devices.plan_sources({"thermal_map": MAP, "device_heat_sources": "coarse"}, allpolygons,
                                             objects, metals_list, mesh_size=lambda layer: 2.0)
    blocked, messages = util_thermal_devices.device_blocks(plan, allpolygons, metals_list, data_folder=folder)
    assert list(plan["sources"][0]["blocks"]) == ["Cont"]


@pytest.mark.parametrize("fitted, setting, warned", [(True, True, False), (True, False, True), (None, False, False)])
def test_via_rectangles_differ_from_the_fit(tmp_path, fitted, setting, warned):
    def change(data):
        if fitted is None:
            data["fitted_with"].pop("via_rectangles")
        else:
            data["fitted_with"]["via_rectangles"] = fitted
    folder = with_device_data(tmp_path, change)
    plan = {"footprints": {202: ((0, 0, 1, 1), "Activ")}, "map": {"technology": "ihp_sg13"}}
    notes = util_thermal_devices.fitted_with_notes(plan, setting, data_folder=folder)
    assert bool(notes) == warned


# --- the model -------------------------------------------------------------------------------------------------


def build(stackup, sim_root, mode, objects=None, name="npn13G2_Nx4_coarse_h2"):
    """The model of the stored run folder (see the module docstring)."""
    materials_list, dielectrics_list, metals_list = stackup
    objects = objects or thermal_objects()
    layernumbers = metals_list.getlayernumbers() + objects.layers
    allpolygons = gds_reader.read_gds(GDS, layernumbers, cellname="npn13G2_Nx4", purposelist=[0, 20],
                                      metals_list=metals_list, merge_polygon_size=2.0,
                                      gds_boundary_layers=dielectrics_list.get_boundary_layers())
    sim_path = os.path.join(str(sim_root), name + "_data")
    os.makedirs(sim_path, exist_ok=True)
    settings = {"unit": 1e-6, "margin": 0.0, "meshsize_max": 100.0, "refined_cellsize": 2.0, "iterative": True,
                "no_gui": True, "device_heat_sources": mode, "thermal_map": MAP, "fill_factor_correction": True,
                "thermal_objects": objects, "materials_list": materials_list, "dielectrics_list": dielectrics_list,
                "metals_list": metals_list, "layernumbers": layernumbers, "allpolygons": allpolygons,
                "sim_path": sim_path, "model_basename": name}
    simulation_setup.create_elmer_thermal(settings)
    return sim_path


def test_coarse_model_files(stackup, tmp_path):
    objects = thermal_objects()
    sim_path = build(stackup, tmp_path, "coarse", objects)
    # the user's heat source keeps its target layer, for other models of the same script
    assert objects.objects[0].target_layername == "HEAT_TRANSISTOR"

    with open(os.path.join(sim_path, "case.sif")) as f:
        sif = f.read()
    assert 'Filename = "../thermal_sources.dat"' in sif and '   source_202 = Logical True\n' in sif

    record = util_thermal_devices.read_sources_record(sim_path)
    assert record["format"] == 1 and record["device_heat_sources"] == "coarse"
    assert record["technology"] == "ihp_sg13" and record["reference_temperature_K"] == 298.0
    assert os.path.samefile(os.path.join(sim_path, record["thermal_map"]), MAP)
    assert os.path.samefile(os.path.join(sim_path, record["gds"]), GDS)
    assert record["substrate_table"]["name"] == "Si_vs_T_IHP" and len(record["substrate_table"]["points"]) > 5
    (source,) = record["sources"]
    assert source["method"] == "coarse" and source["target_layer"] == "Activ"
    assert source["footprint_rect_um"] == FOOTPRINT and source["mesh_size_um"] == 2.0

    assert sorted(source["blocks"]) == ["Cont", "Metal1"] and record["via_rectangles"] is True

    # the footprint is one volume (the device's Activ shape cut away from it, not splitting it); Cont and Metal1
    # are one block each, with their fill factor
    expected = expected_blocks()
    groups = mesh_groups(os.path.join(sim_path, "npn13G2_Nx4_coarse_h2.msh"))
    assert groups["source_202"] == 1
    assert groups[f"Cont_x{expected['Cont'][1]:.2f}"] == 1
    assert groups[f"Metal1_x{expected['Metal1'][1]:.2f}"] == 1


def mesh_groups(msh):
    """Number of volumes per 3D physical group of a mesh file."""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(msh)
        return {gmsh.model.getPhysicalName(dim, tag): len(gmsh.model.getEntitiesForPhysicalGroup(dim, tag))
                for dim, tag in gmsh.model.getPhysicalGroups(3)}
    finally:
        gmsh.finalize()


def test_detailed_model_record(stackup, tmp_path):
    sim_path = build(stackup, tmp_path, "detailed")
    record = util_thermal_devices.read_sources_record(sim_path)
    assert record["device_heat_sources"] == "detailed" and record["substrate_table"] is None
    assert record["via_rectangles"] is False      # off by default outside coarse models
    (source,) = record["sources"]
    assert source["method"] == "detailed" and source["target_layer"] == "HEAT_TRANSISTOR"
    assert source["device"] == "npn13G2@0,0"


# --- the results -----------------------------------------------------------------------------------------------


def run_copy(tmp_path, change=None):
    run = tmp_path / "npn13G2_Nx4_coarse_h2_data"
    shutil.copytree(RUN, run)
    if change:
        path = run / util_thermal_devices.SOURCES_FILE
        record = json.loads(path.read_text(encoding="utf-8"))
        change(record)
        path.write_text(json.dumps(record), encoding="utf-8")
    return str(run)


def test_source_temperatures_from_elmer():
    assert util_thermal_devices.read_source_temperatures(RUN) == {202: pytest.approx((298.0261022, 298.0310733))}


def test_mpi_column_names(tmp_path):
    run = run_copy(tmp_path)
    names = os.path.join(run, util_thermal_devices.SOURCES_DAT + ".names")
    with open(names) as f:
        text = f.read().replace("mask source_202\n", "mask source_202 : mpi_max\n", 1)
    with open(names, "w") as f:
        f.write(text)
    assert 202 in util_thermal_devices.read_source_temperatures(run)


def test_device_temperature_of_the_stored_run():
    rows, messages, t_ref = util_thermal_devices.device_temperatures(RUN)
    (row,) = rows
    assert t_ref == 298.0 and row["method"] == "coarse" and row["note"] == ""
    assert row["dT_mean_K"] == pytest.approx(0.0261022, rel=1e-5)
    # footprint plus P * R_corr: the converged fine model of the study gives 2981.5 / 3309 K/W
    assert row["dT_device_mean_K"] / POWER == pytest.approx(2966.8, rel=1e-3)
    assert row["dT_device_max_K"] / POWER == pytest.approx(3294.5, rel=1e-3)
    assert row["R_corr_mean_K_per_W"] == pytest.approx(2313.1, rel=1e-3)
    assert util_thermal_devices.WIRING_NOTE in messages


def test_results_command_writes_the_csv(tmp_path, capsys):
    run = run_copy(tmp_path)
    assert util_thermal_devices.main([run]) == 0
    path = os.path.join(run, "npn13G2_Nx4_coarse_h2_temperatures.csv")
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    comments = [line for line in lines if line.startswith("#")]
    assert any(util_thermal_devices.WIRING_NOTE in line for line in comments)
    (row,) = csv.DictReader(line for line in lines if not line.startswith("#"))
    assert list(row) == util_thermal_devices.COLUMNS
    assert row["device"] == "npn13G2@0,0" and row["method"] == "coarse" and float(row["T_device_mean_K"]) > 298.1
    assert "Written:" in capsys.readouterr().out

    other = tmp_path / "out.csv"
    assert util_thermal_devices.main([run, "--csv", str(other)]) == 0 and other.is_file()


@pytest.mark.parametrize("change, note", [
    (lambda r: r.update(technology="unknown_tech"), "no device data"),
    (lambda r: r["sources"][0]["params"].update(Nx="12"), "outside the data range"),
    (lambda r: r["sources"][0].update(pcell="npn13G2X"), "no device data"),
    (lambda r: r["sources"][0].update(mesh_size_um=5.0), "outside the data range"),
])
def test_no_device_temperature_without_data(tmp_path, change, note):
    rows, messages, _ = util_thermal_devices.device_temperatures(run_copy(tmp_path, change))
    (row,) = rows
    assert row["note"] == note and row["T_mean_K"] is not None
    for key in ("T_device_mean_K", "T_device_max_K", "dT_device_mean_K", "dT_device_max_K", "R_corr_mean_K_per_W",
                "R_corr_max_K_per_W"):
        assert row[key] is None, key


def test_unheated_device_has_no_peak(tmp_path):
    rows, _, _ = util_thermal_devices.device_temperatures(run_copy(tmp_path, lambda r: r["sources"][0].update(power_W=0.0)))
    (row,) = rows
    assert row["note"] == "unheated" and row["T_max_K"] is None and row["T_device_max_K"] is None
    assert row["T_device_mean_K"] is not None


def test_bbox_footprint_and_detailed_sources_are_noted(tmp_path):
    rows, _, _ = util_thermal_devices.device_temperatures(
        run_copy(tmp_path, lambda r: r["sources"][0].update(footprint_from="bbox")))
    assert rows[0]["note"] == "footprint from bounding box" and rows[0]["T_device_mean_K"] is not None

    def detailed(record):
        record["sources"][0]["method"] = "detailed"
    rows, messages, _ = util_thermal_devices.device_temperatures(run_copy(tmp_path / "d", detailed))
    (row,) = rows
    assert row["note"] == "detailed source in a coarse model" and row["T_device_mean_K"] == row["T_mean_K"]
    assert util_thermal_devices.DETAILED_IN_COARSE_NOTE in messages
    assert util_thermal_devices.WIRING_NOTE not in messages


def test_newer_record_is_refused(tmp_path):
    with pytest.raises(ValueError, match="format 2"):
        util_thermal_devices.device_temperatures(run_copy(tmp_path, lambda r: r.update(format=2)))


# --- with Elmer ------------------------------------------------------------------------------------------------


def find_elmer():
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
    import check_elmer
    return check_elmer.find_elmer_program("ElmerSolver")


@pytest.mark.elmer
def test_coarse_model_solved_with_elmer_matches_the_stored_run(stackup, tmp_path):
    """The guard of the mesh factor: the same model, built and solved now, against the stored run."""
    elmer = find_elmer()
    if elmer is None:
        pytest.skip("no Elmer (ELMER_HOME or PATH)")
    sim_path = build(stackup, tmp_path, "coarse")
    subprocess.run([elmer], cwd=sim_path, check=True, capture_output=True)
    now = util_thermal_devices.read_source_temperatures(sim_path)[202]
    stored = util_thermal_devices.read_source_temperatures(RUN)[202]
    for a, b in zip(now, stored):
        assert a - 298.0 == pytest.approx(b - 298.0, rel=5e-3)
    rows, _, _ = util_thermal_devices.device_temperatures(sim_path)
    stored_rows, _, _ = util_thermal_devices.device_temperatures(RUN)
    assert rows[0]["dT_device_mean_K"] == pytest.approx(stored_rows[0]["dT_device_mean_K"], rel=2e-3)

    # the same numbers as setupEM's reader of the .vtu (one partition here)
    try:
        from setupEM import thermal_results
    except ImportError:
        return
    t_mean, t_max = thermal_results.source_temperatures(sim_path)[202]
    assert now[0] - 298.0 == pytest.approx(t_mean - 298.0, rel=1e-6)
    assert now[1] == pytest.approx(t_max, abs=1e-6)
