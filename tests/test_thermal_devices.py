"""Device temperatures from a coarse thermal model (util_thermal_devices): the method against the fine models of
the study thermal_simulation_IHP, and the device data file. No Elmer run: the coarse models' footprint
temperatures are fixtures (tests/data/thermal_devices_*.csv, with their source)."""

import copy
import csv
import json
import math
import os

import pytest

from gds2palace import util_thermal_devices as td
from gds2palace import util_thermal_map, utilities

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


@pytest.fixture(scope="module")
def data():
    return td.read_device_data("ihp_sg13")


@pytest.fixture(scope="module")
def table(data):
    stackup = utilities.get_stackup_path("SG13G2_FEM_200um.xml")
    return td.stackup_table(stackup, data["fitted_with"]["substrate_table"])


def test_halfspace_square():
    # Yovanovich: psi = 0.4732 for a uniformly heated square, Rth = psi / (k sqrt(A))
    rth = td.halfspace_rth([(0.0, 0.0, 10.0, 10.0)], 83.0)
    assert rth == pytest.approx(0.4732 / (83.0 * 10e-6), rel=1e-3)


def test_kirchhoff_constant_conductivity():
    table = ([200.0, 500.0], [100.0, 100.0])
    assert td.kirchhoff_rise(5.0, 350.0, table, 298.0, 0.89) == pytest.approx(5.0, rel=1e-6)


def test_data_file(data):
    assert data["format"] == td.DATA_FORMAT and data["technology"] == "ihp_sg13"
    assert set(data["devices"]) == {"npn13G2", "npn13G2L", "npn13G2V"}
    for name, entry in data["devices"].items():
        assert entry["model"] in td.MODELS, name
        assert entry["rth"]["rule"] == "power_law", name
        assert entry["source"], name
    assert data["fitted_with"]["k_substrate_W_per_mK"] == 83.0
    assert data["mesh_factor"]["max_h_um"] == 2.0


def test_no_data_for_other_technologies():
    assert td.read_device_data("generic") is None
    assert td.read_device_data("") is None
    assert td.read_device_data("../thermal_data/ihp_sg13") is None


def test_newer_format_refused(tmp_path, data):
    newer = dict(data, format=td.DATA_FORMAT + 1)
    (tmp_path / "future.json").write_text(json.dumps(newer))
    with pytest.raises(ValueError, match="format"):
        td.read_device_data("future", folder=str(tmp_path))


@pytest.mark.parametrize("row", _rows("thermal_devices_npn13G2.csv"), ids=lambda r: f"Nx{r['nx']}_h{r['h_um']}_{r['t_backside_K']}K")
def test_npn13G2_against_fine_models(row, data, table):
    rise_fp = float(row["dT_footprint_K"])
    t_fp = float(row["t_backside_K"]) + rise_fp
    result, reason = td.device_temperature_rise(
        data, "npn13G2", {"Nx": row["nx"], "le": "0.9u"}, (0.0, 0.0, float(row["w_um"]), float(row["l_um"])),
        float(row["h_um"]), float(row["power_W"]), rise_fp, t_fp, table)
    assert reason is None
    err_mean = 100 * (result["mean"] / float(row["dT_fine_mean_K"]) - 1)
    err_peak = 100 * (result["peak"] / float(row["dT_fine_peak_K"]) - 1)
    if float(row["t_backside_K"]) == 298:
        assert abs(err_mean) < 0.8 and abs(err_peak) < 0.8, (err_mean, err_peak)
    else:
        assert abs(err_mean) < 1.0 and abs(err_peak) < 3.0, (err_mean, err_peak)


@pytest.mark.parametrize("kind,tol", [("mean", 0.6), ("peak", 1.6)])
def test_npn13G2L_V_grid(kind, tol, data):
    worst = 0.0
    for row in _rows("thermal_devices_npn13G2LV.csv"):
        rth, reason = td.device_rth(data, row["pcell"], {"Nx": row["nx"], "le": row["emitter_length_um"] + "u"}, kind)
        assert reason is None
        worst = max(worst, abs(100 * (rth / float(row["rth_" + kind]) - 1)))
    assert worst < tol


@pytest.mark.parametrize("kind,tol", [("mean", 0.9), ("peak", 1.6)])
def test_length_interpolation_left_out(kind, tol, data):
    # laws only at whole um: the lengths in between come from the interpolation
    thinned = copy.deepcopy(data)
    for name in ("npn13G2L", "npn13G2V"):
        rth = thinned["devices"][name]["rth"]
        rth["laws"] = [law for law in rth["laws"] if law["le_um"] in (1.0, 2.0, 3.0, 4.0, 5.0)
                       or law["le_um"] == rth["by_range_um"][1]]
    worst, checked = 0.0, 0
    for row in _rows("thermal_devices_npn13G2LV.csv"):
        le = float(row["emitter_length_um"])
        if le == int(le) or le == 2.5:
            continue
        rth, reason = td.device_rth(thinned, row["pcell"], {"Nx": row["nx"], "le": f"{le}u"}, kind)
        assert reason is None
        worst = max(worst, abs(100 * (rth / float(row["rth_" + kind]) - 1)))
        checked += 1
    assert checked > 20 and worst < tol


