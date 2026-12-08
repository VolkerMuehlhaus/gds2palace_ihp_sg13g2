########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

"""Device temperatures from a coarse thermal model.

A thermal model of a whole chip can't resolve each transistor's small heat source. In a coarse model each
transistor's heat source is therefore replaced by its footprint, a larger rectangle. After the solve, the device's
temperature rise is the footprint's mean rise plus a correction for the device's own spreading resistance:

    R_corr = Rth_device - R_halfspace(W, L) * (a - b * h / sqrt(W * L))

Rth_device is the device alone in a fine model. R_halfspace is the exact spreading resistance of a uniformly heated
W x L rectangle on a half-space; the factor in brackets is the mesh factor, fitted to the mesher. h is the mesh size
at the footprint. R_corr holds at small power and at the reference temperature. At real power and on a warm chip,
power * R_corr is scaled by a Kirchhoff transform from the footprint's temperature, with k(T)^share of the
substrate (kirchhoff_rise, device_rise).

The code is generic. All values of a technology come from its device data file, thermal_data/<technology>.json in
this package (read_device_data); a technology or device without data has no coarse model. The method and the data
come from the study thermal_simulation_IHP; the file format is described in
more_examples/thermal_simulation_using_Elmer/thermal_model_files.md, section 5.
"""

import json
import math
import os

import numpy as np

from . import util_thermal_map

DATA_FORMAT = 1
MODELS = ("halfspace_footprint",)


# --- the method ------------------------------------------------------------------------------------------------


def _rect_pair_integral(a, b):
    """Integral over rectangle a and over rectangle b (x1, y1, x2, y2 in um) of 1 / |r - r'|, in um^3 (exact)."""

    def g(x, y):         # d^4 g / dx^2 dy^2 = 1 / sqrt(x^2 + y^2)
        x, y = abs(x), abs(y)
        r = math.hypot(x, y)
        if r == 0.0:
            return 0.0
        return (0.5 * x * x * y * math.asinh(y / x) if x else 0.0) + \
               (0.5 * x * y * y * math.asinh(x / y) if y else 0.0) - r ** 3 / 6

    xs = ((a[2] - b[0], 1), (a[0] - b[2], 1), (a[0] - b[0], -1), (a[2] - b[2], -1))
    ys = ((a[3] - b[1], 1), (a[1] - b[3], 1), (a[1] - b[1], -1), (a[3] - b[3], -1))
    return sum(sx * sy * g(dx, dy) for dx, sx in xs for dy, sy in ys)


def halfspace_rth(rects, k):
    """Rth in K/W from the mean temperature of rectangles (x1, y1, x2, y2) in um, heated with one uniform heat flux,
    on the surface of a half-space of conductivity k in W/(m K) with an adiabatic top: <1/|r - r'|> / (2 pi k),
    exact. One rectangle W x L gives psi(L/W) / (k sqrt(W L)), psi = 0.4732 for a square (Yovanovich's spreading
    resistance of a rectangle with uniform flux)."""
    area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects)
    total = sum(_rect_pair_integral(a, b) for a in rects for b in rects)
    return total / area ** 2 / (2 * math.pi * k * 1e-6)


def footprint_rth(w, l, h, k, mesh_factor):
    """Rth in K/W of a W x L um footprint alone in a coarse model with mesh size h um at the footprint (its mean
    temperature), at the reference temperature and small power: the half-space value times the mesh factor
    (a, b): a - b * h / sqrt(W L)."""
    a, b = mesh_factor
    return halfspace_rth([(0.0, 0.0, w, l)], k) * (a - b * h / (w * l) ** 0.5)


def r_corr(rth_device, w, l, h, k, mesh_factor):
    """R_corr in K/W at the reference temperature and small power: rth_device (the device's own Rth, fine model)
    minus footprint_rth. Add power * R_corr to the footprint's mean rise; at real power or on a warm chip, use
    device_rise."""
    return rth_device - footprint_rth(w, l, h, k, mesh_factor)


def stackup_table(stackup, name):
    """(temperatures in K, values) of the table name in the <Tables> of a stackup XML, e.g. Si_vs_T_IHP."""
    import xml.etree.ElementTree as ET
    for table in ET.parse(stackup).getroot().iter("Table"):
        if table.get("Name") == name:
            points = sorted((float(p.get("Temperature")), float(p.get("Value"))) for p in table.iter("Point"))
            return [p[0] for p in points], [p[1] for p in points]
    raise ValueError(f"{stackup}: no table {name}")


def table_value(table, t):
    """The table (temperatures, values) at t, linear between its points and constant outside them."""
    return float(np.interp(t, table[0], table[1]))


def kirchhoff_rise(rise_ref, t_base, table, t_ref, share=1.0):
    """Temperature rise in K above t_base of a heat source in a material whose conductivity follows table
    (temperatures, values; stackup_table), from the rise rise_ref that the same power gives at small power with
    the surroundings at t_ref (Kirchhoff transform): the rise d with
        integral of k(T) from t_base to t_base + d  =  k(t_ref) * rise_ref.
    Exact if all the heat flows through that material from a surface at t_base. share < 1 uses k(T)^share instead
    of k(T): for a device whose heat also flows through materials of constant conductivity (contacts, metal,
    oxide), so that its Rth follows the substrate less than in full."""
    target = table_value(table, t_ref) ** share * rise_ref

    def integral(d):
        t = np.linspace(t_base, t_base + d, 400)
        k = np.interp(t, table[0], table[1]) ** share
        return float(np.sum((k[1:] + k[:-1]) * np.diff(t)) / 2)

    lo, hi = 0.0, max(rise_ref, 1e-12)
    while integral(hi) < target:
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if integral(mid) < target else (lo, mid)
    return (lo + hi) / 2