def test_grid_length_gives_its_own_law(data):
    law = data["devices"]["npn13G2V"]["rth"]["laws"][2]
    rth, _ = td.device_rth(data, "npn13G2V", {"Nx": "3", "le": f"{law['le_um']}u"}, "mean")
    assert rth == pytest.approx(law["mean"]["a"] * 3 ** law["mean"]["p"], rel=1e-12)


@pytest.mark.parametrize("pcell,params,words", [
    ("npn13G2", {"Nx": "11"}, "outside"),
    ("npn13G2V", {"Nx": "9", "le": "1u"}, "outside"),
    ("npn13G2L", {"Nx": "2", "le": "3u"}, "outside"),
    ("npn13G2L", {"Nx": "2"}, "no parameter le"),
    ("npn13G2", {}, "no parameter Nx"),
    ("rppd", {"w": "1u"}, "no device data"),
])
def test_no_correction(pcell, params, words, data):
    rth, reason = td.device_rth(data, pcell, params)
    assert rth is None and words in reason


def test_mesh_size_limit(data, table):
    result, reason = td.device_temperature_rise(data, "npn13G2", {"Nx": "1"}, (0, 0, 4.9, 5.31), 5.0, 1e-3,
                                                1.0, 299.0, table)
    assert result is None and "mesh size" in reason


def test_unknown_model_refused(data):
    other = copy.deepcopy(data)
    other["devices"]["npn13G2"]["model"] = "future_model"
    rth, reason = td.device_rth(other, "npn13G2", {"Nx": "1"})
    assert rth is None and "future_model" in reason


def test_parse_number():
    assert util_thermal_map.parse_number("0.9u") == pytest.approx(0.9e-6)
    assert util_thermal_map.parse_number("4") == 4.0
    assert util_thermal_map.parse_number("1.5e-6") == pytest.approx(1.5e-6)
    assert util_thermal_map.parse_number("1mW") is None
    assert util_thermal_map.parse_number("abc") is None
    assert td.parse_length_um("2.5u") == pytest.approx(2.5)


def test_device_data_is_in_the_wheel():
    tomllib = pytest.importorskip("tomllib")
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        setuptools = tomllib.load(f)["tool"]["setuptools"]
    assert "thermal_data/*.json" in setuptools["package-data"]["gds2palace"]
    assert os.path.isfile(os.path.join(td.data_dir(), "ihp_sg13.json"))

def _resistor_layout(path):
    """A thermal export's GDS: an npn footprint source (layer 202), a rhigh body 0.5 x 4.29 um (203, plus a second
    stripe 0.655 um wide, the narrower side counts), a rsil body 2.33 x 0.5 um (204), metal on datatype 20 ignored."""
    gdstk = pytest.importorskip("gdstk")
    lib = gdstk.Library(unit=1e-6, precision=1e-9)
    cell = lib.new_cell("chip")
    cell.add(gdstk.rectangle((0, 0), (10, 5), layer=202))
    cell.add(gdstk.rectangle((20, 0), (20.5, 4.29), layer=203))
    cell.add(gdstk.rectangle((22, 0), (22.655, 1.245), layer=203))
    cell.add(gdstk.rectangle((30, 0), (32.33, 0.5), layer=204))
    cell.add(gdstk.rectangle((30, 0), (30.1, 0.1), layer=204, datatype=20))
    lib.add(lib.new_cell("small"))
    lib.write_gds(str(path))


def test_detailed_mesh_sizes(tmp_path, data):
    """Resistors that stay detailed in a coarse model get their width times the device data's width_fraction
    (thermal_simulation_IHP, resistors/Rth_vs_PDK: w / 8); a source with a footprint or another pcell gets none."""
    gds = tmp_path / "chip.gds"
    _resistor_layout(gds)
    widths = td.heat_shape_widths(str(gds), [202, 203, 204, 205])
    assert widths == pytest.approx({202: 5.0, 203: 0.5, 204: 0.5})
    assert td.heat_shape_widths(str(gds), [203], cellname="small") == {}
    assert data["detailed_mesh"]["width_fraction"] == 0.125
    tmap = {"sources": [
        {"layer": 202, "pcell": "npn13G2", "footprint": {"rect_um": [0, 0, 10, 5], "target_layer": "Activ"}},
        {"layer": 203, "pcell": "rhigh"},
        {"layer": 204, "pcell": "rsil"},
        {"layer": 205, "pcell": "rppd"},             # no shapes: no size
        {"layer": 206, "pcell": "nmos"}]}           # no rule for MOSFETs
    assert td.detailed_mesh_sizes(data, tmap, widths) == {203: 0.0625, 204: 0.0625}
    assert td.detailed_mesh_sizes(data, tmap, {203: 0.655}) == {203: 0.0819}
    assert td.detailed_mesh_sizes({"devices": {}}, tmap, widths) == {}