def device_rise(rise_footprint, t_footprint, power, r_corr_ref, table, t_ref, share):
    """Temperature rise in K of a device, from a coarse model solved at the real power and backside temperature
    with the substrate's k(T): rise_footprint, the mean rise of its footprint in K, plus kirchhoff_rise of
    power (W) * r_corr_ref (K/W, r_corr) from the footprint's temperature t_footprint (K)."""
    return rise_footprint + kirchhoff_rise(power * r_corr_ref, t_footprint, table, t_ref, share)


# --- the device data -------------------------------------------------------------------------------------------


def data_dir():
    """The folder of the device data files in this package."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "thermal_data")


def read_device_data(technology, folder=None):
    """The device data of a technology (the thermal map's 'technology'), or None if there is none. Raises
    ValueError if the file exists but can't be used."""
    if not technology or os.path.basename(technology) != technology:
        return None
    path = os.path.join(folder or data_dir(), technology + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} is not readable device data: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        raise ValueError(f"{path} is not device data (no 'devices')")
    if data.get("format", DATA_FORMAT) > DATA_FORMAT:
        raise ValueError(f"{path} has format {data.get('format')}; this gds2palace reads up to {DATA_FORMAT}")
    return data


def parse_length_um(text):
    """A length from a pcell parameter ('0.9u', '0.9e-6', or a number in m) in um, or None."""
    value = util_thermal_map.parse_number(str(text))
    return None if value is None else value * 1e6


def _inside(value, bounds):
    return bounds[0] - 1e-9 <= value <= bounds[1] + 1e-9


def _power_law(rth, params, kind):
    """(Rth in K/W, None) of a power_law rule for the device parameters params, or (None, reason)."""
    name = rth["variable"]
    text = params.get(name)
    value = util_thermal_map.parse_number(str(text)) if text is not None else None
    if value is None:
        return None, f"no parameter {name}"
    if not _inside(value, rth["range"]):
        return None, f"{name} = {value:g} outside the data's range {rth['range'][0]:g} to {rth['range'][1]:g}"
    if "by" not in rth:
        law = rth[kind]
        return law["a"] * value ** law["p"], None

    length = parse_length_um(params[rth["by"]]) if params.get(rth["by"]) is not None else None
    if length is None:
        return None, f"no parameter {rth['by']}"
    low, high = rth["by_range_um"]
    if not _inside(length, (low, high)):
        return None, f"{rth['by']} = {length:g} um outside the data's range {low:g} to {high:g} um"
    laws = sorted(rth["laws"], key=lambda law: law["le_um"])
    lengths = [law["le_um"] for law in laws]
    i = int(np.searchsorted(lengths, length))
    if i < len(laws) and abs(lengths[i] - length) < 1e-9:
        law = laws[i][kind]
        return law["a"] * value ** law["p"], None
    i = min(max(i, 1), len(laws) - 1)
    first, second = laws[i - 1], laws[i]
    x = (math.log(length) - math.log(first["le_um"])) / (math.log(second["le_um"]) - math.log(first["le_um"]))
    log_a = (1 - x) * math.log(first[kind]["a"]) + x * math.log(second[kind]["a"])
    p = (1 - x) * first[kind]["p"] + x * second[kind]["p"]
    return math.exp(log_a) * value ** p, None


def device_rth(data, pcell, params, kind="mean"):
    """(Rth_device in K/W, None) of a device from the device data, kind 'mean' or 'peak', or (None, reason) when
    the data has no value for it. params: the device's parameters from the thermal map (strings with units)."""
    entry = data["devices"].get(pcell)
    if entry is None:
        return None, f"no device data for {pcell}"
    if entry.get("model") not in MODELS:
        return None, f"{pcell}: correction model {entry.get('model')} is not known to this gds2palace"
    rth = entry["rth"]
    if rth.get("rule") != "power_law":
        return None, f"{pcell}: rule {rth.get('rule')} is not known to this gds2palace"
    return _power_law(rth, params or {}, kind)


def device_temperature_rise(data, pcell, params, footprint_um, h_um, power, rise_footprint, t_footprint, table):
    """The temperature rise in K of a device over the reference of its footprint's rise, from a coarse model:
    {'mean': ..., 'peak': ..., 'R_corr_mean': ..., 'R_corr_peak': ...} (R_corr in K/W at the reference), or
    (None, reason) when it can't be corrected.
    footprint_um: (x1, y1, x2, y2); h_um: the mesh size at the footprint; power in W; rise_footprint: the
    footprint's mean rise in K; t_footprint: its mean temperature in K; table: the substrate's k(T) of the model's
    stackup (stackup_table), the table that data['fitted_with']['substrate_table'] names."""
    mesh = data["mesh_factor"]
    if h_um > mesh["max_h_um"] + 1e-9:
        return None, f"mesh size {h_um:g} um at the footprint is above the data's limit of {mesh['max_h_um']:g} um"
    w = footprint_um[2] - footprint_um[0]
    l = footprint_um[3] - footprint_um[1]
    if w <= 0 or l <= 0:
        return None, "empty footprint"
    k = data["fitted_with"]["k_substrate_W_per_mK"]
    t_ref = data["reference"]["temperature_K"]
    share = data["devices"][pcell]["substrate_share"] if pcell in data["devices"] else None
    result = {}
    for kind in ("mean", "peak"):
        rth, reason = device_rth(data, pcell, params, kind)
        if rth is None:
            return None, reason
        corr = r_corr(rth, w, l, h_um, k, (mesh["a"], mesh["b"]))
        result[kind] = device_rise(rise_footprint, t_footprint, power, corr, table, t_ref, share)
        result["R_corr_" + kind] = corr
    return result, None
