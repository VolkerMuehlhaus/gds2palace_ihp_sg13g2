########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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

# -*- coding: utf-8 -*-

__version__ = "1.27.0"

# solvers where settings['fill_factor_correction'] is applied (checked by setupEM)
FILL_FACTOR_CORRECTION_SOLVERS = ("palace", "elmer", "elmer_thermal")

# Elmer thermal models understand settings['heat_flux_output'] (checked by setupEM)
THERMAL_HEAT_FLUX_OUTPUT = True

# Palace linear solver settings this version understands (checked by setupEM)
PALACE_LINEAR_SOLVER_SETTINGS = ("complex_coarse_solve", "solver_maxits", "solver_tol")

# Low frequency point that replaces fstart = 0 (the solver has no DC solution), and 2x that value.
# On a very fine mesh the solver breaks down at low frequency: the frequency dependent part of the system matrix gets
# as small as the rounding error of the rest, and Palace stops with "SuperLUSolver: Found a singular matrix" or GMRES
# does not converge. Single frequency points with Palace 0.17 to 0.19 (MOM capacitor at 0.2/0.1/0.05 um, MIM capacitor
# at 1 to 0.1 um, inductor at 2 and 1 um, 2026-11-14): trouble starts at f x h = 1 to 2 MHz um, where h is the typical
# cell size at the metal (1 to 1.6 x refined_cellsize); one model failed at 1.9. So 10 MHz is safe for cell sizes down
# to about 0.5 um, and below that the point moves up in proportion.
LOW_FREQUENCY_POINT = 10e6            # Hz
LOW_FREQUENCY_TIMES_CELLSIZE = 5.0    # MHz um, lowest frequency x smallest refined cell size

def low_frequency_point (smallest_cellsize, unit):
    """The frequency (Hz) that replaces fstart = 0: 10 MHz, or higher for a refined cell size below 0.5 um.

    Args:
        smallest_cellsize: smallest of refined_cellsize and the refined_cellsize_override values, in model units
        unit: model unit in m (settings['unit'])
    """
    cellsize_um = smallest_cellsize * unit / 1e-6
    if cellsize_um <= 0:
        return LOW_FREQUENCY_POINT
    f_MHz = max(LOW_FREQUENCY_POINT / 1e6, math.ceil(LOW_FREQUENCY_TIMES_CELLSIZE / cellsize_um))
    return f_MHz * 1e6

# values of settings['conductor_model'] this version understands (checked by setupEM)
CONDUCTOR_MODELS = ("surface", "hybrid", "solve_inside", "solve_inside_skin")

import os
import sys
import copy
import gmsh
import math
import numbers
import numpy as np
import json
import types

from . import util_elmer
from . import util_calibration
from . import util_thermal_devices
from . import util_gds_reader
from . import util_mesh_repair
from . import util_surface_impedance
from .util_stackup_reader import PEC_MATERIAL_NAME, layer_text, thermal_conductivity_spec
from . import util_stackup_reader

# Elmer thermal: away from a refined region (a heat source's box, a metal edge with refined_cellsize_override), the
# mesh size grows by this much per unit of distance, up to the maximum size. A fixed transition of 30 x the refined
# size grew far too fast for small sizes (0.25 um: 2.6 per unit), and the temperature rise of an npn13G2 came out
# about 20 % too low; growth rates of 0.5 and 0.16 per unit gave results within 1.2 % of each other.
# The device data of coarse models (thermal_data/*.json, its mesh factor) were fitted with this value: after a change
# here or in the refinement around heat sources, run tests/test_coarse_thermal.py with -m elmer, and refit the data if
# it fails (see AGENTS.md, "Coarse device models").
THERMAL_MESH_GROWTH = 0.3

# Elmer thermal: mesh size at conductor edges stacked on one vertical plane (find_stacked_edges()), in m. In a 300 um
# cut-out of an SG13G2 chip (an octagon drawn identically on Metal3, TopMetal1 and TopMetal2, and a seal ring), with
# 20 polygon orders each of two layouts: without it 16 of 40 meshes had zero-volume elements; with 5 um none
# (5 to 7 x the mesh nodes); with 10 um 5 of 40 failed (one with zero-volume elements, four in the 3D boundary
# recovery, where gmsh's HXT fallback then crashed); with the height of each stack as the size (0.6 to 14 um), about
# twice the nodes of 5 um.
STACKED_EDGE_CELLSIZE = 5e-6

# The first 3D mesh is made without gmsh's random move of the surface nodes (Mesh.RandomFactor3D = 0), see
# util_mesh_repair.py. When 3D Delaunay fails, or the finished mesh has zero-volume elements, this many further tries
# follow with gmsh's default random move and the next values of Mesh.RandomSeed (settings['mesh_random_seed'],
# default 1), before the HXT algorithm.
DELAUNAY_RETRIES = 2

# Processor threads for gmsh 5 and newer. Only the 1D and 2D mesh get faster with threads, and more than 8 gave nothing.
MAX_MESH_THREADS = 8

# Neither Palace nor Elmer (both FEM continuum solvers) can represent a literal ideal-conductor
# 3D volume - a PEC via is instead approximated with this fixed, very high but finite
# conductivity domain material. Matches the ad hoc "LOWLOSS" workaround already used in
# test_data/zeromargin/SG13G2_PEC_at_M1.xml. (openEMS, being FDTD, has no such limitation and
# uses a literal ideal-conductor volume for a PEC via instead - see gds2openEMS.)
PEC_VIA_EQUIVALENT_CONDUCTIVITY = 1e10

# PEC has no thermal properties - in an Elmer thermal model, PEC via/conductor volumes (and heat
# sources with a PEC target layer) use the values of pure copper at 300 K instead:
# thermal conductivity 401 W/m/K, density 8960 kg/m^3 (CRC Handbook of Chemistry and Physics)
PEC_THERMAL_EQUIVALENT = types.SimpleNamespace(
    name=f'{PEC_MATERIAL_NAME}_copper', eps=1.0, sigma=PEC_VIA_EQUIVALENT_CONDUCTIVITY,
    thermalcond=401.0, density=8960.0, thermaltablename="", thermaltable=None,
    thermal_xyz=(thermal_conductivity_spec(401.0),) * 3)


def _is_pec_material (materialname):
  """True if materialname is the reserved PEC_MATERIAL_NAME (case-insensitive), i.e. a
     Layer Material="..." that should bypass normal materials_list lookup entirely.
  Args:
      materialname (string): raw metal_layer.material value
  Returns:
      bool
  """
  return materialname is not None and materialname.strip().upper() == PEC_MATERIAL_NAME.upper()


class simulation_port:
  """
    port object
    for in-plane port, parameter target_layername is specified
    for via port, parameters from_layername and to_layername are specified for the metals above and below   
  """
  
  def __init__ (self, portnumber, voltage, port_Z0, source_layernum, target_layername=None, from_layername=None, to_layername=None, direction='x'):
    """create new simulation port

    Args:
        portnumber (int): port number
        voltage (float): port voltage, 0 if not excited
        port_Z0 (float): port impedance
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
        from_layername (string, optional): Start layer name for via port. Defaults to None.
        to_layername (string, optional): End layer name for via port. Defaults to None.
        direction (str, optional): port direction. Defaults to 'x'.
    """
    self.portnumber = portnumber
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername      # target layer where we create the port, if specified we create in-plane port
    self.from_layername  = from_layername         # layer on one end of via port, used if target_layername is None
    self.to_layername    = to_layername           # layer on other  end of via port
    self.direction  = direction

    # check if layer assignment matches specified direction
    via_port = ("Z" in direction.upper()) and (from_layername is not None) and (to_layername is not None)
    in_plane_port = ("X" in direction.upper() or "Y" in direction.upper()) and (target_layername is not None)
    if not (via_port or in_plane_port):
        print(f'ERROR: Port {portnumber} definition is invalid, port direction does not match from/to/target layer!')
        print('        Valid port configurations:')
        print('        direction x, -x- y, -y with target_layername')
        print('        direction z, -z with from_layername and to_layername')
        exit(1)
        
    
    self.port_Z0 = port_Z0
    self.voltage = voltage
    self.CSXport = None

  def set_CSXport (self, CSXport):
    """Not used for Palace
    """
    self.CSXport = CSXport  

  def __str__ (self):
    """Create string representation of port, useful for debugging
    Returns:
        string: string representation of polygon data
    """
    mystr = 'Port ' + str(self.portnumber) + ' voltage = ' + str(self.voltage) + ' GDS source layer = ' + str(self.source_layernum) + ' target layer = ' + str(self.target_layername) + ' direction = ' + str(self.direction)
    return mystr
  

class all_simulation_ports:
  """
  all simulation ports object, provides .ports (list), .portcount (int) and portlayers (list)
  """
  
  def __init__ (self):
      """Initialize new data structure that holds all port data
      """
      self.ports = []
      self.portcount = 0
      self.portlayers = []


  def add_port (self, port):
      """Add ports
      Args:
          port (simulation_port): simulation_port instance to be added
      """
      # check if we already have that port number in list
      existing = self.get_port_by_number(port.portnumber)
      if existing is not None:
        print(f'ERROR: Port {port.portnumber} already exists, check for duplicate port definitions!')
        exit(1)

      self.ports.append(port)
      self.portcount = len(self.ports)
      self.portlayers.append(port.source_layernum)


  def get_port_by_layernumber (self, layernum):   
      """Get port from layer number. Numbers are unique, one port per layer, so we have 1:1 mapping
      Args:
          layernum (int): layer number in layout
      Returns:
          simulation_port: port defined with that layer number
      """
      found = None
      for port in self.ports:
          if port.source_layernum == layernum:
              found = port
              break
      return found       
  

  def get_port_by_number (self, portnum):
      """Get simulation_port instance by port number
      Args:
          portnum (integer): port number used when creating port definition
      Returns:
          simulation_port: port to be found
      """
      found = None
      for port in self.ports:
          if port.portnumber == portnum:
              found = port
              break
      return found       


  def apply_layernumber_offset (self, offset):
      """Apply layer number offset to all ports
      Args:
          offset (int): offset
      """
      newportlayers = []    
      for port in self.ports:
          port.source_layernum = port.source_layernum + offset
          newportlayers.append(port.source_layernum)
      self.portlayers = newportlayers      


  def all_active_excitations (self):
    """Get all active port excitations, i.e. ports with voltage other than zero
    Returns:
        list of simulation_port: active port instances
    """

    numbers = []
    for port in self.ports:
        if abs(port.voltage) > 1E-6:
            # skip zero voltage ports for excitation
            # append as list, we need that for create_palace() function
            numbers.append([port.portnumber])
    return numbers

# ------------------------------------------------------------------------------------

class heatsource:
  """
    heat source object (volume in xy plane)
  """
  
  def __init__ (self, power , source_layernum, target_layername=None):
    """create new heat source

    Args:
        power (float): source power in Watt
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
    """
    self.type = 'source'
    self.power = power
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername        

  def __str__ (self):
    """Create string representation of heat source, useful for debugging
    Returns:
        string: string representation of heat source
    """
    mystr = f"Heatsource power = {self.power} W  GDS source layer = {self.source_layernum}  target layer = {self.target_layername}"
    return mystr


class constanttemp:
  """
    constant temperature boundary (volume in xy plane)
  """
  
  def __init__ (self, temp , source_layernum, target_layername=None):
    """create new heat source

    Args:
        temp (float): constant temperature of boundary
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
    """
    self.type = 'constanttemp'
    self.temp = temp
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername      # target layer where we create the port, if specified we create in-plane port

  def __str__ (self):
    """Create string representation, useful for debugging
    Returns:
        string: string representation 
    """
    mystr = f"constant temperature boundary T= {self.temp} K  GDS source layer = {self.source_layernum}  target layer = {self.target_layername}"
    return mystr


  

class all_thermal_objects:
  """
  all heat sources and constant temperature boundaries
  """
  
  def __init__ (self):
      """Initialize new data structure that holds all port data
      """
      self.objects = []
      self.layers = []

  def add_heatsource (self, heatsource):
      """Add heatsource
      Args:
          heatsource instance to be added
      """

      self._check_layer_unused(heatsource)
      self.objects.append(heatsource)
      self.layers.append(heatsource.source_layernum)


  def add_consttemp (self, constanttemp):
      """Add constant temperature boundary
      Args:
          constanttemp instance to be added
      """

      self._check_layer_unused(constanttemp)
      self.objects.append(constanttemp)
      self.layers.append(constanttemp.source_layernum)



  def _check_layer_unused (self, new_object):
      """A heat source or boundary is found by its GDS source layer, also in the names of the model and the result
      files, so a second one on the same layer would be left out of the model without a message."""
      for existing in self.objects:
          if existing.source_layernum == new_object.source_layernum:
              raise _thermal_setup_error(
                  f"GDS layer {new_object.source_layernum} is used by two thermal objects:\n"
                  f"   {existing}\n   {new_object}\n"
                  "Each heat source and each constant-temperature boundary needs its own GDS layer. "
                  "Draw the second shape on another layer, also where both have the same outline.")


  def get_object_by_layernumber (self, layernum):   
      """Get thermal object from layer number. Numbers are unique, one port per layer, so we have 1:1 mapping
      Args:
          layernum (int): layer number in layout
      Returns:
          thermal object defined with that layer number
      """
      found = None
      for object in self.objects:
          if object.source_layernum == layernum:
              found = object
              break
      return found       
  

# ------------------------------------------------------------------------------------

def get_layer_volumes (metals_list, layername):
    """return all volume dimtags for a given  layer name, preselect by z position and z height, then check name of gmsh entity

    Args:
        metals_list: metals list from stackup reader
        layername (string): layer name as used in XML stackup file

    Returns:
        list of dimtags: volumes for that layer name
    """
    # return all volume tags for a given  layer name, 
    # preselect by z position and z height, then check name of gmsh entity

    this_metal = metals_list.getbylayername(layername)
    
    # get volumes on this layer
    delta = 0.001
    layer_zmin = this_metal.zmin - delta/2
    layer_zmax = this_metal.zmax + delta/2
        
    # This returns the list of volumes inside
    volumes_in_bounding_box = gmsh.model.getEntitiesInBoundingBox(-math.inf,-math.inf,layer_zmin,math.inf,math.inf,layer_zmax,3)
    volume_on_layer_list = []
    for volume in volumes_in_bounding_box:
        name_assigned = gmsh.model.getEntityName(dim=3,tag=volume[1])
        if name_assigned == layername:
            volume_on_layer_list.append(volume)
    return  volume_on_layer_list



def get_layer_sheets (metals_list, layername):
    """return all 2D dimtags for a given  layer name, preselect by z position and z height, then check name of gmsh entity

    Args:
        metals_list: metals list from stackup reader
        layername (string): layer name as used in XML stackup file

    Returns:
        list of dimtags: surfaces for that layer name
    """

    this_metal = metals_list.getbylayername(layername)
    
    # get volumes on this layer
    delta = 0.001
    layer_zmin = this_metal.zmin - delta/2
    layer_zmax = this_metal.zmin + delta/2  # expect sheet resistors at zmin!
        
    # This returns the list of sheets inside
    sheets_in_bounding_box = gmsh.model.getEntitiesInBoundingBox(-math.inf,-math.inf,layer_zmin,math.inf,math.inf,layer_zmax,2)
    sheets_on_layer_list = []
    for sheet in sheets_in_bounding_box:
        name_assigned = gmsh.model.getEntityName(dim=2,tag=sheet[1])
        if name_assigned == layername:
            sheets_on_layer_list.append(sheet)
    return  sheets_on_layer_list


def _polygon_signed_area (points):
    """Signed area of a closed polygon (shoelace formula). Sign indicates winding
    direction; loops that wind opposite to their enclosing loop are holes.
    """
    area = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def _split_selftouching_polygon (points, precision=6):
    """Split a possibly self-touching "keyhole" polygon into simple loops.

    A polygon boolean result that is not simply-connected (has holes, or consists of
    several disjoint pieces) is commonly encoded as a single closed point sequence
    that revisits an existing vertex, using a zero-width bridge to connect the
    separate boundaries. This cuts the sequence apart at every revisited vertex,
    recursively, until every resulting loop has no repeated points.

    Args:
        points (list of (float,float)): polygon vertices, implicitly closed
        precision (int, optional): decimal digits used to compare vertex coordinates

    Returns:
        list of list of (float,float): simple loops, each with at least 3 points
    """

    def split (pts):
        seen = {}
        for i, p in enumerate(pts):
            key = (round(p[0], precision), round(p[1], precision))
            if key in seen:
                j = seen[key]
                loop = pts[j:i]
                remainder = pts[:j] + pts[i:]
                result = []
                if len(loop) >= 3:
                    result.extend(split(loop))
                if len(remainder) >= 3:
                    result.extend(split(remainder))
                return result
            seen[key] = i
        return [pts] if len(pts) >= 3 else []

    return split(list(points))


def _build_plane_surface (loop_points, zposition, meshseed):
    """Build a single simple (non-self-touching) gmsh plane surface from a point loop.

    Returns:
        (int,int): dimtag (2, surfacetag) of the created surface
    """
    vertextaglist = [gmsh.model.occ.addPoint(x, y, zposition, meshseed, -1) for (x, y) in loop_points]

    linetaglist = []
    numvertices = len(vertextaglist)
    for v in range(numvertices):
        pt_start = vertextaglist[v]
        pt_end = vertextaglist[(v + 1) % numvertices]
        linetaglist.append(gmsh.model.occ.addLine(pt_start, pt_end, -1))

    curvetag = gmsh.model.occ.addCurveLoop(linetaglist, tag=-1)
    surfacetag = gmsh.model.occ.addPlaneSurface([curvetag], tag=-1)
    return (2, surfacetag)


def create_surfaces_from_polygon (poly, zposition, meshseed):
    """Create one or more gmsh plane surfaces from a polygon, at the given z position.

    Handles self-touching "keyhole" polygons (see `_split_selftouching_polygon`): the
    point sequence is split into
    simple loops, loops are grouped by winding direction (holes wind opposite to the
    boundary/boundaries that contain them, so whichever group has the larger total
    area is the outer boundary), and any holes are cut out of the outer boundaries
    with an OCC boolean. This also correctly handles a polygon record that is
    actually several disjoint pieces bridged together, without a real hole: the
    "hole" group is then empty and each piece just becomes its own surface.

    Returns:
        list of int: tags of the created surfaces (dim=2). Usually a single tag;
        more than one only if the polygon consists of several disjoint pieces.
    """

    points = list(zip(poly.pts_x, poly.pts_y))
    loops = _split_selftouching_polygon(points)

    if len(loops) <= 1:
        # common case: already a simple polygon, nothing to split
        _, tag = _build_plane_surface(points, zposition, meshseed)
        return [tag]

    add_dimtags = []
    subtract_dimtags = []
    for loop_points in loops:
        area = _polygon_signed_area(loop_points)
        if abs(area) < 1e-9:
            continue  # degenerate sliver introduced by the split, ignore
        dimtag = _build_plane_surface(loop_points, zposition, meshseed)
        (add_dimtags if area > 0 else subtract_dimtags).append((dimtag, area))

    # whichever winding direction has the larger total area is the outer boundary
    add_area = sum(abs(a) for _, a in add_dimtags)
    subtract_area = sum(abs(a) for _, a in subtract_dimtags)
    if subtract_area > add_area:
        add_dimtags, subtract_dimtags = subtract_dimtags, add_dimtags

    add_dimtags = [dimtag for dimtag, _ in add_dimtags]
    subtract_dimtags = [dimtag for dimtag, _ in subtract_dimtags]

    if not subtract_dimtags:
        return [tag for (_, tag) in add_dimtags]

    cut_result, _ = gmsh.model.occ.cut(add_dimtags, subtract_dimtags)
    return [tag for (_, tag) in cut_result]


def _bucket_by_fill_factor (tag_fillfactor_pairs, tolerance=0.20):
    """Group via volumes with similar fill factor, so each group can share one material.

    A new bucket starts when a value is more than `tolerance` below the bucket's highest
    member (not the previous member, which would let a slow descent drift arbitrarily far).

    Args:
        tag_fillfactor_pairs (list of (int, float)): gmsh volume tag and its fill factor
        tolerance (float, optional): relative bucket width. Defaults to 0.20.

    Returns:
        list of dict: [{"tags": [...], "mean_fill_factor": float}, ...], highest fill factor first
    """
    buckets = []
    for tag, fill_factor in sorted(tag_fillfactor_pairs, key=lambda pair: pair[1], reverse=True):
        if not buckets or fill_factor < buckets[-1][0][1] * (1 - tolerance):
            buckets.append([])
        buckets[-1].append((tag, fill_factor))

    return [{"tags": [tag for tag, _ in bucket],
             "mean_fill_factor": sum(ff for _, ff in bucket) / len(bucket)} for bucket in buckets]


def find_stacked_edges (curves, tolerance):
    """Horizontal straight edges of conductors that lie on one vertical plane with edges at other heights.

    Where several layers have their edges on the same line in x/y (e.g. an octagon drawn identically on Metal3,
    TopMetal1 and TopMetal2), all mesh points on these edges lie in one vertical plane. With the coarse mesh of
    a thermal model (no edge refinement), nothing breaks that plane, and Delaunay leaves flat tetrahedra of zero
    volume in the dielectric between the stacked edges (gds2palace issue 131), at axis-parallel and 45 degree
    edges alike. A single conductor face has two edges on its line (bottom and top), so an edge counts as stacked
    when the edges on its line that overlap it lie at three or more different heights.

    Args:
        curves (list of (tag, (x0, y0, z0), (x1, y1, z1))): straight curves, given by their end points
        tolerance (float): two edges are on the same line, and two heights are the same, within this distance

    Returns:
        dict: {tag: z span of the edges on its line that overlap it} for the stacked edges
    """
    edges = []
    for tag, p0, p1 in curves:
        (x0, y0, z0), (x1, y1, z1) = p0, p1
        length = math.hypot(x1 - x0, y1 - y0)
        if abs(z1 - z0) > tolerance or length <= tolerance:
            continue   # vertical edge or a point
        # one direction per line, as an angle from 0.3 to 0.3 + pi: edges on one line that differ by rounding
        # would land on both ends of the range at the wrap, so it is at an angle that layouts don't use
        # (17 degrees), not at 0 or 90 degrees
        direction = (math.atan2(y1 - y0, x1 - x0) - 0.3) % math.pi + 0.3
        dx, dy = math.cos(direction), math.sin(direction)
        edges.append({'tag': tag, 'direction': direction, 'offset': dx * y0 - dy * x0,
                      'd': (dx, dy), 'points': ((x0, y0), (x1, y1)), 'z': (z0 + z1) / 2})

    def runs (items, key, gap):
        """items sorted by key, split where the key jumps by more than gap"""
        items = sorted(items, key=key)
        result = []
        for item in items:
            if result and key(item) - key(result[-1][-1]) <= gap:
                result[-1].append(item)
            else:
                result.append([item])
        return result

    def same_line_overlap (edge, other):
        """length of the part of other on edge's line (both end points within the tolerance) that overlaps edge"""
        (dx, dy), ((x0, y0), (x1, y1)) = edge['d'], edge['points']
        if any(abs((px - x0) * dy - (py - y0) * dx) > tolerance for px, py in other['points']):
            return 0
        s = sorted((0, (x1 - x0) * dx + (y1 - y0) * dy))
        t = sorted((px - x0) * dx + (py - y0) * dy for px, py in other['points'])
        return min(s[1], t[1]) - max(s[0], t[0])

    # candidates: about the same direction and offset (loose, rounding of rebuilt edges), then exact per pair
    stacked = {}
    for same_direction in runs(edges, lambda edge: edge['direction'], 1e-4):
        for group in runs(same_direction, lambda edge: edge['offset'], 10 * tolerance):
            if len(group) < 3 or len({round(edge['z'] / tolerance) for edge in group}) < 3:
                continue
            for edge in group:
                z = [other['z'] for other in group if same_line_overlap(edge, other) > tolerance]
                if len({round(value / tolerance) for value in z}) >= 3:
                    stacked[edge['tag']] = max(z) - min(z)
    return stacked


def distance_to_segments_xy (point, segments):
    """Distance in x/y from a point to the nearest of some line segments, heights ignored (e.g. from a zero-volume
    element in the oxide to stacked conductor edges, find_stacked_edges()).

    Args:
        point ((x, y, ...)): the point; only x and y are used
        segments (list of ((x0, y0, ...), (x1, y1, ...))): the segments, given by their end points

    Returns:
        float: the distance, or infinity without segments
    """
    if not segments:
        return math.inf
    ends = np.asarray([(p0[0], p0[1], p1[0], p1[1]) for p0, p1 in segments], dtype=float)
    start, direction = ends[:, :2], ends[:, 2:] - ends[:, :2]
    offset = np.asarray(point[:2], dtype=float) - start
    length2 = np.einsum('ij,ij->i', direction, direction)
    t = np.clip(np.einsum('ij,ij->i', offset, direction) / np.where(length2 > 0, length2, 1), 0, 1)
    return float(np.min(np.hypot(*(offset - t[:, None] * direction).T)))


def add_metal_volumes (allpolygons, metals_list, meshseed=0):
    """Add drawn geometries from layout layers to gmsh as 3D volumes

    Args:
        allpolygons (all_polygons_list): instance of all_polygons_list from reading GDSII
        metals_list (_type_): instance of metals_list from reading stackup XML file
        meshseed (float, optional): Mesh seed to apply at polygon vertices. Defaults to 0.

    Returns:
        list of created 3D dimtags, list of created sheet dimtags,
        dict {via volume tag: fill factor of the via polygon it was extruded from}
    """

    metal_dimtags_created_3D = []
    metal_dimtags_created_sheetlayer = []
    via_fill_factor_by_tag = {}

    # We might have one layout polygon mapped to multiple layers in stackup, for special use cases in MIM etc
    # We then have multiple entries in the XML that share the same layer number
    # For that special case, get ALL metals from technology file for that same polygon
    polygons_by_layer = {}
    for poly in allpolygons.polygons:
        for metal_layer in metals_list.getallbylayernumber(poly.layernum) or []:
            polygons_by_layer.setdefault(id(metal_layer), []).append(poly)

    def extrude (surfacetags, metal_layer, fill_factor):
        for surfacetag in surfacetags:
            out = gmsh.model.occ.extrude([(2, surfacetag)], 0, 0, metal_layer.thickness)
            tag = out[1][1]
            # set name of metal layer to extruded volume, we also use that to identify the volumes later
            gmsh.model.setEntityName(dim=3, tag=tag, name=metal_layer.name)
            metal_dimtags_created_3D.append((3, tag))
            if metal_layer.is_via or fill_factor != 1.0:
                # conductors: only the blocks of coarse devices in thermal models
                via_fill_factor_by_tag[tag] = fill_factor

    shared_outlines = _layers_with_shared_outlines([m for m in metals_list.metals if id(m) in polygons_by_layer])

    for metal_layer in metals_list.metals:
        polygons = polygons_by_layer.get(id(metal_layer), [])
        if not polygons:
            continue
        if metal_layer.is_sheet:
            for poly in polygons:
                # usually a single surface; more than one if the polygon is a self-touching
                # "keyhole" shape (a hole, or several disjoint pieces bridged together)
                for surfacetag in create_surfaces_from_polygon(poly, metal_layer.zmin, meshseed):
                    gmsh.model.setEntityName(dim=2, tag=surfacetag, name=metal_layer.name)
        elif metal_layer.thickness <= 0:
            continue
        elif metal_layer.is_via:
            # vias: one volume per polygon, no merge
            for poly in polygons:
                extrude(create_surfaces_from_polygon(poly, metal_layer.zmin, meshseed), metal_layer, poly.fill_factor)
        else:
            # Conductors: the shapes of a layer are merged in 2D, then extruded. An OCC fuse of the extruded volumes
            # gives the same bodies, but gmsh's work after each boolean grows with the whole model: on a 1.6 mm
            # chip a layer's fuse took about 100 s in the full model, 3 s alone. Shapes with their own fill factor
            # (the blocks of coarse devices) stay separate volumes, so that they keep it.
            solid = [poly for poly in polygons if poly.fill_factor == 1.0]
            for poly in polygons:
                if poly.fill_factor != 1.0:
                    extrude(create_surfaces_from_polygon(poly, metal_layer.zmin, meshseed), metal_layer, poly.fill_factor)
            if solid:
                from shapely import set_precision, unary_union
                # snapped to the geometry tolerance (1 nm in um, the GDSII grid): shapes that meet only within
                # rounding (1.8e-15 apart) are joined, as the OCC fuse joined them within its tolerance; otherwise
                # two bodies of one layer would share a face
                grid = gmsh.option.getNumber("Geometry.Tolerance")
                merged = unary_union([set_precision(util_gds_reader.polygon_shape(poly), grid) for poly in solid])
                if metal_layer.name in shared_outlines:
                    merged = unary_union(_without_cut_points(merged, 1.5 * grid))
                for part in _shapely_polygons(merged):
                    surfacetag = _plane_surface_with_holes(part, metal_layer.zmin, meshseed)
                    if surfacetag is not None:
                        extrude([surfacetag], metal_layer, 1.0)

    gmsh.model.occ.synchronize()

    # Get tags of sheet metals (resistors)
    for metal_layer in metals_list.metals:
        if metal_layer.is_sheet:
            layername = metal_layer.name
            sheet_on_layer_list = get_layer_sheets(metals_list, layername)
            metal_dimtags_created_sheetlayer.extend(sheet_on_layer_list)

    return metal_dimtags_created_3D, metal_dimtags_created_sheetlayer, via_fill_factor_by_tag


def _shapely_polygons (shape):
    """The polygons of a shapely geometry (Polygon, MultiPolygon or GeometryCollection), collinear points removed"""
    if shape.is_empty:
        return []
    if shape.geom_type == 'Polygon':
        simple = shape.simplify(0)
        if simple.geom_type != 'Polygon':
            return _shapely_polygons(simple)
        return [simple] if simple.area > 0 else []
    return [part for geom in getattr(shape, 'geoms', []) for part in _shapely_polygons(geom)]


def _layers_with_shared_outlines (metal_layers):
    """Names of the drawn dielectric layers that lie beside, on or under a conductor, and of these conductors: the
    conformal passivation around TopMetal2 is made from the outline of TopMetal2, and both must stay the same line."""
    solids = [m for m in metal_layers if not m.is_sheet and not m.is_via and m.thickness > 0]
    names = set()
    for drawn in (m for m in solids if m.is_dielectric):
        for conductor in (m for m in solids if not m.is_dielectric):
            if drawn.zmin <= conductor.zmax and conductor.zmin <= drawn.zmax:
                names |= {drawn.name, conductor.name}
    return names


def _without_cut_points (shape, tolerance):
    """The shape without the points that cutting it into pieces has left on its edges. The GDSII reader cuts shapes
    with holes, and the cut points are rounded to the GDSII grid: on a slanted edge they lie up to 0.7 nm beside it.
    Two layers with the same outline are cut at different places, so the outlines overlapped and left gaps in places.
    Every ring starts at its lowest left point, a real corner: so the same ring gives the same result in both layers."""
    from shapely import get_parts
    from shapely.geometry import LinearRing, Polygon

    def clean (ring):
        coords = list(ring.coords)[:-1]
        first = coords.index(min(coords))
        # not preserve_topology: that one keeps every point of a ring with few corners
        return LinearRing(coords[first:] + coords[:first]).simplify(tolerance, preserve_topology=False)

    cleaned = []
    for part in get_parts(shape):
        if part.geom_type == 'Polygon':
            polygon = Polygon(clean(part.exterior), [clean(ring) for ring in part.interiors])
            cleaned.append(polygon if polygon.is_valid else part)
    return cleaned


def _plane_surface_with_holes (polygon, zposition, meshseed):
    """One gmsh plane surface from a shapely polygon with holes, without a boolean. All loops run counterclockwise:
    the face is the same either way, but OCC's mass of a face with a clockwise hole adds the hole's area instead of
    subtracting it (gmsh 4.15.2), and the via fill factors and checks read volumes with getMass().

    Returns:
        int: the surface tag
    """
    from shapely.geometry.polygon import orient
    polygon = orient(polygon, 1.0)
    tolerance = gmsh.option.getNumber("Geometry.Tolerance")

    def distinct (coords):
        # the union can leave two vertices that differ only by rounding (5.835000000000001 and 5.835): OCC can't
        # make a line between them. The OCC fuse merged such points within the geometry tolerance; so do we.
        kept = []
        for x, y in coords[:-1]:
            if not kept or math.hypot(x - kept[-1][0], y - kept[-1][1]) > tolerance:
                kept.append((x, y))
        while len(kept) > 1 and math.hypot(kept[0][0] - kept[-1][0], kept[0][1] - kept[-1][1]) <= tolerance:
            kept.pop()
        return kept

    def loop (points_xy):
        points = [gmsh.model.occ.addPoint(x, y, zposition, meshseed, -1) for x, y in points_xy]
        lines = [gmsh.model.occ.addLine(points[k], points[(k + 1) % len(points)], -1) for k in range(len(points))]
        return gmsh.model.occ.addCurveLoop(lines, tag=-1)

    exterior = distinct(list(polygon.exterior.coords))
    if len(exterior) < 3:
        return None
    loops = [loop(exterior)]
    for ring in polygon.interiors:
        hole = distinct(list(ring.coords)[::-1])
        if len(hole) >= 3:
            loops.append(loop(hole))
    return gmsh.model.occ.addPlaneSurface(loops, tag=-1)
    


def skin_layer_depths (metals_list, materials_list, fmax, unit):
    """Depths of the skin layers per conductor layer, for settings['conductor_model'] = 'solve_inside_skin':
    about 0.4 and 1 skin depth at the highest frequency.

    Args:
        metals_list, materials_list: from stackup reader
        fmax (float): highest simulation frequency in Hz
        unit (float): drawing unit in m

    Returns:
        dict {layername: sorted list of depths}, only layers that get at least one skin layer, and
        dict {layername: note}, why a layer gets fewer or no skin layers (printed by
        add_conductor_skin_cores() if the layer has polygons). Depths are measured from the conductor
        surface inward, in drawing units.
    """
    depths_by_layer, notes_by_layer = {}, {}
    for metal in metals_list.metals:
        if not metal.is_metal or metal.thickness <= 0:
            continue
        if _is_pec_material(metal.material):
            continue
        material = materials_list.get_by_name(metal.material)
        if material is not None and material.sigma > 1e8:
            # above any real metal (silver: 6.3e7 S/m at 20 C, CRC Handbook): a stand-in for a perfect conductor,
            # e.g. a ground plane, whose skin layers would be nanometres thin and only add badly shaped cells.
            notes_by_layer[metal.name] = f'conductivity {material.sigma:.3g} S/m is a perfect conductor stand-in'
            continue
        if material is None or material.sigma <= 0 or fmax <= 0:
            continue
        delta = 1 / math.sqrt(math.pi * fmax * 4e-7 * math.pi * material.sigma) / unit   # skin depth at fmax
        if metal.thickness < 4 * delta:
            # thinner than 4 skin depths at fmax: thin layers (in SG13G2 Metal1-Metal5 up to about 1 THz) gain little,
            # but their very thin skin layers (e.g. 0.09 um) cost much solver effort. Metal1 ground plane of
            # palace_line_viaport.py (100 GHz): R' about 1 % better at 2.6 x run time; D-band balun with skin layers in
            # Metal3-Metal5 (200 GHz): same result (Max|dS| 0.002), 55 instead of 37 GMRES iterations, 1.7 x run time.
            notes_by_layer[metal.name] = (f'thickness {metal.thickness:g} is less than 4 skin depths at the highest '
                                          f'frequency ({delta:.3g})')
            continue
        # tested: TopMetal2, 0.1 / 0.25 um up to 150 GHz
        depths = [round(0.4 * delta, 3), round(delta, 3)]
        # a core of at least a third of the thickness must remain; skip depths below the geometry tolerance
        usable = sorted({d for d in depths if 0.005 <= d <= metal.thickness / 3})
        if usable:
            depths_by_layer[metal.name] = usable
        dropped = sorted(set(depths) - set(usable))
        if dropped:
            notes_by_layer[metal.name] = (f'depths {dropped} not used (a core of at least 1/3 of the thickness '
                                          f'{metal.thickness:g} must remain, minimum depth 0.005)')
    return depths_by_layer, notes_by_layer


def add_conductor_skin_cores (allpolygons, metals_list, depths_by_layer, notes_by_layer=None, meshseed=0):
    """Add nested core volumes inside filled conductors, so that fragmenting splits each conductor into thin skin
    layers along all its faces plus a core. The mesh then has thin cells next to the conductor surface (where the
    skin effect needs them) without a fine mesh along the surface. All pieces keep the conductor layer name, so
    they end up in the same physical group and material.

    Core k is the layer's polygon outline offset inward by depth k (sharp corners kept), extruded from zmin + depth k
    to zmax - depth k. Call after add_metal_volumes(), not before: that function merges all shapes of a layer.

    Args:
        allpolygons: from gds reader
        metals_list: from stackup reader
        depths_by_layer (dict): {layername: sorted list of depths}, see skin_layer_depths()
        notes_by_layer (dict, optional): {layername: note}, see skin_layer_depths(), only for the report

    Returns:
        list of created 3D dimtags
    """
    from shapely.geometry import Polygon as ShapelyPolygon
    from shapely.validation import make_valid
    from shapely import unary_union

    notes_by_layer = notes_by_layer or {}
    created = []
    for metal in metals_list.metals:
        depths = depths_by_layer.get(metal.name)
        note = notes_by_layer.get(metal.name)
        if not depths and not note:
            continue
        shapes = []
        for poly in allpolygons.polygons:
            if int(poly.layernum) == int(metal.layernum) and len(poly.pts_x) >= 3:
                shapes.append(make_valid(ShapelyPolygon(list(zip(poly.pts_x, poly.pts_y)))))
        if not shapes:
            continue
        if not depths:
            print(f'No skin layers for {metal.name}: {note}')
            continue
        outline = unary_union(shapes)
        count = 0
        for depth in depths:
            core = outline.buffer(-depth, join_style='mitre').simplify(1e-4)
            parts = [core] if core.geom_type == 'Polygon' else [g for g in getattr(core, 'geoms', []) if g.geom_type == 'Polygon']
            for part in parts:
                if part.is_empty or part.area < depth * depth:
                    continue                     # tiny remainder of a narrow feature, not worth a separate core
                z = metal.zmin + depth
                outer = _build_plane_surface(list(part.exterior.coords)[:-1], z, meshseed)
                holes = [_build_plane_surface(list(ring.coords)[:-1], z, meshseed) for ring in part.interiors]
                surfaces = [outer]
                if holes:
                    surfaces, _ = gmsh.model.occ.cut([outer], holes)
                for surface in surfaces:
                    out = gmsh.model.occ.extrude([surface], 0, 0, metal.thickness - 2 * depth)
                    for dimtag in out:
                        if dimtag[0] == 3:
                            gmsh.model.setEntityName(dim=3, tag=dimtag[1], name=metal.name)
                            created.append(dimtag)
                            count += 1
        gmsh.model.occ.synchronize()
        print(f'Skin layers for {metal.name}: depths {depths} (drawing units), {count} core volume(s)' + (f'; {note}' if note else ''))
    return created


# Priority (stackup reader 1.11.0): where volumes overlap, the one with the higher Priority keeps the overlap.
# Overlaps closer than this (in drawing units) are touching faces, not overlaps.
_OVERLAP_TOLERANCE = 1e-6


def _boxes_overlap (a, b):
    """a, b: (xmin, ymin, zmin, xmax, ymax, zmax). True if they share a volume, not only a face."""
    return all(min(a[k + 3], b[k + 3]) - max(a[k], b[k]) > _OVERLAP_TOLERANCE for k in range(3))


def resolve_dielectric_overlaps (dielectrics_list, tags_created_3D, boxes):
    """Overlapping <Dielectric> boxes: the overlap is cut out of the one with the lower Priority. Two that overlap
    with the same Priority stop with an error, as before Priority existed (then the air box couldn't be built).
    boxes: name -> (xmin, ymin, zmin, xmax, ymax, zmax) of each dielectric's box. Updates tags_created_3D."""
    priority = {d.name: d.priority for d in dielectrics_list.dielectrics}
    names = [name for name in boxes if tags_created_3D.get(name)]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if priority[a] == priority[b] and _boxes_overlap(boxes[a], boxes[b]):
                print(f'ERROR: Dielectrics "{a}" and "{b}" overlap and have the same Priority ({priority[a]}). '
                      'Give the one that should fill the overlap a higher Priority in the stackup XML file.')
                exit(51)
    # highest first: a dielectric is cut by the shapes of all higher ones, which are final by then
    for name in sorted(names, key=lambda n: -priority[n]):
        higher = [n for n in names if priority[n] > priority[name] and _boxes_overlap(boxes[n], boxes[name])]
        tools = [(3, tag) for n in higher for tag in tags_created_3D.get(n, [])]
        if not tools:
            continue
        out, _ = gmsh.model.occ.cut([(3, tag) for tag in tags_created_3D[name]], tools, removeObject=True, removeTool=False)
        pieces = [tag for dim, tag in out if dim == 3]
        for tag in pieces:
            gmsh.model.setEntityName(dim=3, tag=tag, name=name)
        overlapping = ', '.join(f'"{n}" (Priority {priority[n]})' for n in higher)
        if pieces:
            tags_created_3D[name] = pieces
            print(f'Dielectric "{name}" (Priority {priority[name]}) overlaps {overlapping}: the overlap belongs to the higher Priority')
        else:
            del tags_created_3D[name]
            print(f'Dielectric "{name}" (Priority {priority[name]}) is completely inside {overlapping} and is left out')
    gmsh.model.occ.synchronize()


def resolve_dielectric_layer_priorities (dielectrics_list, metals_list, dielectric_tags_created_3D):
    """Drawn dielectric layers (<Layer Type="dielectric">) give way to a <Dielectric> with a higher Priority: the
    overlap is cut out of the drawn layer. With equal or lower Priority, the drawn layer wins as before (the
    dielectrics are cut by all drawn volumes later)."""
    drawn = {m.name: m.priority for m in metals_list.metals if m.is_dielectric}
    if not drawn:
        return
    stack = {d.name: d.priority for d in dielectrics_list.dielectrics}
    reported = set()
    for _, tag in gmsh.model.getEntities(3):
        name = gmsh.model.getEntityName(3, tag)
        if name not in drawn:
            continue
        bbox = gmsh.model.occ.getBoundingBox(3, tag)
        tools = [(3, t) for n, tags in dielectric_tags_created_3D.items() if stack.get(n, -math.inf) > drawn[name]
                 for t in tags if _boxes_overlap(bbox, gmsh.model.occ.getBoundingBox(3, t))]
        if not tools:
            continue
        out, _ = gmsh.model.occ.cut([(3, tag)], tools, removeObject=True, removeTool=False)
        for dim, piece in out:
            if dim == 3:
                gmsh.model.setEntityName(dim=3, tag=piece, name=name)
        if name not in reported:
            reported.add(name)
            print(f'Drawn dielectric layer "{name}" (Priority {drawn[name]}) gives way to dielectrics with a higher Priority where they overlap')
    gmsh.model.occ.synchronize()


def _overlap_class (name, layer_by_name, dielectric_names):
    """Order of the volumes when the names of overlapping pieces are restored after fragment(): the last one wins.
    <Dielectric>s and the air box first (they don't overlap anything by then), then drawn dielectric layers, then
    vias and conductors (always over dielectrics), each by Priority, at equal Priority a conductor over a via,
    then everything else (heat sources), as before. Equal keys keep their previous order (stable sort)."""
    layer = layer_by_name.get(name)
    if layer is None:
        return (-1, 0, 0) if name in dielectric_names else (2, 0, 0)
    if layer.is_dielectric:
        return (0, layer.priority, 0)
    return (1, layer.priority, 0 if layer.is_via else 1)


def create_box_with_meshseed (xmin,ymin,zmin,xmax,ymax,zmax, meshseed):
    """Create a box with given value for mesh seed
    Returns:
        tag of created volume (integer)
    """
    pt1 = gmsh.model.occ.addPoint(xmin, ymin, zmin, meshseed, -1)
    pt2 = gmsh.model.occ.addPoint(xmin, ymax, zmin, meshseed, -1)
    pt3 = gmsh.model.occ.addPoint(xmax, ymax, zmin, meshseed, -1)
    pt4 = gmsh.model.occ.addPoint(xmax, ymin, zmin, meshseed, -1)
    
    line1 = gmsh.model.occ.addLine(pt1,pt2,-1) 
    line2 = gmsh.model.occ.addLine(pt2,pt3,-1) 
    line3 = gmsh.model.occ.addLine(pt3,pt4,-1) 
    line4 = gmsh.model.occ.addLine(pt4,pt1,-1) 
    linetaglist = [line1, line2, line3, line4]

    # after creating the lines, we can create a curve loop and a surface 
    # to do so, we need the line segment numbers again
    curvetag   = gmsh.model.occ.addCurveLoop(linetaglist, tag=-1)
    surfacetag = gmsh.model.occ.addPlaneSurface([curvetag], tag=-1)    
    returnval  = gmsh.model.occ.extrude([(2,surfacetag)],0,0,zmax-zmin)
    volumetag = returnval[1][1]

    return volumetag


def margin_per_side (margin):
    """
    Dielectric oversize per side, from settings['margin'].

    :param margin: single value (all sides) or a list of 4 values [xmin, xmax, ymin, ymax], 0 or more
    :return: tuple (xmin, xmax, ymin, ymax)
    """
    if isinstance(margin, (list, tuple)):
        values = tuple(margin)
    else:
        values = (margin,) * 4

    valid = len(values) == 4
    for value in values:
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not value >= 0:
            valid = False
    if not valid:
        print('Error: expected margin to be a single value or a list of 4 values, all 0 or more:')
        print('[margin_xmin, margin_xmax, margin_ymin, margin_ymax]')
        print('but instead we have this: ', str(margin))
        exit(1)
    return values


def dielectric_box_xy (dielectric, allpolygons, margin):
    """
    Size of a dielectric in the xy plane. A dielectric with an outline (Boundary in the stackup) that is drawn in the
    layout has exactly the size of that outline. All others get the size of the layout plus the dielectric oversize.

    :param dielectric: dielectric layer from stackup reader
    :param allpolygons: from gds reader
    :param margin: (margin_xmin, margin_xmax, margin_ymin, margin_ymax)
    :return: x1, y1, x2, y2
    """
    if outline_is_drawn(dielectric, allpolygons):
        xmin, xmax, ymin, ymax = allpolygons.bounding_box.get_layer_bounding_box(int(dielectric.gdsboundary))
        return xmin, ymin, xmax, ymax
    xmin, xmax, ymin, ymax = allpolygons.get_bounding_box()
    return xmin - margin[0], ymin - margin[2], xmax + margin[1], ymax + margin[3]


def outline_is_drawn (dielectric, allpolygons):
    """True if the dielectric has an outline (Boundary in the stackup) and the layout has shapes on that layer."""
    return dielectric.gdsboundary is not None and int(dielectric.gdsboundary) in allpolygons.bounding_box.bounding_boxes


def dielectrics_in_layout (dielectrics_list, metals_list, allpolygons):
    """
    The dielectrics of the model, without those of chips that are not in the layout. A stackup with several chips can be
    used for a layout that shows only some of them. Without this, the dielectrics of the missing chip would get the size
    of the whole model, as their outlines (Boundary in the stackup) are missing, and fill the place of the others.

    A chip is what stands on one dielectric (Reference in the stackup). It is left out if none of its outlines and none
    of its layers are drawn, and if it is in the place of another dielectric: at the same height, with the same Priority.

    :param dielectrics_list: from stackup reader, not changed
    :param metals_list: from stackup reader
    :param allpolygons: from gds reader
    :return: (dielectrics_list for the model, list of lines to print)
    """
    dielectrics = dielectrics_list.dielectrics
    by_name = {element.name: element for element in metals_list.metals}
    by_name.update({dielectric.name: dielectric for dielectric in dielectrics})
    missing = {d.name for d in dielectrics if d.gdsboundary is not None and not outline_is_drawn(d, allpolygons)}

    def below (element):
        # names of the dielectric or layer itself and of everything it stands on
        names = []
        while element is not None and element.name not in names:
            names.append(element.name)
            element = by_name.get(element.reference)
        return names

    def same_place (a, b):
        return min(a.zmax, b.zmax) - max(a.zmin, b.zmin) > 1e-6 and getattr(a, 'priority', 0) == getattr(b, 'priority', 0)

    left_out, lines = set(), []
    for root in dielectrics:
        target = by_name.get(root.reference)
        if root.name not in missing or root.name in left_out or target is None or target.name in missing:
            continue
        chip = [d for d in dielectrics if root.name in below(d)]
        chip_names = {d.name for d in chip}
        layers = [m for m in metals_list.metals if root.name in below(m)]
        layers += [m for d in chip for m in getattr(d, 'metals_inside', [])]
        if (chip_names <= missing
                and not any(int(m.layernum) in allpolygons.bounding_box.bounding_boxes for m in layers)
                and any(same_place(d, other) for d in chip for other in dielectrics if other.name not in chip_names)):
            left_out |= chip_names
            names = ', '.join(d.name for d in chip)
            numbers = ', '.join(dict.fromkeys(layer_text(int(d.gdsboundary)) for d in chip))
            lines.append(f'Not in this layout, left out of the model: {names} (nothing is drawn on outline layer {numbers})')

    if not left_out:
        return dielectrics_list, lines

    result = copy.copy(dielectrics_list)
    result.dielectrics = [copy.copy(d) for d in dielectrics if d.name not in left_out]
    for d in result.dielectrics:
        d.is_top, d.is_bottom = False, False
    max(result.dielectrics, key=lambda d: d.zmax).is_top = True
    min(result.dielectrics, key=lambda d: d.zmin).is_bottom = True
    return result, lines


def add_dielectrics (materials_list, dielectrics_list, gds_layers_list, allpolygons, margin, air_around, refined_cellsize, add_airbox=True):
    """
    Add dielectric layers (these extend through simulation area and have no polygons in GDSII)
    
    :param materials_list: from stackup reader
    :param dielectrics_list: from stackup reader
    :param gds_layers_list: from gds reader
    :param allpolygons: from gds reader
    :param margin: spacing to add from metal bounding box to dielectric boundary, per side:
        (margin_xmin, margin_xmax, margin_ymin, margin_ymax) from margin_per_side(). Not added to an outline drawn
        in the layout, see dielectric_box_xy()
    :param air_around: air margin between dielectric and simulation boundary. Can be float or a list of 6 float values
        [air_xmin, air_xmax, air_ymin, air_ymax, air_zmin, air_zmax]. A value of 0 on a given side is allowed and
        places the simulation boundary flush with the dielectric/metal stack on that side.
    :param refined_cellsize: refined_cellsize parameter set by user
    """    
# 

    # Store tags of created geometries, key is layer name
    tags_created_3D = {}

    # meshseed is not relevant because we create a mesh later from distance to metal edges
    meshseed = 0

    # largest dimensions of dielectrics, across all stackups in multi-chip models
    overall_xmin = math.inf
    overall_ymin = math.inf
    overall_xmax = -math.inf
    overall_ymax = -math.inf

    # air_around can be specified as single value or array, check what we have here
    if isinstance(air_around, list):
        if len(air_around)==6:
            air_xmin = air_around[0]
            air_xmax = air_around[1]
            air_ymin = air_around[2]
            air_ymax = air_around[3]
            air_zmin = air_around[4]
            air_zmax = air_around[5]
        else:
            print('Error: expected air_around to be a single value or a list of 6 values:')
            print('[air_xmin, air_xmax, air_ymin, air_ymax, air_zmin, air_zmax]')
            print('but instead we have this: ', str(air_around))    
            exit(1)
    else:
        # all the same
        air_xmin = air_xmax = air_ymin = air_ymax = air_zmin = air_zmax = air_around


    # check if we have at least one dielectric layer in stackup
    if len(dielectrics_list.dielectrics) == 0:
        print('ERROR: There are no dielectric layers defined in "ELayers > Dielectrics" section of XML stackup file. Aborting now.')
        exit(1)


    # dielectrics from stackup
    dielectric_boxes = {}
    for dielectric in dielectrics_list.dielectrics:

        # get CSX material object for this dielectric layer
        dielectricname = dielectric.name
        
        # tag managment: get list of tags for this materialname
        if dielectricname in tags_created_3D.keys():
            layer_tags_3D = tags_created_3D[dielectricname]                   
        else:
            layer_tags_3D = []
            tags_created_3D[dielectricname] = layer_tags_3D 


        # xy dimensions of dielectric boxes from stackup
        if dielectric.gdsboundary is not None and not outline_is_drawn(dielectric, allpolygons):
            print(f'WARNING: Dielectric "{dielectric.name}": no shapes were read on its Boundary layer '
                  f'{layer_text(int(dielectric.gdsboundary))}, so it gets the size of the whole model. Draw its outline on '
                  f'that layer and give read_gds() gds_boundary_layers=dielectrics_list.get_boundary_layers().')
        x1, y1, x2, y2 = dielectric_box_xy(dielectric, allpolygons, margin)

        overall_xmin = min(overall_xmin, x1)
        overall_ymin = min(overall_ymin, y1)
        overall_xmax = max(overall_xmax, x2)
        overall_ymax = max(overall_ymax, y2)

        # now that we have a material, add the dielectric body (substrate, oxide etc)
    
        box_tag = create_box_with_meshseed (x1, y1, dielectric.zmin, x2, y2, dielectric.zmax, meshseed)
        gmsh.model.setEntityName(dim=3,tag=box_tag, name= dielectricname)
        tags_created_3D[dielectricname].append(box_tag)
        dielectric_boxes[dielectricname] = (x1, y1, dielectric.zmin, x2, y2, dielectric.zmax)

    # overlapping dielectrics: the higher Priority keeps the overlap
    resolve_dielectric_overlaps(dielectrics_list, tags_created_3D, dielectric_boxes)


    # identify airbox
    tool_tags = []
    for key in tags_created_3D.keys():
        if key != 'airbox':
            tags = tags_created_3D[key]
            for tag in tags:
                tool_tags.append((3,tag))
    

    # Fragment dielectrics to clean up touching surfaces, tags will not change here
    _, geom_map = gmsh.model.occ.fragment(tool_tags, [])   
    gmsh.model.occ.synchronize()


    airbox_bounds = None

    if add_airbox:
        # add surrounding air box
        x1 = overall_xmin - air_xmin
        y1 = overall_ymin - air_ymin
        x2 = overall_xmax + air_xmax
        y2 = overall_ymax + air_ymax

        if len(dielectrics_list.dielectrics)>0:
            # we have at least one dielectric
            z1 = math.inf
            z2 = -math.inf
            for dielectric in dielectrics_list.dielectrics:
                z1 = min(z1, dielectric.zmin)
                z2 = max(z2, dielectric.zmax)
            z1 = z1 - air_zmin
            z2 = z2 + air_zmax
        else:
            # we have no dielectrics, get zmin/zmax from gds layers
            z1 = math.inf
            z2 = -math.inf
            for gds_layer in gds_layers_list.metals:
                z1 = min(z1, gds_layer.zmin)
                z2 = max(z2, gds_layer.zmin)
            z1 = z1 - air_zmin  
            z2 = z2 + air_zmax

            # we have no dielectrics, but we need to get get xy size of drawing
            x1 = allpolygons.get_xmin() - air_xmin
            y1 = allpolygons.get_ymin() - air_ymin
            x2 = allpolygons.get_xmax() + air_xmax
            y2 = allpolygons.get_ymax() + air_ymax

        # remember the 6 target boundary coordinates - used later to classify the true
        # exterior faces of the simulation domain by geometric plane position, since a
        # zero-margin side means that side's exterior face won't belong to the airbox
        # volume's own face loop (see boundary-condition classification further below)
        airbox_bounds = {'xmin': x1, 'xmax': x2, 'ymin': y1, 'ymax': y2, 'zmin': z1, 'zmax': z2}

        box_tag = gmsh.model.occ.addBox(x1,y1,z1,x2-x1,y2-y1,z2-z1)
        
        # apply a boolean difference to create the "airbox minus others" shape:
        try:
            out = gmsh.model.occ.cut([(3, box_tag)], tool_tags, -1, removeTool=False)
            # the airbox can be more than one volume: without air on any of the four sides, the dielectrics
            # reach all side walls and cut it into the air below and the air above the stack. Every piece is
            # the airbox, so that all of them get the air material
            airbox_tags = [tag for dim, tag in out[0] if dim == 3]
            for box_tag in airbox_tags:
                gmsh.model.setEntityName(dim=3,tag=box_tag, name= 'airbox')
            gmsh.model.occ.synchronize()
        except:
            print('Error when processing dieelectrics to create surrounding airbox.')
            print('  One reason can be overlapping dielectrics in XML stackup file, that is not allowed.')    
            print('  However, it is possible to define inserted dielectric material in the layers section of the XML file,')
            print('  which must then be drawn on the assigned GDSII layer. One example is localized backside etching, as shown below:')
            print('  <Layer Name="LBE" Type="dielectric" Zmin="-183.75" Zmax="0" Material="AIR" Layer="157"/>')
            exit(51)

        tags_created_3D['airbox'] = airbox_tags

    return tags_created_3D, airbox_bounds



def port_number_from_group (groupname):
    """Port number from a port's physical group name: P4 (single shape), P4_2, P4_3 (more elements of port 4)."""
    return int(groupname[1:].split('_')[0])


VIA_PORT_TUBE_RATIO = 0.1   # short side / long side of a via port shape above which the port is a tube


def via_port_is_tube (size_x, size_y):
    """A via port shape drawn as a line gives one vertical port sheet. A shape with area, whose short
    side is more than VIA_PORT_TUBE_RATIO of its long side, gives a tube: the four side walls of its
    bounding box as one multielement port.

    Args:
        size_x (float): size of the shape's bounding box in x
        size_y (float): size of the shape's bounding box in y

    Returns:
        bool: True for a tube port
    """
    long_side = max(size_x, size_y)
    return long_side > 0 and min(size_x, size_y) > VIA_PORT_TUBE_RATIO * long_side


def add_ports (allpolygons, metals_list, simulation_ports, meshseed = 0):
    """Add ports from special port layers to gmsh

    Args:
        allpolygons (all_polygons_list): from gds reader
        metals_list (metal_layers_list): from XML stackup reader
        simulation_ports (all_simulation_ports): all simulation ports object, provides .ports (list), .portcount (int) and portlayers (list)
        meshseed (float, optional): Mesh see at polygon edges. Defaults to 0.

    Returns:
       list of port dimtags, struct with port details
    """

    tags_created_2D = {}

    # data structure that we write to Palace output directory with information about port Z0 and port dimensions
    all_port_information = []

    # add geometries on metal and via layers
    for poly in allpolygons.polygons:
        # each poly knows its layer number
        # get material name for poly, by using metal information from stackup
        metal = metals_list.getbylayernumber (poly.layernum)
        if metal is None: # this layer does not exist in XML stackup
            # found a layer that is not defined in stackup from XML, check if used for ports
            if poly.layernum in simulation_ports.portlayers:
                # mark polygon for special handling in meshing
                poly.is_port = True 

                # find port definition for this GDSII source layer number
                port = simulation_ports.get_port_by_layernumber(poly.layernum)
                if port is not None:

                    portnum = port.portnumber
                    xmin = poly.xmin
                    xmax = poly.xmax
                    ymin = poly.ymin
                    ymax = poly.ymax

                    # each face is one port surface: corner points, length, width and bounding box
                    faces = []

                    # port z coordinates are different between in-plane ports and via ports
                    if port.target_layername is not None:
                        # in-plane port   
                        port_metal = metals_list.getbylayername(port.target_layername)
                        zmin = port_metal.zmin
                        zmax = port_metal.zmin # port has zero thickness

                        # port information that we write to Palace output directory
                        if 'X' in port.direction.upper():
                            length = xmax-xmin
                            width  = ymax-ymin
                        else:    
                            length = ymax-ymin
                            width  = xmax-xmin

                        # rectangle in xy plane
                        corners = [(xmin, ymin, zmin), (xmin, ymax, zmin), (xmax, ymax, zmin), (xmax, ymin, zmin)]
                        faces.append((corners, length, width, (xmin, xmax, ymin, ymax), False))

                    else:
                       # via port 
                       from_metal = metals_list.getbylayername(port.from_layername)
                       to_metal   = metals_list.getbylayername(port.to_layername)

                       if to_metal is None:
                          print('[ERROR] Invalid layer ' , port.to_layername, ' in port definition, not found in XML stackup file!')
                          sys.exit(1)                             
                       if from_metal is None:
                          print('[ERROR] Invalid layer ' , port.from_layername, ' in port definition, not found in XML stackup file!')
                          sys.exit(1)                             

                       if from_metal.zmin < to_metal.zmin:
                           lower = from_metal
                           upper = to_metal
                       else:  
                           lower = to_metal
                           upper = from_metal

                       zmin = lower.zmax
                       zmax = upper.zmin
                       length = zmax-zmin

                       size_x = xmax - xmin
                       size_y = ymax - ymin 

                       def wall_x (y):
                           # vertical sheet along x, at the given y
                           return ([(xmin, y, zmin), (xmin, y, zmax), (xmax, y, zmax), (xmax, y, zmin)], length, size_x, (xmin, xmax, y, y))

                       def wall_y (x):
                           # vertical sheet along y, at the given x
                           return ([(x, ymin, zmin), (x, ymax, zmin), (x, ymax, zmax), (x, ymin, zmax)], length, size_y, (x, x, ymin, ymax))

                       if via_port_is_tube(size_x, size_y):
                            # shape with area: the port is the four side walls of the bounding box (a tube),
                            # so that the port current flows on the outline of the conductor that the port stands for
                            for wall in (wall_y(xmin), wall_y(xmax), wall_x(ymin), wall_x(ymax)):
                                faces.append(wall + (True,))
                       else:
                            # port is a line: one sheet, at xmin (line in y direction) or ymin (line in x direction);
                            # port_information keeps the drawn shape's bounding box, as before 0.12.0
                            corners, length, width, _ = wall_y(xmin) if size_y > size_x else wall_x(ymin)
                            faces.append((corners, length, width, (xmin, xmax, ymin, ymax), False))

                    for corners, length, width, bbox, is_tube in faces:
                        port_information_data = {}
                        port_information_data['portnumber'] = port.portnumber
                        port_information_data['Z0'] = port.port_Z0
                        port_information_data['direction'] = port.direction.upper()
                        port_information_data['length'] = length
                        port_information_data['width']  = width
                        port_information_data['xmin'] = bbox[0]
                        port_information_data['xmax'] = bbox[1]
                        port_information_data['ymin'] = bbox[2]
                        port_information_data['ymax'] = bbox[3]
                        port_information_data['zmin'] = zmin
                        port_information_data['zmax'] = zmax
                        if is_tube:
                            # combine_snp leaves tube ports as they are: the port stands for a real conductor
                            port_information_data['tube'] = True

                        all_port_information.append(port_information_data)

                        pt1, pt2, pt3, pt4 = [gmsh.model.occ.addPoint(x, y, z, meshseed, -1) for x, y, z in corners]

                        # for both in-plane and vertical
                        line1 = gmsh.model.occ.addLine(pt1,pt2,-1) 
                        line2 = gmsh.model.occ.addLine(pt2,pt3,-1) 
                        line3 = gmsh.model.occ.addLine(pt3,pt4,-1) 
                        line4 = gmsh.model.occ.addLine(pt4,pt1,-1) 
                        linetaglist = [line1, line2, line3, line4]

                        # after creating the lines, we can create a curve loop and a surface 
                        # to do so, we need the line segment numbers again
                        curvetag   = gmsh.model.occ.addCurveLoop(linetaglist, tag=-1)
                        surfacetag = gmsh.model.occ.addPlaneSurface([curvetag], tag=-1)

                        # several surfaces of one port (several shapes on the port layer, or the walls of a tube):
                        # each is one element of a multielement lumped port (elements in parallel),
                        # stored as P<n>, P<n>_2, P<n>_3, ...
                        key = 'P'+str(portnum)
                        element = 1
                        while key in tags_created_2D:
                            element += 1
                            key = 'P'+str(portnum)+'_'+str(element)
                        port_information_data['element'] = element
                        tags_created_2D[key]=[surfacetag]

    gmsh.model.occ.synchronize()

    all_port_information_struct = {}
    all_port_information_struct['ports'] = all_port_information

    return tags_created_2D, all_port_information_struct                    



def _thermal_setup_error (message):
    """Build a ValueError for a thermal-model XML/stackup configuration problem, with the
    message wrapped in a "!" banner so the root cause stands out in the log even when
    buried under gmsh "Info" lines and a multi-frame traceback (each printed as its own
    line by setupThermal's stderr handler).
    """
    banner = "!" * 70
    return ValueError(f"\n{banner}\nTHERMAL MODEL ERROR: {message}\n{banner}")


_DIRECTION_NAMES = ('lateral (x, y)', 'lateral (x, y)', 'vertical (z)')
_DIRECTION_SUFFIXES = ('.xy', '.xy', '.z')


def _thermal_is_directional (material):
    """True if the material's thermal conductivity differs between directions."""
    x, y, z = material.thermal_xyz
    return not (x.same_as(y) and x.same_as(z))


def _table_value (points, T):
    """Value of a sorted (temperature, value) table at T, interpolated linearly, and outside the table
    extrapolated from the first or last two points. That is what Elmer does with a Variable Temperature table
    (checked with Elmer 26.2), so a merged table gives the same values as the original tables."""
    if len(points) == 1:
        return points[0][1]
    for (T0, k0), (T1, k1) in zip(points, points[1:]):
        if T <= T1:
            break
    return k0 + (k1 - k0) * (T - T0) / (T1 - T0)


def _elmer_heat_conductivity (material, fill_factor=1.0):
    """Elmer heat conductivity of a stackup material, scaled by a via fill factor: (value, size). size 1: a
    constant or a Variable Temperature table, as before direction-dependent values existed. size 3: a diagonal
    tensor (Elmer "Heat Conductivity(3)") with kx ky kz, constant, or one table with a column per direction
    when any direction has a table."""
    specs = material.thermal_xyz
    directional = _thermal_is_directional(material)
    for spec, direction, suffix in zip(specs, _DIRECTION_NAMES, _DIRECTION_SUFFIXES):
        if spec.is_table() and spec.table is None:
            raise _thermal_setup_error(
                f'Material "{material.name}" uses ThermalConductivityTable "{spec.table_name}", which is not in '
                'the <Tables> section of the stackup XML file.')
        if not spec.is_table() and spec.value == 0:
            if not directional:
                raise _thermal_setup_error(
                    f'Material "{material.name}" has no ThermalConductivity defined in the stackup '
                    'XML file (defaults to 0 W/m/K). Thermal simulation results would be meaningless '
                    '-- add a ThermalConductivity attribute for this material in the stackup XML file.')
            raise _thermal_setup_error(
                f'Material "{material.name}" has no {direction} thermal conductivity in the stackup XML file '
                f'(defaults to 0 W/m/K) -- add ThermalConductivity{suffix} or ThermalConductivity for this material.')

    if not directional:
        spec = specs[2]
        if not spec.is_table():
            return spec.value * fill_factor, 1
        table = "Variable Temperature\n    Real\n"
        for T, k in spec.table.points:
            table = table + f"      {T:.2f} {k * fill_factor:.2f}\n"
        return table + "    End", 1

    if not any(spec.is_table() for spec in specs):
        return 'Real ' + ' '.join(str(spec.value * fill_factor) for spec in specs), 3
    temperatures = sorted({T for spec in specs if spec.is_table() for T, _ in spec.table.points})
    table = "Variable Temperature\n    Real\n"
    for T in temperatures:
        values = [_table_value(spec.table.points, T) if spec.is_table() else spec.value for spec in specs]
        table = table + f"      {T:.2f} " + ' '.join(f"{k * fill_factor:.6g}" for k in values) + "\n"
    return table + "    End", 3


def _thermal_conductivity_info (material, fill_factor):
    """Heat conductivity of a via material scaled by its fill factor, for the fill factor correction report."""
    x, _, z = material.thermal_xyz
    if x.is_table() or z.is_table():
        return 'heat conductivity table scaled by fill factor'
    if _thermal_is_directional(material):
        return f'heat conductivity = xy {x.value*fill_factor:.4g}, z {z.value*fill_factor:.4g} W/mK'
    return f'heat conductivity = {z.value*fill_factor:.4g} W/mK'


def _report_pec_layer_in_thermal_model (metal, reported_layers):
    """Thermal model: print once per layer (tracked in reported_layers) how a layer using the
    reserved PEC material (EM-only, no thermal properties) is modelled:
    - PEC sheet (e.g. SUBGND, BACKSIDEGND): ignored, the same as any other zero-thickness sheet
      in a thermal model. It can still be the target layer of a constant temperature boundary,
      which uses only its z position.
    - PEC via/conductor volume, and heat sources targeting it: thermal properties of copper,
      see PEC_THERMAL_EQUIVALENT
    """
    if metal.name in reported_layers:
        return
    reported_layers.add(metal.name)
    if metal.is_sheet:
        print(f'Layer "{metal.name}" uses the reserved "PEC" material - zero-thickness sheet, '
              'ignored in thermal model.')
    else:
        print(f'Layer "{metal.name}" uses the reserved "PEC" material - modelled with the thermal '
              f'properties of copper ({PEC_THERMAL_EQUIVALENT.thermalcond:g} W/mK) in thermal model.')


def _source_target_layer (source, metals_list):
    """The stackup layer a heat source takes its z range and material from: it must exist and have a thickness."""
    target_metal = metals_list.getbylayername(source.target_layername)
    if target_metal is None:
        raise _thermal_setup_error(
            f"Thermal source on GDS layer {source.source_layernum}: "
            f"target layer '{source.target_layername}' not found in stackup XML file. "
            "Check that the stackup XML matches this layout and defines this layer name."
        )
    if target_metal.zmax <= target_metal.zmin:
        xml_filename = getattr(metals_list, 'xml_filename', None)
        in_file = f' in stackup file "{xml_filename}"' if xml_filename else ''
        raise _thermal_setup_error(
            f"Thermal source on GDS layer {source.source_layernum}: "
            f"target layer '{source.target_layername}' has zero thickness{in_file} "
            f"(sheet layer, Zmin = Zmax = {target_metal.zmin:g}). A heat source is a volume and takes "
            "the thickness of its target layer -- choose a conductor or via target layer."
        )
    return target_metal


def _boundary_target_layer (boundary, metals_list):
    """The stackup layer a constant-temperature boundary takes its z position from (first match in the list)."""
    target_metal = metals_list.getbylayername(boundary.target_layername)
    if target_metal is None:
        raise _thermal_setup_error(
            f"Constant-temperature boundary on GDS layer {boundary.source_layernum}: "
            f"target layer '{boundary.target_layername}' not found in stackup XML file. "
            "Check that the stackup XML matches this layout and defines this layer name."
        )
    return target_metal


def add_thermal_sources (allpolygons, metals_list, thermal_objects, footprints=None):
    """Add thermal_objects from special port layers to gmsh

    Args:
        allpolygons (all_polygons_list): from gds reader
        metals_list (metal_layers_list): from XML stackup reader
        thermal_objects 
        footprints (dict, optional): coarse heat sources, {source layer: ((x1, y1, x2, y2), target layer name)}:
            one box of that footprint on that layer replaces the layer's shapes (util_thermal_devices.plan_sources)

    Returns:
       dict of thermal source volume tags, key = source name, value = list of tags (one box per polygon)
    """

    tags_created_3D = {}
    footprints = footprints or {}

    # coarse heat sources: the footprint's box on the footprint's layer, instead of the shapes
    for layernum, (rect, target_layername) in footprints.items():
        target_metal = metals_list.getbylayername(target_layername)
        xmin, ymin, xmax, ymax = rect
        box_tag = gmsh.model.occ.addBox(xmin, ymin, target_metal.zmin, xmax-xmin, ymax-ymin,
                                        target_metal.zmax-target_metal.zmin)
        gmsh.model.setEntityName(dim=3, tag=box_tag, name=f'source_{layernum}')
        tags_created_3D.setdefault(f'source_{layernum}', []).append(box_tag)

    # add geometries on metal and via layers
    for poly in allpolygons.polygons:
        # each poly knows its layer number
        # get material name for poly, by using metal information from stackup
        metal = metals_list.getbylayernumber (poly.layernum)
        if metal is None: # this layer does not exist in XML stackup
            # found a layer that is not defined in stackup from XML, check if used for ports
            if poly.layernum in thermal_objects.layers and poly.layernum not in footprints:

                # find source definition for this GDSII source layer number
                object = thermal_objects.get_object_by_layernumber(poly.layernum)
                if object is not None:
                    if object.type == 'source':

                        xmin = poly.xmin
                        xmax = poly.xmax
                        ymin = poly.ymin
                        ymax = poly.ymax

                        target_metal = _source_target_layer(object, metals_list)
                        zmin = target_metal.zmin
                        zmax = target_metal.zmax

                        box_tag = gmsh.model.occ.addBox(xmin,ymin,zmin,xmax-xmin,ymax-ymin,zmax-zmin)
                        gmsh.model.setEntityName(dim=3,tag=box_tag, name=f'source_{object.source_layernum}')
                        tags_created_3D.setdefault('source_'+str(object.source_layernum), []).append(box_tag)

    # fuse overlapping or touching boxes of the same source, otherwise they would be reported
    # as different conductors touching each other; separate boxes stay separate volumes
    for key, tags in tags_created_3D.items():
        if len(tags) > 1:
            fused, _ = gmsh.model.occ.fuse([(3, tags[0])], [(3, tag) for tag in tags[1:]])
            tags_created_3D[key] = [tag for _, tag in fused]

    gmsh.model.occ.synchronize()

    for key, tags in tags_created_3D.items():
        for tag in tags:
            gmsh.model.setEntityName(dim=3, tag=tag, name=key)

    return tags_created_3D



def _cut_volumes_from_coarse_sources (coarse_dimtags, dielectric_dimtags, via_fill_factor_by_tag):
    """Cut every volume that overlaps a coarse heat source box away from it, before fragment(): otherwise fragment()
    splits the box along the other volume's outline into pieces that all become the source again, with faces
    between them that only make the mesh finer (the device's Activ shape lies inside its footprint, at the same
    height). The overlap belonged to the heat source anyway, so the geometry stays the same. The pieces of a cut
    volume keep its name and fill factor. Dielectrics are already cut by all metals and sources."""
    if not coarse_dimtags:
        return
    eps = 1e-6
    boxes = [gmsh.model.occ.getBoundingBox(*dimtag) for dimtag in coarse_dimtags]

    def overlaps(b):
        return any(b[0] < s[3] - eps and s[0] < b[3] - eps and b[1] < s[4] - eps and s[1] < b[4] - eps
                   and b[2] < s[5] - eps and s[2] < b[5] - eps for s in boxes)

    skip = set(coarse_dimtags) | set(dielectric_dimtags)
    candidates = [dimtag for dimtag in gmsh.model.occ.getEntities(3)
                  if dimtag not in skip and overlaps(gmsh.model.occ.getBoundingBox(*dimtag))]
    if not candidates:
        return
    names = {dimtag: gmsh.model.getEntityName(*dimtag) for dimtag in candidates}
    _, out_map = gmsh.model.occ.cut(candidates, coarse_dimtags, -1, removeObject=True, removeTool=False)
    gmsh.model.occ.synchronize()
    for n, dimtag in enumerate(candidates):
        # out_map lists the objects first, in input order; a volume inside a source box has no pieces left
        for _, piece_tag in out_map[n]:
            gmsh.model.setEntityName(dim=3, tag=piece_tag, name=names[dimtag])
            if dimtag[1] in via_fill_factor_by_tag:
                via_fill_factor_by_tag[piece_tag] = via_fill_factor_by_tag[dimtag[1]]


def _thermal_objects_with_footprints (thermal_objects, footprints):
    """A copy of thermal_objects in which each coarse heat source (footprints, from util_thermal_devices.plan_sources)
    takes its footprint's target layer. The user's objects stay unchanged, for other models of the same script."""
    if not footprints:
        return thermal_objects
    model_objects = all_thermal_objects()
    for obj in thermal_objects.objects:
        if obj.type == 'source' and obj.source_layernum in footprints:
            obj = heatsource(obj.power, obj.source_layernum, footprints[obj.source_layernum][1])
        model_objects.objects.append(obj)
        model_objects.layers.append(obj.source_layernum)
    return model_objects


def add_thermal_boundaries (allpolygons, metals_list, thermal_objects):
    """Add thermal_objects from special port layers to gmsh

    Args:
        allpolygons (all_polygons_list): from gds reader
        metals_list (metal_layers_list): from XML stackup reader
        thermal_objects 

    Returns:
       list of thermal boundary dimtags
    """

    tags_created_2D = {}

    # add geometries on metal and via layers
    for poly in allpolygons.polygons:
        # each poly knows its layer number
        # get material name for poly, by using metal information from stackup
        metal = metals_list.getbylayernumber (poly.layernum)
        if metal is None: # this layer does not exist in XML stackup
            # found a layer that is not defined in stackup from XML, check if used for ports
            if poly.layernum in thermal_objects.layers:

                # find source definition for this GDSII source layer number
                object = thermal_objects.get_object_by_layernumber(poly.layernum)
                if object is not None:
                    if object.type == 'constanttemp':

                        surface_tags = []

                        target_metal = _boundary_target_layer(object, metals_list)
                        for surfacetag_bot in create_surfaces_from_polygon (poly, target_metal.zmin, 0):
                            gmsh.model.setEntityName(dim=2,tag=surfacetag_bot, name=f'constanttemp_{object.source_layernum}')
                            surface_tags.append(surfacetag_bot)

                        if target_metal.zmax != target_metal.zmin:
                            for surfacetag_top in create_surfaces_from_polygon (poly, target_metal.zmax, 0):
                                gmsh.model.setEntityName(dim=2,tag=surfacetag_top, name=f'constanttemp_{object.source_layernum}')
                                surface_tags.append(surfacetag_top)

                        # collect the faces of every polygon on this layer: assigning the list here kept only the
                        # last polygon's faces, and the other polygons silently got no boundary
                        tags_created_2D.setdefault('source_'+str(object.source_layernum), []).extend(surface_tags)


    gmsh.model.occ.synchronize()

    return tags_created_2D




def _material_from_layer_or_dielectric_name (layername, metals_list, materials_list, dielectrics_list):
    """Stackup material of a drawn layer, or else of a <Dielectric> with that name; None if neither."""
    material = None
    layer = metals_list.getbylayername(layername)
    if layer is not None:
        material = materials_list.get_by_name(layer.material)
    if material is None:
        dielectric = dielectrics_list.get_by_name(layername)
        if dielectric is not None:
            material = materials_list.get_by_name(dielectric.material)
    return material


def _elmer_thermal_config (physical_groups_3D, physical_groups_2D, metals_list, materials_list, dielectrics_list,
                           thermal_objects):
    """Elmer thermal model: materials, bodies, heat sources (body forces) and constant-temperature boundaries from the
    physical groups of the mesh, for util_elmer.write_elmer_thermal_file(). Bodies are identified by physical group
    name (Use Mesh Names).

    Returns:
        Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions
    """
    Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions = [], [], [], []
    pec_layers_reported = set()

    for item in physical_groups_3D:
        layername = item["layername"]
        groupname = item["groupname"]
        metal = metals_list.getbylayername(layername)
        # fill factor of merged via arrays (fill_factor_correction, via rectangles) and of the conductor blocks
        # of coarse devices, else 1.0
        via_fill_factor = item.get("fill_factor", 1.0) if metal is not None else 1.0

        if metal is not None and _is_pec_material(metal.material):
            # PEC volume, or heat source with a PEC target layer
            _report_pec_layer_in_thermal_model(metal, pec_layers_reported)
            material = PEC_THERMAL_EQUIVALENT
        else:
            material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
        if material is None:
            continue

        # scaled via material gets its own name, e.g. TopVia2_x0.49
        Elmer_material = {'name': material.name if via_fill_factor == 1.0 else f'{material.name}_x{via_fill_factor:.2f}',
                          'permittivity': material.eps,
                          'conductivity': material.sigma * via_fill_factor,
                          'density': material.density}
        # constant or table, the same in all directions or per direction (size 3)
        thermalcond, size = _elmer_heat_conductivity(material, via_fill_factor)
        Elmer_material['thermalcond'] = thermalcond
        if size == 3:
            Elmer_material['thermalcond_size'] = 3
        if Elmer_material not in Elmer_materials:
            Elmer_materials.append(Elmer_material)

        # the layer name, or <layer>_x<fill factor> for a via layer split by fill_factor_correction
        Elmerbody = {'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1}
        if "source_" in groupname:
            # heat source: Volumetric Heat Source = -distribute <power> on this body
            source = thermal_objects.get_object_by_layernumber(int(groupname.replace("source_", "")))
            if source is not None:
                Elmer_body_forces.append(source.power)
                Elmerbody['bodyforce_number'] = len(Elmer_body_forces)
        Elmer_bodies.append(Elmerbody)

    for item in physical_groups_2D:
        layername = item["layername"]
        groupname = item["groupname"]
        metal = metals_list.getbylayername(layername)
        if metal is not None and _is_pec_material(metal.material) and not groupname.startswith('constanttemp_'):
            # PEC sheet ignored; surfaces of a PEC volume need no thermal boundary
            _report_pec_layer_in_thermal_model(metal, pec_layers_reported)
            continue
        if "constanttemp_" in groupname:
            thermal_boundary = thermal_objects.get_object_by_layernumber(int(groupname.replace("constanttemp_", "")))
            if thermal_boundary is not None:
                Elmer_thermal_boundaryconditions.append({'name': groupname, 'temp': thermal_boundary.temp})

    return Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions


def _elmer_em_config (physical_groups_3D, physical_groups_2D, metals_list, materials_list, dielectrics_list):
    """Elmer EM model: materials, bodies, conductor boundaries and PEC boundaries from the physical groups of the mesh.

    Returns:
        Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC
    """
    Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC = [], [], [], []

    for item in physical_groups_3D:
        # items can be from via layer, filled/solid metal volume, or dielectric stackup
        layername = item["layername"]
        groupname = item["groupname"]
        metal = metals_list.getbylayername(layername)
        via_fill_factor = item.get("fill_factor", 1.0) if (metal is not None and metal.is_via) else 1.0

        if metal is not None and _is_pec_material(metal.material):
            # PEC via or filled/solid metal: Elmer has no ideal-conductor volume either,
            # approximate with the same fixed very high conductivity domain as Palace output
            print(f'Layer "{metal.name}" uses the reserved "PEC" material - approximated as a '
                  f'{PEC_VIA_EQUIVALENT_CONDUCTIVITY:.0e} S/m conductivity domain, since Elmer '
                  f'has no ideal-conductor volume.')
            Elmer_material = {'name': PEC_MATERIAL_NAME, 'permittivity': 1.0,
                              'conductivity': PEC_VIA_EQUIVALENT_CONDUCTIVITY}
            if Elmer_material not in Elmer_materials:
                Elmer_materials.append(Elmer_material)
            # body name must match the gmsh physical group name (Use Mesh Names)
            Elmer_bodies.append({'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1})
            continue

        if layername == 'airbox':
            Elmer_material = {'name': 'airbox', 'permittivity': 1.0, 'conductivity': 0.0}
        else:
            material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
            if material is None:
                continue
            # scaled via material gets its own name, e.g. TopVia2_x0.49
            Elmer_material = {'name': material.name if via_fill_factor == 1.0 else f'{material.name}_x{via_fill_factor:.2f}',
                              'permittivity': material.eps,
                              'conductivity': material.sigma * via_fill_factor}
            # loss tangent of a dielectric (of the stack or drawn): imaginary part of the permittivity.
            # As for Palace, a material with a loss tangent doesn't get its conductivity too
            if (metal is None or metal.is_dielectric) and material.tand > 0:
                Elmer_material['permittivity_im'] = material.eps * material.tand
                Elmer_material['conductivity'] = 0.0
        if Elmer_material not in Elmer_materials:
            Elmer_materials.append(Elmer_material)
        # volumes are identified by physical group name (Use Mesh Names): the layer
        # name, or <layer>_x<fill factor> for a via layer split by fill_factor_correction
        Elmer_bodies.append({'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1})

    for item in physical_groups_2D:
        # items can be from surface of metal conductor
        layername, groupname, grouptag = item.values()
        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            if metal.is_metal or metal.is_sheet:
                # ideal conductor: literal PEC boundary, same "E re/im {e} = Real 0"
                # construct already used for the outer airbox faces
                Elmer_boundaries_PEC.append(gmsh.model.getPhysicalName(2, grouptag))
            # metal.is_via: no boundary needed, same as a regular via lateral surface below
            continue

        material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
        if material is None:
            # this should not happen!
            print(f'No material found for this conductor: {layername} {groupname}')
            continue
        if metal is None:
            continue
        if metal.is_metal:
            # regular metal
            Elmer_boundaries.append({'name': gmsh.model.getPhysicalName(2, grouptag),
                                     'conductivity': material.sigma,
                                     'thickness': metal.thickness})
        elif metal.is_sheet:
            # sheet resistor: a boundary with the sheet resistance of the material
            if material.Rs <= 0:
                print(f'ERROR: sheet layer {metal.name}: material {material.name} has no sheet resistance Rs, '
                      'which an Elmer model needs')
                exit(1)
            Elmer_boundaries.append({'name': gmsh.model.getPhysicalName(2, grouptag), 'Rs': material.Rs})
        elif metal.is_via:
            # via lateral surface, registered only for mesh refinement/visualization -
            # the via itself is already a domain conductor via physical_groups_3D, so no
            # boundary condition is needed for its surface
            pass
        else:
            # we should never get here
            print(f'Invalid surface found, layer {metal}, physical group {grouptag}')

    return Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC


def _write_elmer_thermal_model (sim_path, unit, physical_groups_3D, physical_groups_2D, metals_list, materials_list,
                                dielectrics_list, thermal_objects, iterative, heat_flux_output):
    """case.sif and ELMERSOLVER_STARTINFO of an Elmer thermal model, from the physical groups of its mesh"""
    Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions = _elmer_thermal_config(
        physical_groups_3D, physical_groups_2D, metals_list, materials_list, dielectrics_list, thermal_objects)
    util_elmer.write_elmer_thermal_file(unit,
                                        os.path.join(sim_path, 'case.sif'),
                                        Elmer_materials,
                                        Elmer_bodies,
                                        [],
                                        Elmer_body_forces,
                                        Elmer_thermal_boundaryconditions,
                                        iterative=iterative,
                                        heat_flux_output=heat_flux_output)
    with open(os.path.join(sim_path, 'ELMERSOLVER_STARTINFO'), "w") as f:
        f.write('case.sif\n')


######### end of function createSimulation ()  ##########

def create_elmer (excite_ports, settings):
    """Create output file for Elmer FEM. 

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create model files here
    """
    # configure for Elmer output
    settings['elmer']=True
    # now we can run main function
    config_name, data_dir = create_model (excite_ports, settings)
    return config_name, data_dir


def create_elmer_thermal (settings):
    """Create output file for Elmer FEM thermal solver

    Args:
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create model files here
    """
    # configure for Elmer output
    settings['elmer']=True
    settings['elmer_thermal']=True

    # dummy for meshing
    settings['fstart']=1e9
    settings['fstop']=1e9

    # now we can run main function
    config_name, data_dir = create_model ([], settings)
    return config_name, data_dir


def create_palace (excite_ports, settings):
    """Create output file for Palace

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create config.json and Palace result dir specified there
    """
    # the default is to create Palace output, but we can override this by settings['elmer']=True
    config_name, data_dir = create_model (excite_ports, settings)
    return config_name, data_dir
    



def mesh_threads ():
    """Number of processor threads for gmsh. Its own default is 1. With gmsh 5 and Mesh.Algorithm3D = 1, the mesh is the
    same for any number of threads. With gmsh 4 threads gave another mesh on every run, and sometimes a crash, so it
    stays at 1 there."""
    if gmsh.GMSH_API_VERSION_MAJOR < 5:
        return 1
    try:
        cores = len(os.sched_getaffinity(0))   # Linux: only the cores this process may use, e.g. in a container or batch job
    except AttributeError:
        cores = os.cpu_count() or 1
    return min(MAX_MESH_THREADS, cores)


def create_model (excite_ports, settings):
    """Create output file for Palace or Elmer

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create config.json and Palace result dir specified there
    """

    def get_optional_setting (settings, key, default):
        # get setting that might exist, but is not required
        return settings.get(key, default)    

    def get_surface_orientation (s):
        # get the normal of a surface, we use that to get surface orientation (x, y or z)

        # Exact normal of the CAD face at the centre of its parameter range. All conductor faces
        # are planar here, so one evaluation gives the orientation of the whole face. The vertex
        # based estimate below is only a fallback: it collects the boundary points curve by curve,
        # which does not give them in loop order when curves run against the loop direction (e.g.
        # faces split by a port box), and then returns a wrong or zero normal.
        try:
            umin, umax = gmsh.model.getParametrizationBounds(2, s)
            exact = np.array(gmsh.model.getNormal(s, [(umin[0] + umax[0]) / 2, (umin[1] + umax[1]) / 2]))
            norm = np.linalg.norm(exact)
            if norm > 0:
                return exact / norm
        except Exception:
            pass

        # Get the boundary of the surface
        boundary_lines  = gmsh.model.getBoundary([(2, s)], oriented=True)

        # Get all points from these lines (not just the first 3): a face rebuilt by an
        # OpenCASCADE boolean fragment/union can have two of its first few boundary
        # vertices nearly coincident (a tiny sliver edge left over from the operation),
        # and a plain 3-point cross product on a near-degenerate triple gives a
        # near-random normal direction instead of the face's true orientation.
        points = []
        seen_points = set()

        for dim, line_tag in boundary_lines:
            line_points = gmsh.model.getBoundary([(1, line_tag)], oriented=True)
            for pdim, ptag in line_points:
                if ptag not in seen_points:
                    coord = gmsh.model.getValue(0, ptag, [])
                    points.append(np.array(coord))
                    seen_points.add(ptag)

        if len(points) < 3:
            # Degenerate/sliver face left over from an OpenCASCADE boolean
            # operation (e.g. a zero-width bridge from a self-touching
            # "keyhole" polygon) - it has no meaningful orientation. Return
            # NaN so the caller (is_vertical_surface) treats it as planar
            # instead of crashing.
            return np.array([np.nan, np.nan, np.nan])

        # Newell's method: uses every boundary vertex, so a handful of
        # near-collinear/near-duplicate ones (see above) get outvoted by the
        # dominant planar signal from the rest of the polygon, instead of
        # single-handedly determining the result the way 3 arbitrary points would.
        normal = np.zeros(3)
        n = len(points)
        for i in range(n):
            p1 = points[i]
            p2 = points[(i + 1) % n]
            normal[0] += (p1[1] - p2[1]) * (p1[2] + p2[2])
            normal[1] += (p1[2] - p2[2]) * (p1[0] + p2[0])
            normal[2] += (p1[0] - p2[0]) * (p1[1] + p2[1])

        norm = np.linalg.norm(normal)
        if norm == 0:
            return np.array([np.nan, np.nan, np.nan])
        return normal / norm
    
    def is_vertical_surface (s):
        # check if surface is not in xy plane
        normal = get_surface_orientation(s)
        n = normal[2]
        if not np.isnan(n):
            # a horizontal (xy-plane) face has |n_z| close to 1; a vertical face has
            # |n_z| close to 0. After OCC fragments/unions rebuild a face, its normal
            # is rarely bit-exact, so compare against a threshold instead of using
            # int(abs(n))==0, which was only ever False for a perfectly exact 1.0 and
            # so misclassified almost every reconstructed horizontal face as vertical
            is_vertical = abs(n) < 0.5
        else:
            is_vertical = False
        return is_vertical
    
   
    
    # get settings from simulation model
    unit = get_optional_setting (settings,'unit', 1e-6) # unit defaults to micron
    margin = margin_per_side (settings['margin'])   # oversize of dielectric layers relative to drawing, per side
    # airbox size to simulation boundary: same as margin by default, z sides use the largest margin
    air_around = get_optional_setting (settings, "air_around", [*margin, max(margin), max(margin)])

    fstart = get_optional_setting (settings, 'fstart', None)
    fstop  = get_optional_setting (settings, 'fstop', None)
    fstep  = None
    if (fstart is not None) and (fstop is not None):
        fstep  = get_optional_setting (settings, "fstep", (fstop-fstart)/100)

    # we might have additional discrete frequencies specified, which can be number or list of numbers
    f_discrete_list =  get_optional_setting (settings, "fpoint", []) # extra frequencies in GHz in addition to sweep
    # make it a list always
    if isinstance(f_discrete_list,float) or isinstance(f_discrete_list, int):
        f_discrete_list = [f_discrete_list]

    # we might have additional discrete frequencies specified for field dump, which can be number or list of numbers
    f_dump_list =  get_optional_setting (settings, "fdump", []) # extra dump frequencies in GHz in addition to sweep
    # make it a list always
    if isinstance(f_dump_list, float) or isinstance(f_dump_list, int):
        f_dump_list = [f_dump_list]


    if fstart is None and len(f_discrete_list)==0 and len(f_dump_list)==0: 
        print('No frequencies defined, you must define fstart+fstop or fpoint!')
        exit(1)

    adaptive_sweep = get_optional_setting (settings, "adaptive_sweep", True)
    
    order = int(get_optional_setting (settings, "order", 2))  # order of FEM basis functions, default 2
    if (order < 1) or (order > 3):
        print('WARNING: Order of basis function must 1, 2 or 3.\nValue changed to default value order=2.')
        order = 2

    # optional iterative solver setting for Elmer
    iterative = get_optional_setting (settings, "iterative", False)

    # Palace linear solver. ComplexCoarseSolve=True factorizes the full complex system
    # for the coarse (sparse direct) solve instead of only its real part: the real-part-only
    # preconditioner ignores absorbing boundaries, port resistances and losses, and GMRES then
    # needs more and more iterations as radiation/leakage grows with frequency (see
    # test_data/maxits_repro/analysis). It can also fail at a single low frequency (GF180
    # inductor at 2.4 GHz, test_data/complex_coarse_solve), so it's on for every model.
    # Costs 1.0-1.6x peak RAM at order 2 and 1.5-1.9x at order 1, model dependent.
    complex_coarse_solve = bool(get_optional_setting (settings, "complex_coarse_solve", True))
    solver_maxits = get_optional_setting (settings, "solver_maxits", 400)  # GMRES iteration limit
    if not isinstance(solver_maxits, int) or isinstance(solver_maxits, bool) or solver_maxits < 1:
        print('WARNING: solver_maxits must be an integer >= 1\nValue changed to default value solver_maxits=400.')
        solver_maxits = 400
    solver_tol = get_optional_setting (settings, "solver_tol", 1e-6)  # GMRES relative residual tolerance
    if not isinstance(solver_tol, (int, float)) or isinstance(solver_tol, bool) or not (0 < solver_tol < 1):
        print('WARNING: solver_tol must be a number between 0 and 1\nValue changed to default value solver_tol=1e-6.')
        solver_tol = 1e-6
   
    simulation_ports = get_optional_setting(settings, "simulation_ports",[]) # not required for thermal simulation 

    materials_list = settings['materials_list']
    dielectrics_list = settings['dielectrics_list'] 
    metals_list = settings['metals_list'] 
    # EM models leave out the thermal-only layers (Type="thermal" in the stackup), also when shapes are drawn on
    # their GDS layer; the script's settings stay as they are
    if not get_optional_setting(settings, "elmer_thermal", False) and hasattr(metals_list, "without_thermal_layers"):
        metals_list = metals_list.without_thermal_layers()
        if metals_list is not settings['metals_list']:
            settings = dict(settings, metals_list=metals_list)
    # the kinds of simulation the stackup names (Simulators="FDTD FEM_EM FEM_thermal"): a warning only, the
    # designer chooses the stackup
    note = util_stackup_reader.simulator_note(
        metals_list, 'FEM_thermal' if get_optional_setting(settings, "elmer_thermal", False) else 'FEM_EM')
    if note:
        print(note)
    if not get_optional_setting(settings, "elmer_thermal", False):
        # temperature coefficients of conductivity and Rs (stackup format 4.0) at the model temperature in degC.
        # Without settings['temperature'], the values of the stackup are used as they are.
        temperature = get_optional_setting(settings, "temperature", None)
        if temperature is not None:
            if not isinstance(temperature, numbers.Real) or isinstance(temperature, bool):
                print(f"ERROR: settings['temperature'] = {temperature!r} must be a number (degC)")
                exit(1)
            if hasattr(materials_list, "at_temperature"):
                materials_list = materials_list.at_temperature(temperature)
                if materials_list is not settings['materials_list']:
                    settings = dict(settings, materials_list=materials_list)
    allpolygons = settings['allpolygons'] 
    dielectrics_list, lines = dielectrics_in_layout(dielectrics_list, metals_list, allpolygons)
    for line in lines:
        print(line)

    sim_path = settings['sim_path'] 
    model_basename = settings['model_basename'] 
    config_suffix = get_optional_setting (settings, "config_suffix", '')  # suffix to configuration file name


    # mesh control
    cells_per_wavelength = get_optional_setting (settings, "cells_per_wavelength", 10) # how many mesh cells per wavelength, must be 10 or more
    if cells_per_wavelength < 10:
        print('WARNING: Cells per wavelength must be >= 10\nValue changed to default value cells_per_wavelength=10.')
        cells_per_wavelength=10

    refined_cellsize = settings['refined_cellsize']  # mesh cell size in conductor region
    meshsize_max = get_optional_setting (settings, "meshsize_max", 70)
    adaptive_mesh_iterations = get_optional_setting (settings, "adaptive_mesh_iterations", 0)
    adaptive_mesh_conformal = get_optional_setting (settings, "adaptive_mesh_conformal", False)  # False = Palace's default nonconformal (hanging-node) AMR
    amr_tol = get_optional_setting (settings, "amr_tol", 1e-2)  # AMR goal: relative error tolerance
    amr_max_dof = get_optional_setting (settings, "amr_max_dof", 2e6)  # AMR maximum number of unknowns
    save_adaptive_mesh = get_optional_setting (settings, "save_adaptive_mesh", False)
    save_gmsh_geometry =  get_optional_setting (settings, "save_gmsh_unrolled", False)
    substrate_refinement = get_optional_setting (settings, "substrate_refinement", False)

    # optional refined cellsize override per layer
    refined_cellsize_override = get_optional_setting (settings, "refined_cellsize_override", [])
    refined_cellsize_override_dict = {}
    # dictionary of override with key=layername, value = refined cellsize override for that layer
    for item in refined_cellsize_override:
        layername = item[0]
        value = item[1]
        refined_cellsize_override_dict[layername]=value

    # Elmer thermal: mesh refinement at conductor edges stacked on one vertical plane, see find_stacked_edges().
    # True: STACKED_EDGE_CELLSIZE, a number: that mesh size (in unit), False or 0: off
    stacked_edge_refinement = get_optional_setting(settings, 'stacked_edge_refinement', True)

    # gmsh's Mesh.RandomSeed for the first 3D mesh; the retries use the next ones. None: gmsh's default (1).
    # Another seed can mesh a model where gmsh failed or crashed by chance (issues 131, 134).
    mesh_random_seed = get_optional_setting(settings, 'mesh_random_seed', None)
    if mesh_random_seed is not None and (isinstance(mesh_random_seed, bool)
                                         or not isinstance(mesh_random_seed, numbers.Integral) or mesh_random_seed < 1):
        print(f"ERROR: settings['mesh_random_seed'] must be a whole number of 1 or more, not {mesh_random_seed!r}")
        exit(1)

    # z_thickness_factor (side wall thickness of surface impedance conductors) was removed in 0.9.0
    if get_optional_setting(settings, 'z_thickness_factor', 1) != 1:
        print(f"WARNING: settings['z_thickness_factor'] was removed in gds2palace 0.9.0 and is ignored "
              f"(full metal thickness on all faces). Results differ from earlier versions that used it. "
              f"For accurate conductor loss, use settings['conductor_model'].")

    # conductor_model:
    #   'surface'           (default) surface impedance on all conductor faces: fastest, peak Q of top metal coils (2-8 um traces) 18-30 % high
    #   'solve_inside'      conductors meshed as volumes: Q a few percent low at a 2 um mesh
    #   'solve_inside_skin' volumes with thin layers along all faces (skin effect): about half the error of 'solve_inside',
    #                       at 1.4-2x its unknowns
    # (filled, skin layers) for each of CONDUCTOR_MODELS
    #   'hybrid'            hollow like 'surface', but with an impedance by local trace width, which includes edges and side walls;
    #                       thin layers and layers with a plane close to other metal are volumes. Palace only, see util_surface_impedance
    conductor_presets = {'surface': (False, False), 'hybrid': (False, False), 'solve_inside': (True, False), 'solve_inside_skin': (True, True)}
    conductor_model = get_optional_setting(settings, 'conductor_model', None)
    if conductor_model is not None and conductor_model not in conductor_presets:
        print(f"ERROR: settings['conductor_model'] must be 'surface', 'hybrid', 'solve_inside' or 'solve_inside_skin', not {conductor_model!r}")
        exit(1)
    if 'skin_layers' in settings:
        print("ERROR: settings['skin_layers'] was replaced by settings['conductor_model'] = 'solve_inside_skin'")
        exit(1)
    # filled_metals, the setting before conductor_model: True = 'solve_inside', False = 'surface'
    if 'filled_metals' in settings:
        legacy_filled = settings['filled_metals']
        if legacy_filled is None:
            legacy_filled = False
        if legacy_filled not in (True, False):
            print(f"ERROR: settings['filled_metals'] = {legacy_filled!r} is not supported, use settings['conductor_model'] "
                  f"= 'surface', 'solve_inside' or 'solve_inside_skin'")
            exit(1)
        legacy_model = 'solve_inside' if legacy_filled else 'surface'
        if conductor_model is not None and conductor_model != legacy_model:
            print(f"ERROR: settings['filled_metals'] = {legacy_filled} contradicts settings['conductor_model'] = "
                  f"'{conductor_model}', remove filled_metals")
            exit(1)
        if conductor_model is None:
            print(f"Note: settings['filled_metals'] = {legacy_filled} is the same as settings['conductor_model'] = '{legacy_model}'")
            conductor_model = legacy_model
    if conductor_model is None:
        conductor_model = 'surface'
    filled_metals, skin_layers = conductor_presets[conductor_model]

    # solver choice
    elmer = get_optional_setting(settings, 'elmer', False)
    elmer_thermal = get_optional_setting (settings, "elmer_thermal", False)
    # thermal solve defaults to iterative (BiCGStabl); set settings['iterative']=False for
    # a direct solver instead (UMFPACK - MUMPS is not available on Windows Elmer builds)
    elmer_thermal_iterative = get_optional_setting (settings, "iterative", True)
    # Elmer thermal: also write heat flux and temperature gradient (per body) to the result file
    heat_flux_output = get_optional_setting (settings, "heat_flux_output", False)
    # scale via conductivity (thermal: heat conductivity) by the fill factor of merged via arrays
    fill_factor_correction = get_optional_setting(settings, 'fill_factor_correction', False)
    fill_factors_computed = False
    if elmer_thermal:
        elmer = True
        filled_metals = True # solid metal volumes for thermal
        thermal_objects = settings['thermal_objects']
        # settings['device_heat_sources'] = 'coarse': devices from the thermal map get their footprint as heat source
        # (see util_thermal_devices). The record of every source goes into thermal_sources.json with the model.
        try:
            thermal_plan = util_thermal_devices.plan_sources(
                settings, allpolygons, thermal_objects, metals_list,
                mesh_size=lambda layer: refined_cellsize_override_dict.get(f'source_{layer}', refined_cellsize),
                unit=unit)
            # via rectangles: on by default in coarse models (the device data are fitted with them), see via_rectangles()
            via_rectangles = get_optional_setting(settings, 'via_rectangles', thermal_plan['mode'] == 'coarse')
            unmerged_layers = []
            if (fill_factor_correction or via_rectangles or thermal_plan['footprints']) and allpolygons.via_originals:
                # blocks and rectangles take their fill factor from the merged vias they replace
                unmerged_layers = allpolygons.compute_via_fill_factors(note=False)
                fill_factors_computed = True
            # coarse devices: their shapes as one block per layer group, per the device data
            allpolygons, block_messages = util_thermal_devices.device_blocks(thermal_plan, allpolygons, metals_list)
            # no note on layers whose vias all went into device blocks (e.g. npn13G2's single emitter windows)
            util_gds_reader.print_unmerged_vias_note(allpolygons.drop_layers_in_device_blocks(unmerged_layers))
            thermal_plan['messages'].extend(block_messages)
            thermal_plan['messages'].extend(util_thermal_devices.fitted_with_notes(thermal_plan, via_rectangles))
        except util_thermal_devices.ThermalDeviceError as e:
            raise _thermal_setup_error(str(e))
        if via_rectangles:
            allpolygons, rectangle_layers, rectangle_messages = util_gds_reader.via_rectangles(allpolygons, metals_list)
            thermal_plan['fill_factor_layers'] = sorted(set(thermal_plan.get('fill_factor_layers', ())) | set(rectangle_layers))
            thermal_plan['messages'].extend(rectangle_messages)
        thermal_plan['via_rectangles'] = bool(via_rectangles)
        for line in thermal_plan['messages']:
            print(line)
        thermal_objects = _thermal_objects_with_footprints(thermal_objects, thermal_plan['footprints'])
    elif elmer and order == 3:
        # util_elmer has solver recipes for order 1 and 2 only: use the closest one
        print("WARNING: Elmer EM models support FEM order 1 and 2 only. Order 3 was requested, order 2 is used.")
        order = 2

    # filled_metals means "model conductors as solid volumes" either way, but EM and
    # thermal need different registration: thermal keeps both volume AND surface (for
    # Paraview visualization, existing behavior below), EM needs volume ONLY (no
    # redundant surface-impedance BC on the same faces as the bulk-conductivity domain).
    filled_metals_em = filled_metals and not elmer_thermal

    # names of the conductor layers meshed as volumes in an EM model (all others: surface impedance)
    filled_layers = set()
    if filled_metals_em:
        filled_layers = {metal.name for metal in metals_list.metals if metal.is_metal}
    # thin layers along all faces of filled conductors (skin effect), see add_conductor_skin_cores(); not for thermal
    skin_layers = skin_layers and filled_metals_em

    if fill_factor_correction and not fill_factors_computed:
        if allpolygons.via_originals:
            allpolygons.compute_via_fill_factors()
        else:
            print("Note: settings['fill_factor_correction'] has no effect, no via array merging was done "
                  "when reading GDSII (merge_polygon_size = 0), all via fill factors are 1.0.")

    if not elmer_thermal:
        # boundary conditions default to absorbing
        boundary_condition = get_optional_setting (settings,'boundary',['ABC','ABC','ABC','ABC','ABC','ABC'])
        print ('Using boundary condition ', str(boundary_condition))
        if len(boundary_condition) != 6:
            print('If specified, the boundary condition parameter must be a list with 6 string values, "PML", "ABC", "PEC" or "PMC')
            exit(1)

    # script control
    no_gui = get_optional_setting (settings,'no_gui', False)
    if not no_gui and sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        # ssh session, container or batch job: gmsh cannot open its window there ("Can't open display")
        print('No display found: the model is built without the gmsh window, as with settings["no_gui"] = True.')
        no_gui = True
    preview_only = get_optional_setting (settings,'preview_only', False)   # show unmeshed geometry only  
    no_preview   = get_optional_setting (settings,'no_preview', False)   # don't show unmeshed geometry, immediately show meshed model

    geo_name = os.path.join(sim_path, model_basename + '.geo_unrolled')
    msh_name = os.path.join(sim_path, model_basename + '.msh')
    config_name = os.path.join(sim_path, 'config' + config_suffix + '.json')
    data_dir = 'output/' + model_basename 

    

    # optional multithreading for Elmer FEM because it requires modifies settings in case.sif file
    # (not used for Palace where multithreading is fully defined in external runs script)
    if elmer:
        ELMER_MPI_THREADS = util_elmer.get_ELMER_MPI_THREADS(settings)
   
   
    # parameter check
    # DC simulation gives errors for now, so replace that
    if fstart is not None:
        if fstart < 0.1e6:
            fstart = fstep # start sweep from next step
            # add low frequency to list of discrete frequencies, to replace 0 Hz from user input
            smallest_cellsize = min([refined_cellsize] + list(refined_cellsize_override_dict.values()))
            f_DC = low_frequency_point(smallest_cellsize, unit)
            f_discrete_list.append (f_DC)
            f_discrete_list.append (2*f_DC)
            print('WARNING: Start frequency changed from DC to ', f_DC/1e9, ' GHz!')
            if f_DC > LOW_FREQUENCY_POINT:
                print(f'  (above the usual {LOW_FREQUENCY_POINT/1e9:g} GHz because of the small mesh cell size {smallest_cellsize:g}: '
                      'the solver fails at lower frequencies on such a fine mesh)')


    # AdaptiveTol value enables adaptive frequency sweep, 0 means regular sweep (not adaptive)
    if adaptive_sweep:
        AdaptiveTol = 2e-2
    else:    
        AdaptiveTol = 0

    print('Starting to create mesh file and config file')

    fmax = 0
    if fstop is not None:
        fmax = max(fmax, fstop)
    if len(f_discrete_list) > 0:
        discrete_max = max(f_discrete_list)
        fmax = max(fmax, discrete_max)
    if len(f_dump_list) > 0:
        fmax = max(fmax, max(f_dump_list))

    wavelength_air = 3e8/fmax / unit

    # hybrid: which layers are volumes. Thin ones, because the two faces of a thin layer act together (the current of a
    # ground plane is on one face, that of a MIM plate goes through), and thick ones with a plane or beyond the range
    # of the impedance table, with skin layers (plane_layers has both)
    hybrid = conductor_model == 'hybrid' and not elmer_thermal
    plane_layers = {}
    if hybrid and elmer:
        print("ERROR: settings['conductor_model'] = 'hybrid' is for Palace models only, use 'solve_inside' or 'solve_inside_skin'")
        exit(1)
    if hybrid:
        filled_layers = util_surface_impedance.thin_layers(metals_list, materials_list, fmax, unit)
        drawn = {str(poly.layernum) for poly in allpolygons.polygons}
        print(f'Hybrid conductor model (experimental): layers meshed inside, thinner than {util_surface_impedance.THIN_SKIN_DEPTHS:g} '
              f'skin depths at {fmax/1e9:g} GHz:',
              ', '.join(m.name for m in metals_list.metals if m.name in filled_layers and str(m.layernum) in drawn) or 'none')
        # the calibration lines of port walls are cut from the layout: they follow the decision for the whole model
        plane_layers = settings.get('_plane_layers')
        if plane_layers is None:
            hollow = {m.name for m in metals_list.metals if m.is_metal and m.name not in filled_layers
                      and not _is_pec_material(m.material)}
            plane_layers = util_surface_impedance.inside_layers(
                allpolygons, metals_list, materials_list, hollow, fmax, unit)
            for _, note in util_surface_impedance.notes(allpolygons, metals_list, hollow - set(plane_layers)):
                print(f"Note: conductor model 'hybrid': {note}")
        for name, reason in plane_layers.items():
            print(f'Hybrid conductor model: {name} meshed inside with skin layers, because {reason}')
        filled_layers |= set(plane_layers)
    # max_cellsize = min((wavelength_air)/(math.sqrt(materials_list.eps_max)*cells_per_wavelength), meshsize_max)
    max_cellsize_air = wavelength_air/cells_per_wavelength

    print("---------------------------------------------------")
    print(f"Wavelength in air: {wavelength_air:.1f} units")
    print(f"  meshsize_max: {meshsize_max:.1f}  units")
    print(f"  max_cellsize_air: {max_cellsize_air:.1f} units")
    print("---------------------------------------------------")

    if all(outline_is_drawn(dielectric, allpolygons) for dielectric in dielectrics_list.dielectrics):
        margin = (0, 0, 0, 0)       # no dielectric gets an oversize (dielectric_box_xy()): a wall without air is at the outline

    # Port walls: box sides set to 'PORTWALL'. The ports on them are calibrated with standards (util_calibration.py):
    # the gaps are cut out of the lines here, before meshing, and the standards are written after the device's mesh.
    # Nothing happens without a port wall. The standards themselves come back here with _calibration_standard set.
    port_walls = None
    if not elmer_thermal and not get_optional_setting(settings, '_calibration_standard', False):
        try:
            # derived layers that reach past the layout edge where a wall sits on it (passivation oversize around a cut
            # line): cut at the drawn edge, so that the wall is there
            for line in util_calibration.clip_derived_layers(allpolygons, util_calibration.walls_at_layout_edge(
                    boundary_condition, margin, air_around, get_optional_setting(settings, 'wall_extension', None))):
                print(line)
            # settings['wall_extension']: a wall that is not a port wall moved outward (pieces of a split region)
            for line in util_calibration.extend_walls(allpolygons, metals_list, get_optional_setting(settings, 'wall_extension', None),
                                                      boundary_condition):
                print(line)
            wall_sides = util_calibration.port_wall_sides(boundary_condition)
            if wall_sides:
                if elmer:
                    raise util_calibration.PortWallError("port walls are for the Palace flow, Elmer doesn't support them yet")
                original_boundary = list(boundary_condition)
                margin, air_around, boundary_condition, log = util_calibration.port_wall_box(wall_sides, margin, air_around, boundary_condition)
                for line in log:
                    print(line)
                port_walls = util_calibration.analyze_port_walls(
                    allpolygons, metals_list, materials_list, dielectrics_list, simulation_ports, original_boundary, fmax, unit,
                    get_optional_setting(settings, 'reference_plane_shift', None), get_optional_setting(settings, 'deembedding_length', None),
                    port_wall_extension=get_optional_setting(settings, 'port_wall_extension', None))
                util_calibration.apply_port_walls(port_walls, allpolygons, metals_list, simulation_ports)
                util_calibration.standard_records(port_walls, model_basename, margin, air_around, boundary_condition)
                for line in util_calibration.describe(port_walls):
                    print(line)
            shorted = util_calibration.via_ports_in_pec_walls(allpolygons, simulation_ports, dielectrics_list, boundary_condition,
                                                              margin, air_around)
            if shorted:
                number, side = shorted[0]
                raise util_calibration.PortWallError(
                    f"port {number} is a via port in the plane of the PEC wall at {side} (no dielectric oversize, no air "
                    f"there): the wall shorts it. Make {side} a port wall (boundary 'PORTWALL', the port is then calibrated), "
                    f"or move the wall away from the port (margin and air_around for {side}), or use another boundary there")
        except util_calibration.PortWallError as error:
            print(f'ERROR: {error}')
            exit(1)

    gmsh.initialize()
    gmsh.option.setNumber("General.Verbosity", 5)
    gmsh.option.setNumber("General.NumThreads", mesh_threads())

    # Define tolerance so that we don't tun into numerical precision issue
    # Our unit is in microns and the smallest real structure seems to be MIM dielectric thickness at 40 nm
    gmsh.option.setNumber("Geometry.Tolerance", 1e-3) # this should be 1nm


    # Add model, initialize
    if "from_gds" in gmsh.model.list():
        gmsh.model.setCurrent("from_gds")
        gmsh.model.remove()
    gmsh.model.add("from_gds")


    # create lookup dict to quickly check if we have a metal or a dielectric, and store tags
    # create lookup dict to quickly check if we have a dielectric stackup volume (not drawn in GDSII), and store tags
    metal_volume_dict = {}
    metal_surface_dict = {}
    metal_sheet_dict = {}
    dielectric_volume_dict = {}

    for metal in metals_list.metals:
        if metal.is_via:
            metal_volume_dict[metal.name] = []
        elif metal.is_dielectric: # drawn dielectric brick    
            dielectric_volume_dict[metal.name] = []
        elif metal.is_sheet: # sheet layer for resistor etc
            metal_sheet_dict[metal.name] = []
        else:
            if metal.name in filled_layers:
                # EM volume-conductor mode: solid bulk-conductivity domain only,
                # no surface-impedance BC on the same faces
                metal_volume_dict[metal.name]=[]
            else:
                # regular case, planar metal will be represented at surfaces of hollow volumes
                metal_surface_dict[metal.name]=[]

                if filled_metals:
                    # special case for thermal etc: make planar metals as volumes
                    # but also keep surfaces for  visualisation of results in Paraview
                    metal_volume_dict[metal.name]=[]


    for dielectric in dielectrics_list.dielectrics:
        dielectric_volume_dict[dielectric.name]=[]

    # for the airbox surface, we use a list
    airbox_surface_taglist = []    


    # thermal simulation objects (sources etc)
    if elmer_thermal:
        thermal_volume_dict = {}
        thermal_boundary_dict = {}
        for object in thermal_objects.objects:
            if object.type == 'source':
                name=f'source_{object.source_layernum}'
                thermal_volume_dict[name]=[]
            elif object.type == 'constanttemp':
                name=f'constanttemp_{object.source_layernum}'
                thermal_boundary_dict[name]=[]


    # add drawn geometries to gmsh model

    print('Adding metal tags ...')
    # add as volume
    metal_dimtags_created_3D, sheetlayer_dimtags, via_fill_factor_by_tag = add_metal_volumes (allpolygons, metals_list)

    if skin_layers or plane_layers:
        # thin layers along all conductor faces: nested core volumes, split from the conductors by fragment() below
        depths_by_layer, notes_by_layer = skin_layer_depths(metals_list, materials_list, fmax, unit)
        if plane_layers:
            depths_by_layer = {name: d for name, d in depths_by_layer.items() if name in plane_layers}
            notes_by_layer = {name: n for name, n in notes_by_layer.items() if name in plane_layers}
        metal_dimtags_created_3D.extend(add_conductor_skin_cores(allpolygons, metals_list, depths_by_layer, notes_by_layer))


    if elmer_thermal:
        # thermal simulation: add thermal source volumes
        print('Adding thermal sources ...')
        thermalsource_dimtags_created_3D = add_thermal_sources (allpolygons, metals_list, thermal_objects,
                                                                thermal_plan['footprints'])
        print('Adding thermal boundaries ...')
        thermalboundary_dimtags_created_2D = add_thermal_boundaries (allpolygons, metals_list, thermal_objects)


    # add dielectric boxes (oxide, substrate, air etc) to gmsh model
    print('Adding dielectrics ...')
    dielectric_tags_created_3D, airbox_bounds = add_dielectrics (materials_list, dielectrics_list, metals_list, allpolygons, margin, air_around, refined_cellsize=refined_cellsize, add_airbox=not elmer_thermal)
    # a drawn dielectric layer below a <Dielectric> in Priority gives way to it
    resolve_dielectric_layer_priorities(dielectrics_list, metals_list, dielectric_tags_created_3D)
    
    # separate metal and dielectric volumes
    dielectric_volume_dimtags = []
    for key in dielectric_tags_created_3D.keys():
        tags = dielectric_tags_created_3D[key]
        for tag in tags:
            dielectric_volume_dimtags.append((3, tag))

    
    # 3D volumes that are not a dielectric must be a drawn metal (or thermal volume)
    metal_volume_dimtags = []
    all_volume_dimtags = gmsh.model.getEntities(3)
    for volume_dimtag in all_volume_dimtags:
        if volume_dimtag not in dielectric_volume_dimtags:
            metal_volume_dimtags.append(volume_dimtag)


    # debugging
    '''
    missing_debug_log = "missing_tags.txt"
    if len(metal_volume_dimtags) != len(metal_dimtags_created_3D):
        print(f"We have a mismatch in metal volume count, {len(metal_volume_dimtags)} vs. {len(metal_dimtags_created_3D)} !")

        with open(missing_debug_log, "w") as file:
            for dimtag in metal_volume_dimtags:
                if dimtag not in metal_dimtags_created_3D:
                    file.write(f"{dimtag}\n")
        print(f"Missing dimtags written to file: missing_tags.txt")
        exit(2)
    else:
        if os.path.exists(missing_debug_log):
            os.remove(missing_debug_log)        
    '''        

    # cut metal volumes from dielectric volumes. A metal that reaches through a thin dielectric
    # can split it into several pieces, e.g. a TopMetal2 ring through Passive in the conformal
    # passivation stackup in a thermal model (all metals are volumes there): every piece keeps the
    # name of its dielectric, so all pieces end up in the same physical group and material
    dielectric_names = {tag: gmsh.model.getEntityName(dim=3, tag=tag) for _, tag in dielectric_volume_dimtags}
    if metal_volume_dimtags:
        outDimTags, outDimTagsMap = gmsh.model.occ.cut(dielectric_volume_dimtags, metal_volume_dimtags, -1, removeTool=False)
    else:
        # only sheet metals: no volume to cut, every dielectric stays one piece (gmsh refuses a cut without tools)
        outDimTagsMap = [[dimtag] for dimtag in dielectric_volume_dimtags]

    gmsh.model.occ.synchronize()

    dielectric_pieces = []
    for n, (_, original_tag) in enumerate(dielectric_volume_dimtags):
        # outDimTagsMap lists the objects first, in input order
        pieces = outDimTagsMap[n]
        if len(pieces) > 1:
            print(f'Dielectric "{dielectric_names[original_tag]}" is split into {len(pieces)} volumes by metals')
        for _, piece_tag in pieces:
            gmsh.model.setEntityName(dim=3, tag=piece_tag, name=dielectric_names[original_tag])
        dielectric_pieces.extend(pieces)
    dielectric_volume_dimtags = dielectric_pieces

    if elmer_thermal and thermal_plan['footprints']:
        # a coarse heat source must stay one simple box: cut the volumes it overlaps (the device's own Activ
        # shape, at the same height) away from it, so that fragment() below doesn't split it along their outlines
        coarse_names = {f'source_{layer}' for layer in thermal_plan['footprints']}
        coarse_dimtags = [(3, tag) for name, tags in thermalsource_dimtags_created_3D.items() if name in coarse_names
                          for tag in tags]
        _cut_volumes_from_coarse_sources(coarse_dimtags, dielectric_volume_dimtags, via_fill_factor_by_tag)

    # Now embed/fragment metal and dielectric volumes, return value geom_map keeps mapping between original tags and new tags after fragmenting

    geom_dimtags = [x for x in gmsh.model.occ.getEntities(dim=3)]
    # create dict with names for each original volume
    original_volume_names_dict ={}
    for dim, tag in geom_dimtags:
        name = gmsh.model.getEntityName(dim=3,tag=tag)
        original_volume_names_dict[tag] = name


    _, geom_map = gmsh.model.occ.fragment(geom_dimtags, [])   
    gmsh.model.occ.synchronize()


    # restore names with possibly new tag numbers
    if filled_layers:
        # EM volume-conductor mode: if a via and a regular conductor geometrically
        # overlap (e.g. a via drawn to extend slightly into its pad, for a
        # watertight boolean), fragment() above produces a shared piece that
        # appears in BOTH original entities' new_dimtag_list - whichever name is
        # written last below wins. Process vias first, then everything else, so a
        # conductor's name always overwrites a via's for any such shared region
        # (the conductor wins the overlap, matching regular circuit-design intent
        # of a via making contact into, not displacing, the conductor above/below it).
        other_indices, filled_indices = [], []
        for n, (dim, original_tag) in enumerate(geom_dimtags):
            (filled_indices if original_volume_names_dict[original_tag] in filled_layers else other_indices).append(n)
        name_restore_order = other_indices + filled_indices
    else:
        name_restore_order = range(len(geom_dimtags))
    # Priority: within drawn dielectric layers and within vias and conductors, the higher Priority is written last
    # and keeps the overlap; vias and conductors always after the dielectrics
    layer_by_name = {metal.name: metal for metal in metals_list.metals}
    dielectric_names = {dielectric.name for dielectric in dielectrics_list.dielectrics} | {'airbox'}
    name_restore_order = sorted(name_restore_order, key=lambda n: _overlap_class(
        original_volume_names_dict[geom_dimtags[n][1]], layer_by_name, dielectric_names))

    # fill factor follows the name through fragment(), in the same loop and order, so a
    # shared piece always gets the fill factor of whichever original also gave it its name
    fillfactor_by_tag = {}
    for n in name_restore_order:
        # we get a list with one or more new dimtags for each the original dimtag
        new_dimtag_list = geom_map[n]
        _, original_tag = geom_dimtags[n]
        name = original_volume_names_dict[original_tag]
        fill_factor = via_fill_factor_by_tag.get(original_tag, 1.0)
        for _, newdimtag in new_dimtag_list:
            gmsh.model.setEntityName(dim=3,tag=newdimtag, name=name)
            fillfactor_by_tag[newdimtag] = fill_factor

    gmsh.model.occ.synchronize()

    # dielectric volumes are not changed by fragmenting, so all other volumes after fragmenting must be metal
    metal_volume_dimtags = []
    all_volume_dimtags = gmsh.model.getEntities(3)
    for volume_dimtag in all_volume_dimtags:
        if volume_dimtag not in dielectric_volume_dimtags:
            metal_volume_dimtags.append(volume_dimtag)    

    # add ports 
    port_tags = []
    port_dimtags_created_2D = {}

    if not elmer_thermal:
        # regular EM simulation
        print('Adding ports ...')
        port_dimtags_created_2D, all_port_information_struct = add_ports (allpolygons, metals_list, simulation_ports)
        # create flat list of port dimtags
        
        for key in port_dimtags_created_2D.keys():
            for tag in port_dimtags_created_2D[key]:
                port_tags.append((2,tag))


    #  sheet metal tags, this is a flat list of dimtags, information on layer/material is only in sheet itself (getEntityName)
    geom_dimtags = [x for x in gmsh.model.occ.getEntities(dim=3)]
    geom_dimtags.extend(port_tags)
    geom_dimtags.extend(sheetlayer_dimtags)

    if elmer_thermal:
        # add thermal boundary dimtags
        thermal_boundary_dimtags = []
        for key in thermalboundary_dimtags_created_2D:
            tags = thermalboundary_dimtags_created_2D[key]
            for tag in tags:
                thermal_boundary_dimtags.append((2,tag))
        geom_dimtags.extend(thermal_boundary_dimtags)

    # sheet and volume names must be captured before fragment(), since fragment() can split
    # a sheet or a 3D volume into multiple new entities (e.g. where a sheet touches another
    # sheet, or touches/sits inside a volume boundary) and the new entities do not inherit
    # the original entity's name
    sheetlayer_names = {dimtag: gmsh.model.getEntityName(dim=dimtag[0], tag=dimtag[1]) for dimtag in sheetlayer_dimtags}
    volume_names_before_fragment = {dimtag: gmsh.model.getEntityName(dim=3, tag=dimtag[1]) for dimtag in geom_dimtags if dimtag[0] == 3}

    # fragment to insert 2D sheets into 3D volumes
    _, geom_map = gmsh.model.occ.fragment(geom_dimtags, [])
    gmsh.model.occ.synchronize()


    # Restore port, sheet and volume tags
    # restore names with possibly new tag numbers

    # 3D volume tags (dielectric and metal volumes), same pattern as after the first fragment() above
    final_fillfactor_by_tag = {}
    for n, new_dimtag_list in enumerate(geom_map):
        original_tag = geom_dimtags[n]
        if original_tag in volume_names_before_fragment:
            name = volume_names_before_fragment[original_tag]
            fill_factor = fillfactor_by_tag.get(original_tag[1], 1.0)
            for dim, tag in new_dimtag_list:
                gmsh.model.setEntityName(dim=dim, tag=tag, name=name)
                if dim == 3:
                    final_fillfactor_by_tag[tag] = fill_factor

    # Sheet tags
    restored_sheetlayer_dimtags = []
    for n, new_dimtag_list in enumerate(geom_map):
        # we get a list with one or more new dimtags for each the original dimtag
        original_tag = geom_dimtags[n]
        if original_tag in sheetlayer_dimtags:
            # the sheet might have been split into multiple pieces, re-apply the name to all of them
            layername = sheetlayer_names[original_tag]
            for dimtag in new_dimtag_list:
                dim, tag = dimtag
                gmsh.model.setEntityName(dim=dim, tag=tag, name=layername)
                restored_sheetlayer_dimtags.append(dimtag)
    sheetlayer_dimtags = restored_sheetlayer_dimtags


    # Port tags
    # The port might span across multiple dielectrics, then it will fall into multiple surfaces and we need all of them,
    for key in port_dimtags_created_2D.keys():
        for tag in port_dimtags_created_2D[key]:    
            for n, new_dimtag_list in enumerate(geom_map):
                original_dimtag = geom_dimtags[n]
                if tag==original_dimtag[1]:
                    newtags = []
                    # the port might span across multiple dielectrics, then it will fall into multiple surfaces and we need all of them
                    for dimtag in new_dimtag_list:
                        tag = dimtag[1]
                        newtags.append(tag)
                    port_dimtags_created_2D[key]=newtags
                    break

    # create dict for lookup of sheet metal layers and dimtags
    for dimtag in sheetlayer_dimtags:
        dim, tag = dimtag
        layername = gmsh.model.getEntityName(dim=2,tag=tag)
        metal_sheet_dict[layername].append(tag)

    # Thermal boundary tags
    if elmer_thermal:
        restored_thermalboundary_dimtags = []
        for n, new_dimtag_list in enumerate(geom_map):
            # we get a list with one or more new dimtags for each the original dimtag
            original_tag = geom_dimtags[n]
            if original_tag in thermal_boundary_dimtags:
                # thermal boundary was perhaps split into pieces, if it touches multiple volumes
                # get name of original surface 
                layername = gmsh.model.getEntityName(dim=2,tag=original_tag[1])
                for dimtag in new_dimtag_list:
                    dim, tag = dimtag
                    gmsh.model.setEntityName(dim=2,tag=tag, name=layername)
                    restored_thermalboundary_dimtags.append(dimtag)

        thermal_boundary_dimtags = restored_thermalboundary_dimtags

        # create dict for lookup of thermal boundary layer and dimtags
        for dimtag in thermal_boundary_dimtags:
            dim, tag = dimtag
            layername = gmsh.model.getEntityName(dim=2,tag=tag)
            thermal_boundary_dict[layername].append(tag)

        # heat source volumes after both fragment() calls, by name: a source box that partly overlaps
        # another volume (e.g. a via) is already split by the first fragment(), so its tag from
        # add_thermal_sources() no longer exists
        thermal_volume_dimtags = [(3, tag) for _, tag in gmsh.model.getEntities(3)
                                  if gmsh.model.getEntityName(3, tag) in thermal_volume_dict]



    # ----------------  ITERATE OVER VOLUMES AND PORTS TO CREATE PHYSICAL GROUPS -----------------

    # MESHING: Get list of boundary line tags of all metals, used to refine mesh along the edges

    # dictionary of boundary tags (for refinement) per layer, also used for port. Key is layername or port name.
    boundary_line_tags_dict = {}

    # via lateral (vertical) surfaces get collected separately from metal_surface_dict
    # while iterating below, then merged in afterwards - if a via's name were added to
    # metal_surface_dict mid-loop, any *later* volume instance of that same via layer
    # would hit the "if name in metal_surface_dict.keys()" branch below instead of the
    # via-specific one, and get its full unfiltered surface set (including the
    # horizontal mating faces this filtering is specifically meant to exclude)
    via_surface_dict = {}

    geom_dimtags = [x for x in gmsh.model.occ.getEntities(dim=3)]
    for dim, tag in geom_dimtags:
        name = gmsh.model.getEntityName(dim=3,tag=tag)
        if elmer_thermal and name in thermal_volume_dict.keys():
            # heat source, one source can have several volumes (one per polygon), all in the
            # same physical group, so they share one Body Force and its total power
            thermal_volume_dict[name].append(tag)

            # register all surfaces of 3d body also, so that they appear in mesh view in Paraview
            _, surfaceloops = gmsh.model.occ.getSurfaceLoops(tag)
            metal_surface_dict.setdefault(name, []).append(surfaceloops)
        elif name in metal_surface_dict.keys():
            # get all surfaces of 3d body
            _, surfaceloops = gmsh.model.occ.getSurfaceLoops(tag)
            metal_surface_dict[name].append(surfaceloops)   

            # if filled metals enabled, we create surfaces AND volume
            if filled_metals:
                metal_volume_dict[name].append(tag)
             
        elif name in metal_volume_dict.keys():
            metal_volume_dict[name].append(tag)

            # vias are volume-only above, but for Elmer thermal models we also register
            # their lateral (vertical) side surfaces as a physical group, for
            # meshing/visualization. Top/bottom mating faces stay attributed to the
            # metal layers the via connects to (they are already picked up by those
            # layers' own surface registration above), so only keep the vertical faces
            # here - including the mating faces would trip the "conductor layers touch"
            # duplicate-surface check below as a false positive, since a via touching
            # the metals above/below it is by design. Not needed (and not created) for
            # Palace RF models, where vias are handled purely as domain conductors.
            via_metal = metals_list.getbylayername(name)
            if elmer_thermal and via_metal is not None and via_metal.is_via:
                _, surfaceloops = gmsh.model.occ.getSurfaceLoops(tag)
                vertical_faces = [t for loop in surfaceloops for t in loop if is_vertical_surface(t)]
                if vertical_faces:
                    via_surface_dict.setdefault(name, []).append([vertical_faces])
            elif via_metal is not None and via_metal.is_metal and name in filled_layers:
                # volumized regular conductor gets no surface physical group (pure
                # domain conductor, like a via above), but mesh refinement near its
                # edges should still work - collect boundary curves the same way the
                # metal_surface_dict loop below does (see boundary_line_tags_dict).
                _, surfaceloops = gmsh.model.occ.getSurfaceLoops(tag)
                face_tags = [t for loop in surfaceloops for t in loop]
                if name not in boundary_line_tags_dict.keys():
                    boundary_line_tags_dict[name] = []
                for facetag in face_tags:
                    clt, ct = gmsh.model.occ.getCurveLoops(facetag)
                    for curvetag in ct:
                        boundary_line_tags_dict[name].extend(curvetag)
        elif name in dielectric_volume_dict.keys():
            dielectric_volume_dict[name].append(tag)
        elif name == "airbox":
            dielectric_volume_dict.setdefault('airbox', []).append(tag)   # one volume, or the air below and above the stack
            # get all surfaces 
            _, surfaceloops = gmsh.model.occ.getSurfaceLoops(tag)
            for surfaceloop in surfaceloops:
                airbox_surface_taglist.append(surfaceloop) 
        else:
            # this should not happen
            print(f"Found volume tag {tag} with name '{name}' which can't be assigned, abort")
            if 'unknown' not in metal_volume_dict:
                metal_volume_dict['unknown'] = []
            metal_volume_dict['unknown'].append(tag)
            # exit(2)

    # merge in via lateral surfaces now that the loop above is done (see comment
    # where via_surface_dict is created for why this can't be merged in mid-loop)
    for key, value in via_surface_dict.items():
        metal_surface_dict[key] = value


    # create lists where we store dictionaries with material name, physical group tag and physical group name
    physical_groups_3D = []
    physical_groups_2D = [] 
    physical_groups_ports = [] 

    # Elmer (EM and thermal): ElmerGrid keeps the name of a physical group only below a fixed tag number (volumes
    # 1000, surfaces 4000: MAXBODIES and MAXBCS in its egtypes.h) and ignores the others ("Index ... too high").
    # gmsh's automatic tags count surfaces and volumes together, so a model with many surface groups (e.g. unmerged
    # vias) pushed the dielectrics and heat sources past 1000, and case.sif, which finds bodies by name, lost their
    # materials and heat. For Elmer, volumes and surfaces are numbered separately from 1 (gmsh allows the same tag in
    # two dimensions, ElmerGrid keeps bodies and boundaries apart). Palace models keep gmsh's automatic tags.
    next_physical_tag = {2: 0, 3: 0}

    def physical_tag (dim):
        if not elmer:
            return -1
        next_physical_tag[dim] += 1
        return next_physical_tag[dim]

    # create physical group for metal volumes
    for key in metal_volume_dict.keys():
        volume_list = metal_volume_dict[key]
        if len(volume_list)>0:
            via_metal = metals_list.getbylayername(key)
            # the blocks of coarse devices and the via rectangles always take their fill factor (thermal only)
            thermal_fill = elmer_thermal and key in thermal_plan.get('fill_factor_layers', ())
            if via_metal is not None and ((fill_factor_correction and via_metal.is_via) or thermal_fill):
                # one physical group (and later one material) per range of similar fill factor
                buckets = _bucket_by_fill_factor([(tag, final_fillfactor_by_tag.get(tag, 1.0)) for tag in volume_list])
                via_material = materials_list.get_by_name(via_metal.material)
                print(f'Fill factor correction for {"via " if via_metal.is_via else ""}layer {key}: {len(buckets)} group(s)')
                used_groupnames = set()
                for i, bucket in enumerate(buckets):
                    groupname = f'{key}_x{bucket["mean_fill_factor"]:.2f}'
                    if groupname in used_groupnames:
                        # low fill factors in different groups can round to the same 2 digits
                        groupname = f'{groupname}_{i}'
                    used_groupnames.add(groupname)
                    phys_group = gmsh.model.addPhysicalGroup(3, bucket["tags"], tag=physical_tag(3))
                    gmsh.model.setPhysicalName(3, phys_group, groupname)
                    physical_groups_3D.append({"layername":key, "groupname":groupname, "grouptag":phys_group, "fill_factor":bucket["mean_fill_factor"]})
                    if _is_pec_material(via_metal.material) and elmer_thermal:
                        sigma_info = f'PEC material, copper heat conductivity = {PEC_THERMAL_EQUIVALENT.thermalcond*bucket["mean_fill_factor"]:.4g} W/mK'
                    elif _is_pec_material(via_metal.material):
                        sigma_info = 'PEC material, conductivity not scaled'
                    elif via_material is not None and elmer_thermal:
                        sigma_info = _thermal_conductivity_info(via_material, bucket["mean_fill_factor"])
                    elif via_material is not None:
                        sigma_info = f'sigma = {via_material.sigma*bucket["mean_fill_factor"]:.4g} S/m'
                    else:
                        sigma_info = f'material {via_metal.material} not found'
                    print(f'  {groupname}: {len(bucket["tags"])} volume(s), mean fill factor {bucket["mean_fill_factor"]:.3f}, {sigma_info}')
            else:
                phys_group = gmsh.model.addPhysicalGroup(3, volume_list, tag=physical_tag(3))
                gmsh.model.setPhysicalName(3, phys_group, key)
                # store, used when creating solver config file
                physical_groups_3D.append({"layername":key, "groupname":key, "grouptag":phys_group, "fill_factor":1.0})


    # create physical group for metal surfaces

    already_assigned_tags = [] # list to check duplicates from two metals overlapping

    # A port surface is deliberately drawn flush against its target conductor (zero
    # thickness, same z), so that the fragment() calls above merge the two into one
    # shared mesh face - required for FEM continuity, since the port's boundary
    # condition needs to sit right where current enters/leaves the conductor. That
    # shared face is still part of the conductor volume's own boundary loop
    # (collected below via getSurfaceLoops on the volume), so without this
    # exclusion it would end up in both the port's physical group AND a conductor
    # "Conductivity" physical group - which Palace/MFEM rejects outright ("A
    # non-periodic face cannot have multiple boundary elements!"). The port's own
    # boundary condition already covers that face electrically, so it's excluded
    # here rather than also being tagged as a generic conductor surface.
    port_surface_tags = {tag for tags in port_dimtags_created_2D.values() for tag in tags}

    # faces of hollow conductors that no saved volume has, see below
    hollow_conductor_end_faces = set()
    # Physical groups of hollow conductors that lost their top or bottom face that way. Palace's Conductivity boundary
    # assumes that two main faces share the current (Zs -> 2/(sigma h) when thin), so a conductor with one main face
    # needs "External": true (Zs -> 1/(sigma h)). A lost side wall or end face leaves both main faces: no change there.
    one_face_conductor_groups = set()

    # Elmer thermal: a face that two metal or via bodies share is an interior face, which heat simply crosses; the
    # "conductors must not touch" rule is about EM models. Examples: a heat source inside a conductor of its target
    # layer (an npn emitter in Activ), a contact passing through poly drawn on HEAT_RESISTOR (the stackup's Cont
    # starts at Activ level), a via touching a metal at its side wall. Thermal surface groups are only for viewing
    # (boundary conditions come from the constanttemp groups), so such a face stays in the first group. Heat
    # sources go last, so a face they share stays with the conductor around them.
    def is_heat_source(key):
        return elmer_thermal and key.startswith("source_")

    for key in sorted(metal_surface_dict.keys(), key=is_heat_source):
        surfaces_list = metal_surface_dict[key]
        hollow_conductor = not elmer_thermal and not metal_volume_dict.get(key)
        if len(surfaces_list)>0:

            i=0
            for surfaces in surfaces_list:
                i=i+1

                # all faces of this conductor body (top, bottom and side walls) share one group:
                # they get the same conductivity and thickness
                new_tags = []
                top_or_bottom_face_dropped = False

                all_tags = surfaces[0]
                for tag in all_tags:
                    if tag in port_surface_tags:
                        # this face belongs to a port, not a generic conductor
                        # surface - see port_surface_tags comment above
                        continue

                    # A hollow conductor (surface conductor model: its volume is not saved to the mesh)
                    # that reaches a simulation boundary with no air and no dielectric beyond it (zero
                    # margin and air_around on that side): its end face touches only the conductor's own
                    # volume, so no saved volume has this face. Palace/MFEM aborts on a boundary element
                    # like that. A face inside the model always has a second volume on its other side.
                    if hollow_conductor and len(gmsh.model.getAdjacencies(2, tag)[0]) < 2:
                        hollow_conductor_end_faces.add(tag)
                        _, _, face_zmin, _, _, face_zmax = gmsh.model.occ.getBoundingBox(2, tag)
                        if abs(face_zmax - face_zmin) < 10 * gmsh.option.getNumber("Geometry.Tolerance"):
                            top_or_bottom_face_dropped = True
                        continue

                    # we should not have this in list
                    if tag not in already_assigned_tags:
                        already_assigned_tags.append(tag)
                        new_tags.append(tag)
                    elif elmer_thermal:
                        # an interior face of a thermal model, see above
                        continue
                    else:
                        print("ERROR in XML stackup definition:")
                        print(f"   Polygon on conductor layer {key} touches another conductor layer (overlapping surface), this is invalid.")
                        print("   Make sure different 'conductor' layers never touch directly, use 'via' layer for connecting to metal layers!")
                        exit(101)

                if len(new_tags)>0:
                    phys_group = gmsh.model.addPhysicalGroup(2, new_tags, tag=physical_tag(2))
                    group_name = f"{key}_{i}"
                    gmsh.model.setPhysicalName(2, phys_group, group_name)
                    # store, used when creating solver config file
                    physical_groups_2D.append({"layername":key, "groupname":group_name, "grouptag":phys_group })
                    if top_or_bottom_face_dropped:
                        one_face_conductor_groups.add(phys_group)
                        print(f"Note: {group_name} has its top or bottom face on the simulation boundary, "
                              "its other main face carries all the current (Palace: External)")

                # add for edge mesh refinement also
                if key not in boundary_line_tags_dict.keys():
                    boundary_line_tags_dict[key]=[]
                for tag in all_tags:
                    clt, ct = gmsh.model.occ.getCurveLoops(tag)
                    for curvetag in ct:
                        boundary_line_tags_dict[key].extend(curvetag)     


    # create physical group for dielectric stackup volumes
    for key in dielectric_volume_dict.keys():
        volume_list = dielectric_volume_dict[key]
        if len(volume_list)>0:
            phys_group = gmsh.model.addPhysicalGroup(3, volume_list, tag=physical_tag(3))
            gmsh.model.setPhysicalName(3, phys_group, key)            
            # store, used when creating solver config file
            physical_groups_3D.append({"layername":key, "groupname":key, "grouptag":phys_group, "fill_factor":1.0})


    # create physical groups for metal sheet layers (resistors)
    for key in metal_sheet_dict.keys():
        surface_list = metal_sheet_dict[key]
        if len(surface_list)>0:
            phys_group = gmsh.model.addPhysicalGroup(2, surface_list, tag=physical_tag(2))
            gmsh.model.setPhysicalName(2, phys_group, key)            
            # store, used when creating solver config file
            physical_groups_2D.append({"layername":key, "groupname":key, "grouptag":phys_group })            

        # add for edge mesh refinement also
        if key not in boundary_line_tags_dict.keys():
            boundary_line_tags_dict[key]=[]
        for tag in surface_list:
            try:
                clt, ct = gmsh.model.occ.getCurveLoops(tag)
                for curvetag in ct:
                    boundary_line_tags_dict[key].extend(curvetag)     
            except:
                print(f"Exception when adding sheet layer boundaries to boundary_line_tags_dict")        
                exit(1)



    # create physical group for port surfaces
    for key in port_dimtags_created_2D.keys():
        porttag_list = port_dimtags_created_2D[key]
        phys_group = gmsh.model.addPhysicalGroup(2, porttag_list, tag=physical_tag(2))
        gmsh.model.setPhysicalName(2, phys_group, key)               
        # store, used when creating solver config file
        physical_groups_ports.append({"layername":"Port", "groupname":key, "grouptag":phys_group })
        
        # add for edge mesh refinement also
        if key not in boundary_line_tags_dict.keys():
            boundary_line_tags_dict[key]=[]
        for tag in porttag_list:
            try:
                clt, ct = gmsh.model.occ.getCurveLoops(tag)
                for curvetag in ct:
                    boundary_line_tags_dict[key].extend(curvetag)     
            except:
                print(f"Exception when assigning surface for port {key}, possible overlap of port and metal.\nCheck if port from/to/target layers are correct!")        
                exit(1)


    # create physical group for thermal volumes
    if elmer_thermal:
        for key in thermal_volume_dict.keys():
            volume_list = thermal_volume_dict[key]
            if len(volume_list)>0:
                phys_group = gmsh.model.addPhysicalGroup(3, volume_list, tag=physical_tag(3))
                gmsh.model.setPhysicalName(3, phys_group, key)

                # get the material of the target layer for this source
                targetname = "unknown thermal"
                if "source_" in key:
                    source_layer = int(key.replace("source_",""))
                    source = thermal_objects.get_object_by_layernumber(source_layer)
                    if source is not None:
                        targetname = source.target_layername
                    
                # store, used when creating solver config file
                physical_groups_3D.append({"layername":targetname, "groupname":key, "grouptag":phys_group, "fill_factor":1.0})


        for key in thermal_boundary_dict.keys():
            boundary_list = thermal_boundary_dict[key]
            if len(boundary_list)>0:
                phys_group = gmsh.model.addPhysicalGroup(2, boundary_list, tag=physical_tag(2))
                gmsh.model.setPhysicalName(2, phys_group, key)

                # get the material of the target layer for this source
                targetname = "unknown thermal"
                if "constanttemp" in key:
                    source_layer = int(key.replace("constanttemp_",""))
                    source = thermal_objects.get_object_by_layernumber(source_layer)
                    if source is not None:
                        targetname = source.target_layername
                    
                # store, used when creating solver config file
                physical_groups_2D.append({"layername":targetname, "groupname":key, "grouptag":phys_group })  


    gmsh.model.occ.synchronize()
    # gmsh.fltk.run()

    # ----------------  PORT CONFIG METADATA JSON FILE -----------------

    # we start from all_port_information_struct metadata that was created by add_ports() above
    if not elmer_thermal:
        # add units to port information
        all_port_information_struct['unit'] = unit
        # add model name
        all_port_information_struct['name'] = model_basename
        # de-embedding in combine_extend_snp.py: calibrated at port walls, estimated port inductance elsewhere, 'none' = raw only
        if get_optional_setting(settings, 'deembedding', None) == 'none':
            all_port_information_struct['deembedding'] = 'none'
        if port_walls is not None:
            all_port_information_struct['port_walls'] = util_calibration.port_information_record(port_walls)

        # write JSON with port information to Palace outputmodel directory
        port_information_file = os.path.join(sim_path, 'port_information' + config_suffix + '.json')
        with open(port_information_file, 'w', encoding='utf-8') as f:
            json.dump(all_port_information_struct, f, ensure_ascii=False, indent=4)
        f.close()

   

    def get_material_from_layer_or_dielectric_name (layername):
        return _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)


    # ----------------  PALACE CONFIG  -----------------

    # --------- config header ----------------
    config_data = {}    # data structure to hold the config file data
 
    problem =  {
            "Type": "Driven",
            "Verbose": 2,
            "Output": data_dir
        }
    config_data['Problem'] = problem

    # refinement value controls adaptive mesh refinement
    # always write this control block, even when 0 iterations specified, because user can then edit json himself
    #
    # Investigated (not implemented): an HFSS-style two-stage AMR, where a first Palace run
    # meshes cheaply at only 1-2 frequencies (SaveAdaptMesh: true) and a second run loads that
    # adapted mesh (config["Model"]["Mesh"] pointed at the .mesh file, MaxIts: 0) for one
    # full-band sweep on the fixed mesh, instead of paying for the full sweep on every AMR pass.
    # The mesh hand-off mechanism works (Palace accepts SaveAdaptMesh's MFEM-native .mesh file
    # directly as Model.Mesh input, and reproduces matching S-parameters), but on a real test
    # case (2-port inductor, ~250k unknowns after 2 AMR passes) the two-stage total was SLOWER
    # than the existing single-stage flow (152s vs 124s) - because AdaptiveTol's PROM-based
    # adaptive frequency sweep already keeps "full sweep every AMR pass" cheap (only ~15-20
    # full-order solves get interpolated across the whole band, not one solve per sample), and a
    # fresh second Palace invocation pays its own fixed overhead (mesh preprocessing, operator
    # construction, preconditioner setup, a final error-estimate pass) that ate up the savings
    # from the cheaper AMR stage. Not worth the added complexity unless a future, much larger
    # model shows the fixed per-invocation overhead becoming a small fraction of total time.
    Refinement = {
        "UniformLevels": 0,
        "Tol": amr_tol,
        "MaxIts": adaptive_mesh_iterations,
        "MaxSize": amr_max_dof,
        "Nonconformal": not adaptive_mesh_conformal,
        "UpdateFraction": 0.7,
        "SaveAdaptMesh": save_adaptive_mesh
    }

    model =  {
            "Mesh": model_basename + '.msh',
            "L0": unit,
            "Refinement": Refinement
        }
    config_data['Model'] = model

    # user defined sweep
    sweep = []
    
    if (fstart is not None) and (fstop is not None):
        linear = {
                "Type": "Linear",
                "MinFreq": fstart/1e9,
                "MaxFreq": fstop/1e9,
                "FreqStep": fstep/1e9,
                "SaveStep": 0                        
            }

        sweep.append(linear)    
    
    # add f_discrete_list, this might have the value that replaces user input 0 GHz
    if len(f_discrete_list) > 0:
        # Discrete frequencies list values for Palace must be in GHz, divide by 1e9
        f_discrete_list_GHz = [f / 1e9 for f in f_discrete_list]
        discrete = {
                    "Type": "Point",
                    "Freq": f_discrete_list_GHz,
                    "SaveStep": 0,
        }

        sweep.append(discrete)


    # add f_dump_list for frequencies where we request dump file at every sample
    if len(f_dump_list) > 0:
        # Discrete frequencies list values for Palace must be in GHz, divide by 1e9
        f_dump_list_GHz = [f / 1e9 for f in f_dump_list]
        dump = {
                    "Type": "Point",
                    "Freq": f_dump_list_GHz,
                    "SaveStep": 1,
        }

        sweep.append(dump)


    allsamples = {
                  "Samples":sweep,
                  "AdaptiveTol": AdaptiveTol
                  }



    solver = {
            "Linear": {
                "Type": "Default",
                "KSPType": "GMRES",
                "Tol": solver_tol,
                "MaxIts": solver_maxits,
                "ComplexCoarseSolve": complex_coarse_solve
            },
            "Order": order,
            "Device": "CPU"
            }

    # Without adaptive mesh refinement, the error estimate after each field solution is only reported
    # (error-indicators.csv); with Palace's default tolerance of 1e-6 it took 22..52 % of the run time
    # in tests. With 1e-2 it takes a tenth of that, the reported value changes by about 2 % and the
    # S-parameters not at all. With refinement the estimate steers the mesh: Palace's default is kept.
    if adaptive_mesh_iterations == 0:
        solver["Linear"]["EstimatorTol"] = 1e-2

    solver['Driven'] = allsamples
    if not elmer_thermal:
        print(f"Palace linear solver: ComplexCoarseSolve={complex_coarse_solve}, MaxIts={solver_maxits}, Tol={solver_tol:g}")


    config_data['Solver'] = solver


    # DOMAINS: iterate over physical_groups_3D 
    # keys: "layername", "groupname", "grouptag", "fill_factor"

    Palace_materials = []

    for item in physical_groups_3D:
        # items can be from via layer, filled/solid metal volume, or dielectric stackup

        layername = item["layername"]
        groupname = item["groupname"]
        grouptag = item["grouptag"]
        fill_factor = item.get("fill_factor", 1.0)
        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            if elmer_thermal:
                # no Palace output for a thermal model
                continue
            # PEC via or filled/solid metal: Palace has no ideal-conductor volume, approximate
            # with a fixed very high but finite conductivity domain instead
            print(f'Layer "{metal.name}" uses the reserved "PEC" material - approximated as a '
                  f'{PEC_VIA_EQUIVALENT_CONDUCTIVITY:.0e} S/m conductivity domain, since Palace '
                  f'has no ideal-conductor volume.')
            Palace_material = {}
            Palace_material['Attributes'] = [grouptag]
            Palace_material['Permittivity'] = 1.0
            if metal.is_via:
                # anisotropic conductivity so that merged via array don't carry (much) xy current
                xy_sigma = PEC_VIA_EQUIVALENT_CONDUCTIVITY/10
                Palace_material['Conductivity'] = [xy_sigma, xy_sigma, PEC_VIA_EQUIVALENT_CONDUCTIVITY]
            else:
                Palace_material['Conductivity'] = PEC_VIA_EQUIVALENT_CONDUCTIVITY
            Palace_materials.append(Palace_material)
            continue

        material = get_material_from_layer_or_dielectric_name(layername)

        if material is not None:
            Palace_material = {}
            Palace_material['Attributes'] = [grouptag]
            Palace_material['Permittivity'] = material.eps

            if metal is not None and not metal.is_dielectric:
                if metal.is_via:
                    # anisotropic conductivity so that merged via array don't carry (much) xy current,
                    # scaled by the fill factor of merged via arrays (1.0 unless fill_factor_correction)
                    sigma_eff = material.sigma * fill_factor
                    xy_sigma = sigma_eff/10
                    Palace_material['Conductivity']=[xy_sigma, xy_sigma, sigma_eff]
                else:    
                    Palace_material['Conductivity']=material.sigma
            else:
                # dielectric of the stack or drawn layer with Type="dielectric"
                if material.tand > 0:
                    # regular dielectric: loss tangent only (was lost in the mesh redesign, 94985ac)
                    Palace_material['LossTan']=material.tand
                else:
                    # not a metal, but we also have conductivity in stackup substrate
                    Palace_material['Conductivity']=material.sigma

            Palace_materials.append(Palace_material)
        else:    
            # nothing found in XML stackup materials
            if layername == 'airbox':
                Palace_material = {}
                Palace_material['Attributes'] = [grouptag]
                Palace_material['Permittivity'] = 1.0
                Palace_materials.append(Palace_material)
            else:
                # this should not happen!
                print(f'No material found for this volume: {layername} {groupname}')



    postprocessing =  {
                "Energy": [],
                "Probe": []
            }

    domains={}
    domains['Materials']=Palace_materials
    domains['Postprocessing']=postprocessing
    config_data['Domains'] = domains


    # CONDUCTORS: iterate over physical_groups_2D 

    boundaries = {}
    Palace_conductors = []
    Palace_impedances = []
    Palace_PEC_layer_grouptags = []

    for item in physical_groups_2D:
        # items can be from surface of metal conductor
        layername, groupname, grouptag = item.values()

        if is_heat_source(layername):
            # surface of a heat source in a thermal model: not a layer of the stackup, nothing to look up
            continue

        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            if elmer_thermal:
                # no Palace output for a thermal model
                continue
            if metal.is_metal or metal.is_sheet:
                # ideal conductor: goes into the Boundaries.PEC group instead of
                # Conductivity/Impedance - merged in below with the airbox PEC faces
                Palace_PEC_layer_grouptags.append(grouptag)
            # metal.is_via: no boundary needed, same as a regular via lateral surface below
            continue

        material = get_material_from_layer_or_dielectric_name(layername)

        if material is not None:

            if metal is not None:

                # check that use of conductor or sheet matches material definition
                if material.type == "CONDUCTOR" and metal.is_sheet:
                    print('Invalid material assignment: sheet layer ', metal.name, ' must use a resistor material!')
                    exit(1)

                if material.type == "RESISTOR" and not metal.is_sheet:
                    print('Invalid material assignment: resistor material mapping only valid for sheet layers, not for ', metal.name)
                    exit(1)

                if metal.is_metal:
                    # regular metal
                    Palace_conductor = {}
                    Palace_conductor['Attributes'] = [grouptag]

                    # regular conductor
                    Palace_conductor['Conductivity'] = material.sigma
                    Palace_conductor['Thickness'] = metal.thickness
                    if grouptag in one_face_conductor_groups:
                        Palace_conductor['External'] = True
                    Palace_conductors.append(Palace_conductor)

                elif metal.is_sheet:
                    # sheet metal for resistors etc
                    Palace_impedance = {}
                    Palace_impedance['Attributes'] = [grouptag]
                    Palace_impedance['Rs'] = material.Rs
                    Palace_impedances.append(Palace_impedance) # append to global list
                elif metal.is_via:
                    # via lateral surface (Elmer thermal only, for mesh refinement/visualization) -
                    # the via itself is already a domain conductor via physical_groups_3D, so no
                    # boundary condition is needed for its surface
                    pass
                else:
                    # we should never get here
                    print(f'Invalid surface found, layer {metal}, physical group {grouptag}')
        else:    
            # this should not happen!
            print(f'No material found for this conductor: {layername} {groupname}')



    boundaries['Conductivity']= Palace_conductors
    config_data['Boundaries'] = boundaries


    # PORTS
    Palace_lumpedports = []

    # the physical groups of one port: one for a single shape, one per element for several shapes on its layer
    port_groups = {}
    for item in physical_groups_ports:
        layername, portname, grouptag = item.values()
        port_groups.setdefault(port_number_from_group(portname), []).append(grouptag)

    for portnum, grouptags in port_groups.items():
        Palace_lumpedport = {}
        port = simulation_ports.get_port_by_number(portnum)

        # find in which excitation group the port is, defaults to boolean false
        excite_group = False
        for idx, group in enumerate(excite_ports):
            if portnum in group:
                excite_group = portnum

        Palace_lumpedport['Index'] = portnum
        Palace_lumpedport['R'] = port.port_Z0
        if len(grouptags) == 1:
            Palace_lumpedport['Direction'] = port.direction.upper()
            Palace_lumpedport['Excitation'] = excite_group
            Palace_lumpedport['Attributes']=[grouptags[0]]
        else:
            # multielement lumped port: the elements add in parallel, the port impedance stays R
            # (Palace gives each of the n elements n*R)
            Palace_lumpedport['Excitation'] = excite_group
            Palace_lumpedport['Elements'] = [{'Attributes': [tag], 'Direction': port.direction.upper()}
                                             for tag in grouptags]
        Palace_lumpedports.append(Palace_lumpedport)

    boundaries['LumpedPort'] = Palace_lumpedports


    # AIRBOX
    if not elmer_thermal:
        PEC_boundaries = []
        PML_boundaries = []
        PMC_boundaries = []

        # Classify the true exterior faces of the whole fragmented assembly (dielectrics +
        # airbox + metals, already glued by the fragment() calls above) by which of the 6
        # target boundary planes each one lies on - rather than assuming the airbox volume's
        # own face loop always has exactly 6 faces in a fixed order. That assumption breaks
        # whenever any air_around side is 0: the airbox's internal cavity (normally a fully
        # enclosed, topologically separate shell) then breaches open through that side, so its
        # side walls merge into the airbox's own outer loop, inflating its face count well past
        # 6 (empirically confirmed: 23 faces for a single zero-margin side across a multi-layer
        # stack) - even though the true exterior boundary is still exactly 6 sides, some of
        # which now belong to a dielectric volume instead of the airbox where its margin is 0.
        #
        # gmsh.model.getBoundary(..., combined=True) returns only faces owned by exactly one
        # volume - i.e. genuine exterior faces - which correctly excludes the internal
        # dielectric/airbox interface faces regardless of which topological loop gmsh's
        # getSurfaceLoops() groups them into.
        geom_tol = gmsh.option.getNumber("Geometry.Tolerance")
        boundary_face_tol = 10 * geom_tol

        side_order = ['xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax']
        axis_of_side = {'xmin':0, 'xmax':0, 'ymin':1, 'ymax':1, 'zmin':2, 'zmax':2}

        all_volume_dimtags = gmsh.model.occ.getEntities(dim=3)
        exterior_faces = gmsh.model.getBoundary(all_volume_dimtags, combined=True, oriented=False, recursive=False)

        # Resistor sheet layers and port faces can end up coplanar with an airbox target
        # plane (e.g. a zero-margin air_around side, or a via-port sitting at the domain
        # edge) - fragment() then glues them into the volume's true exterior boundary, so
        # getBoundary(combined=True) reports them as genuine exterior faces. They must not
        # receive an airbox PEC/PML/PMC boundary condition on top of their own port/sheet
        # boundary, so exclude them before side-matching.
        excluded_face_tags = {tag for _, tag in sheetlayer_dimtags}
        excluded_face_tags.update(tag for tags in port_dimtags_created_2D.values() for tag in tags)
        # getBoundary() above counts the hollow conductors' volumes too, which are not in the mesh
        excluded_face_tags.update(hollow_conductor_end_faces)

        faces_by_side = {name: [] for name in side_order}
        unmatched_faces = []

        for dim, tag in exterior_faces:
            if tag in excluded_face_tags:
                continue
            fxmin, fymin, fzmin, fxmax, fymax, fzmax = gmsh.model.occ.getBoundingBox(2, tag)
            bbox_min = (fxmin, fymin, fzmin)
            bbox_max = (fxmax, fymax, fzmax)
            matched = None
            for name in side_order:
                axis = axis_of_side[name]
                target = airbox_bounds[name]
                if abs(bbox_min[axis]-target) < boundary_face_tol and abs(bbox_max[axis]-target) < boundary_face_tol:
                    matched = name
                    break
            if matched:
                faces_by_side[matched].append(tag)
            else:
                unmatched_faces.append(tag)

        if unmatched_faces:
            print(f'WARNING: {len(unmatched_faces)} exterior face(s) could not be matched to any of the 6 boundary sides: {unmatched_faces}')

        for idx, side in enumerate(side_order):
            bc_type = boundary_condition[idx]
            faces = faces_by_side[side]
            if len(faces) == 0:
                print(f"WARNING: no exterior face found for simulation boundary side '{side}' (target {airbox_bounds[side]}). No '{bc_type}' boundary applied there.")
            for boundary in faces:
                if bc_type == 'PEC':
                    PEC_boundaries.append(boundary)
                elif bc_type == 'PML' or bc_type == 'ABC':
                    PML_boundaries.append(boundary)
                elif bc_type == 'PMC':
                    PMC_boundaries.append(boundary)
                else:
                    print('Error: Boundary condition ', bc_type, ' is not supported. Use ABC, PML, PEC or PMC only.')
                    exit(1)

        # An absorbing boundary right at a conductor changes the result, in every conductor model. See
        # "Conductors at the simulation boundary" in the user guide.
        layers_at_absorbing_side = {}
        for poly in allpolygons.polygons:
            metal = metals_list.getbylayernumber(poly.layernum)
            if metal is None or metal.is_dielectric:
                continue
            extent = {'xmin':poly.xmin, 'xmax':poly.xmax, 'ymin':poly.ymin, 'ymax':poly.ymax, 'zmin':metal.zmin, 'zmax':metal.zmax}
            for idx, side in enumerate(side_order):
                if boundary_condition[idx] in ('ABC', 'PML') and abs(extent[side]-airbox_bounds[side]) < boundary_face_tol:
                    layers_at_absorbing_side.setdefault(side, set()).add(metal.name)
        for side, layer_names in layers_at_absorbing_side.items():
            print(f"WARNING: the absorbing boundary at {side} touches {', '.join(sorted(layer_names))}. This changes the "
                  "result of a conductor or resistor there. Keep some air on that side, unless you have checked that this doesn't matter.")


        phys_group_PML = gmsh.model.addPhysicalGroup(2, PML_boundaries, tag=physical_tag(2))
        gmsh.model.setPhysicalName(2, phys_group_PML, 'Absorbing_boundary')

        phys_group_PEC = gmsh.model.addPhysicalGroup(2, PEC_boundaries, tag=physical_tag(2))
        gmsh.model.setPhysicalName(2, phys_group_PEC, 'PEC_boundary')

        phys_group_PMC = gmsh.model.addPhysicalGroup(2, PMC_boundaries, tag=physical_tag(2))
        gmsh.model.setPhysicalName(2, phys_group_PMC, 'PMC_boundary')


        # config file entry for absorbing simulation boundary (we have no real PML yet, use 2nd order absorbing)
        Palace_absorbing_boundaries = {}
        Palace_absorbing_boundaries['Attributes']=[phys_group_PML] # absorbing simulation_boundary
        Palace_absorbing_boundaries['Order']=2 

        # config file entry for PEC simulation boundary - merges the outer airbox PEC faces
        # with any conductor/sheet layer surfaces that used the reserved "PEC" material
        # (Palace's "Attributes" is just a list of mesh attribute IDs sharing this one
        # boundary type, so per-layer physical groups don't need to be merged at the gmsh level)
        Palace_PEC_boundaries = {}
        Palace_PEC_boundaries['Attributes']=[phys_group_PEC] + Palace_PEC_layer_grouptags # PEC simulation_boundary

        # config file entry for PEC simulation boundary
        Palace_PMC_boundaries = {}
        Palace_PMC_boundaries['Attributes']=[phys_group_PMC] # PMC simulation_boundary


        boundaries['Conductivity']= Palace_conductors
        boundaries['LumpedPort'] = Palace_lumpedports
        if len(Palace_impedances) > 0:
            boundaries['Impedance']   = Palace_impedances
        if len(PML_boundaries) > 0:
            boundaries['Absorbing']   = Palace_absorbing_boundaries
        if len(PEC_boundaries) > 0 or len(Palace_PEC_layer_grouptags) > 0:
            boundaries['PEC']   = Palace_PEC_boundaries
        if len(PMC_boundaries) > 0:
            boundaries['PMC']   = Palace_PMC_boundaries


        config_data['Boundaries'] = boundaries    


    # write Palace JSON simulation config file now, so that we can verify it while geometry is open in gmsh GUI
    if not elmer: # create Palace when not Elmer solver requested
        with open(config_name, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=4)
        f.close()



    # ----------------  ELMER CONFIG  -----------------

    # Optional output for Elmer FEM solver
    if elmer:

        if not elmer_thermal:
            # RF EM simulation
            Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC = _elmer_em_config(
                physical_groups_3D, physical_groups_2D, metals_list, materials_list, dielectrics_list)

            # PORTS
            Elmer_ports = []
            for item in physical_groups_ports:
                layername, portname, grouptag = item.values()

                if '_' in portname:
                    print(f'ERROR: port {port_number_from_group(portname)} has several shapes on its port layer, '
                          'or its shape is drawn with an area (a tube port): a multielement port. '
                          'This is supported for Palace only, not for Elmer.')
                    exit(1)
                portnum = int(portname.replace('P',''))
                port = simulation_ports.get_port_by_number(portnum)
                Elmer_port_boundary = {}
                Elmer_port_boundary['name'] = portname
                Elmer_port_boundary['portnum'] = portnum
                Elmer_port_boundary['Z0'] = port.port_Z0


                # convert direction to number for Elmer
                if 'X' in port.direction.upper():
                    direction = 1
                elif 'Y' in port.direction.upper():
                    direction = 2
                else:
                    direction = 3
                # polarity
                if '-' in port.direction:
                    direction = - direction
                Elmer_port_boundary['direction'] = direction
                Elmer_ports.append(Elmer_port_boundary)



            # write simulation frequencies for Elmer
            elmer_freq_file = os.path.join(sim_path, 'frequencies.dat')
            num_frequencies = util_elmer.write_elmer_frequencies (elmer_freq_file, 
                                                                    fstart, 
                                                                    fstop, 
                                                                    fstep, 
                                                                    f_discrete_list, 
                                                                    f_dump_list)

            # write *.sif file for Elmer
            elmer_physics_file = os.path.join(sim_path, 'physics.sif')
            util_elmer.write_elmer_physics_file (unit,
                                                    elmer_physics_file,
                                                    num_frequencies,
                                                    Elmer_materials,
                                                    Elmer_bodies,
                                                    Elmer_boundaries,
                                                    Elmer_boundaries_PEC,
                                                    Elmer_ports,
                                                    PEC_boundaries,
                                                    PML_boundaries,
                                                    PMC_boundaries,
                                                    f_dump_list=f_dump_list)




            # write_case_and_solver_files (targetdir, order, iterative) 
            util_elmer.write_case_and_solver_files (sim_path, order, iterative, ELMER_MPI_THREADS=ELMER_MPI_THREADS)

            with open(os.path.join(sim_path, 'ELMERSOLVER_STARTINFO'), "w") as f:
                f.write('case.sif\n')

        else:
            # Elmer thermal
            _write_elmer_thermal_model(sim_path, unit, physical_groups_3D, physical_groups_2D, metals_list,
                                       materials_list, dielectrics_list, thermal_objects, elmer_thermal_iterative,
                                       heat_flux_output)
            util_thermal_devices.write_sources_record(
                sim_path, thermal_plan, thermal_objects, stackup=getattr(metals_list, 'xml_filename', None),
                gds=(getattr(allpolygons, 'gds_source', None) or {}).get('filename'), materials_list=materials_list)

    
    if save_gmsh_geometry:
        # write "raw" geometry with no mesh, so that we can open in gmsh
        gmsh.write(geo_name)


    # -------------- MESH REFINEMENT ------------------
    if True:

        # OPTIONAL: MESH IN SILICON
        # 
        # We can add some higher mesh density at the upper end of silicon
        # To do so, we need to get the z position of the topmost semiconductor

        z_semi = -math.inf  # maximum z position for semiconductors in stackup, default at minus infinity

        # dielectrics from stackup
        for dielectric in dielectrics_list.dielectrics:
            # get CSX material object for this dielectric layers material name
            materialname = dielectric.material
            material = materials_list.get_by_name(materialname)
            
            if material.sigma > 0:
                z_semi = max(z_semi, dielectric.zmax)



        # REFINE MESH AT CONDUCTORS (SURFACES)

        def refine_along_boundary (boundary_line_tags, refined_cellsize_value, i, size_max=None, dist_max=None):
            """Create mesh field for given boundary line tags, with specified cellsize value, place extra vertices and save mesh field


            Args:
                boundary_line_tags (list of int): line tags where to place refined cellsize
                refined_cellsize_value (float): refined cellsize in micron
                i (int): index of mesh size field for gmsh (couting upwards, returns the next index)
                size_max, dist_max (float): the size the mesh grows to, and over which distance (default for both:
                    max_cellsize_air; Elmer thermal: the cell maximum size, at THERMAL_MESH_GROWTH)

            Returns:
                int: next index
            """
            size_max = max_cellsize_air if size_max is None else size_max
            dist_max = max_cellsize_air if dist_max is None else dist_max
            # resample along boundaries, i.e. place points along the boundaries
            # The gmsh Distance field measures the distance to points sampled along each curve, with the
            # same number of points ("Sampling") on every curve of the field. Between two samples the
            # distance is overestimated by up to half the sample spacing, so a long curve with too few
            # samples gets a coarser mesh than requested. Space the samples at most refined_cellsize/2
            # apart (r/4 would cost about 20% more meshing time).
            # Each Distance field costs one search per mesh size evaluation, so use one field, sampled
            # for the longest curve. Only if that gives too many points (many curves and a few long
            # ones, short curves are then heavily oversampled), split the curves into a short and a
            # long group with the fewest points in total.
            max_spacing = refined_cellsize_value / 2
            max_points = 5e6
            curves = sorted(set(boundary_line_tags))  # each curve is listed once per adjacent face
            if len(curves) == 0:
                return i
            sampling_of = {curve: max(2, math.ceil(gmsh.model.occ.getMass(1, curve) / max_spacing) + 1) for curve in curves}
            curves.sort(key=lambda curve: sampling_of[curve])
            n = len(curves)
            max_sampling = sampling_of[curves[-1]]
            if n * max_sampling <= max_points:
                curves_by_sampling = {max_sampling: curves}
            else:
                # short group curves[:k] sampled for curves[k-1], long group sampled for the longest curve
                k = min(range(1, n), key=lambda k: k * sampling_of[curves[k-1]] + (n - k) * max_sampling)
                curves_by_sampling = {sampling_of[curves[k-1]]: curves[:k]}
                curves_by_sampling.setdefault(max_sampling, []).extend(curves[k:])

            for sampling, curves in sorted(curves_by_sampling.items()):
                gmsh.model.mesh.field.add("Distance", i)
                gmsh.model.mesh.field.setNumbers(i, "CurvesList", curves)
                gmsh.model.mesh.field.setNumber(i, "Sampling", sampling)

                i = i + 1
                # We then define a `Threshold' field, which uses the return value of the
                # `Distance' field 1 in order to define a simple change in element size
                # depending on the computed distances
                #
                # SizeMax -                     /------------------
                #                              /
                #                             /
                #                            /
                # SizeMin -o----------------/
                #          |                |    |
                #        Point         DistMin  DistMax
                gmsh.model.mesh.field.add("Threshold", i)
                gmsh.model.mesh.field.setNumber(i, "InField", i-1)  # number of this field definition
                gmsh.model.mesh.field.setNumber(i, "SizeMin", refined_cellsize_value)
                gmsh.model.mesh.field.setNumber(i, "SizeMax", size_max)
                gmsh.model.mesh.field.setNumber(i, "DistMin", 0)
                gmsh.model.mesh.field.setNumber(i, "DistMax", dist_max)

                fields_list.append(i)
                i = i + 1
            return i


        def refine_stacked_edges (i, size_max, transition):
            """Elmer thermal: refine the mesh at conductor edges stacked on one vertical plane (find_stacked_edges()),
            to STACKED_EDGE_CELLSIZE or to settings['stacked_edge_refinement'] if that is a number.

            Returns:
                int: next index of the mesh size fields
            """
            tolerance = gmsh.option.getNumber("Geometry.Tolerance")
            curve_tags = sorted({tag for key, tags in boundary_line_tags_dict.items() if not key.startswith("source_")
                                 for tag in tags})
            curves = []
            for tag in curve_tags:
                if gmsh.model.getType(1, tag) != "Line":
                    continue
                ends = gmsh.model.getBoundary([(1, tag)], oriented=False)
                if len(ends) != 2:
                    continue
                curves.append((tag, *(tuple(gmsh.model.getValue(0, point, [])) for _, point in ends)))
            stacked = find_stacked_edges(curves, tolerance)
            if not stacked:
                return i
            if isinstance(stacked_edge_refinement, numbers.Number) and not isinstance(stacked_edge_refinement, bool):
                size = stacked_edge_refinement
            else:
                size = STACKED_EDGE_CELLSIZE / unit
            size = min(size, size_max)
            # for the message on zero-volume elements below
            stacked_edges['size'] = size
            stacked_edges['segments'] = [(p0, p1) for tag, p0, p1 in curves if tag in stacked]
            print(f"Stacked conductor edges (edges of several layers on one line): {len(stacked)} edge(s), "
                  f"mesh size {size:g} there (settings['stacked_edge_refinement'])")
            return refine_along_boundary(sorted(stacked), size, i, size_max=size_max, dist_max=transition(size))


        # We create multiple fields and then tell gmsh to use the minimum value of all
        stacked_edges = {}  # refine_stacked_edges(): 'size' and 'segments' ((x, y, z) end points), if any were found
        fields_list = []  # global edge refinement
        override_dict = {}  # used to store fields for edge refinement override, key is refined cellsize (micron), value is list of boundary linetags 

        # iterate over all entries and choose between global refined_cellsize and per-layer value
        boundary_line_tags_using_refined_cellsize = []  
        
        for key in boundary_line_tags_dict.keys():  # boundary_line_tags_dict is organized by layername, value is list of dimtags

            # key is layername
            if key not in refined_cellsize_override_dict.keys():
                # this layer uses default refined_cellsize value
                boundary_line_tags_using_refined_cellsize.extend(boundary_line_tags_dict[key])
            else:
                # this layer uses special override refinement
                refined_cellsize_value = refined_cellsize_override_dict[key]
                tags = boundary_line_tags_dict[key]
                
                # create if entry does not exits, otherwise add to list
                if refined_cellsize_value not in override_dict.keys():
                    override_dict[refined_cellsize_value]=tags
                else:    
                    override_dict[refined_cellsize_value].extend(tags)



        i=1    # initial number for mesh fields

        if not elmer_thermal:
            # apply default refined_cellsize for all layers that have no override
            i = refine_along_boundary (boundary_line_tags_using_refined_cellsize, refined_cellsize, i) # return next value of i

            # apply other value if layername and value was provided in override_dict
            for key in override_dict.keys():
                refined_cellsize_value=key
                tags = override_dict[key]
                i = refine_along_boundary (tags, refined_cellsize_value, i)


        if elmer_thermal:
            # special rule for elmer_thermal: refine near source(s) using refined_cellsize, or a heat source's own
            # value from refined_cellsize_override (key source_<layer>). Metal layers in refined_cellsize_override
            # get edge refinement at their value; without an override, thermal models refine no metal edges.
            max_cellsize_outside = min(max_cellsize_air/math.sqrt(11.9), meshsize_max)

            def thermal_transition(size):
                """The distance over which the mesh grows from size to max_cellsize_outside (THERMAL_MESH_GROWTH)."""
                return max(max_cellsize_outside - size, 0) / THERMAL_MESH_GROWTH

            for dimtag in thermal_volume_dimtags:
                dim, tag = dimtag
                xmin, ymin, zmin, xmax, ymax, zmax = gmsh.model.occ.getBoundingBox(dim, tag)
                size = refined_cellsize_override_dict.get(gmsh.model.getEntityName(dim, tag), refined_cellsize)

                # Create a mesh size field
                gmsh.model.mesh.field.add("Box", i)
                gmsh.model.mesh.field.setNumber(i, "VIn", size)   # inside box
                gmsh.model.mesh.field.setNumber(i, "VOut", max_cellsize_outside)  # outside box
                gmsh.model.mesh.field.setNumber(i, "XMin", xmin-size)
                gmsh.model.mesh.field.setNumber(i, "XMax", xmax+size)
                gmsh.model.mesh.field.setNumber(i, "YMin", ymin-size)
                gmsh.model.mesh.field.setNumber(i, "YMax", ymax+size)
                gmsh.model.mesh.field.setNumber(i, "ZMin", zmin-size)
                gmsh.model.mesh.field.setNumber(i, "ZMax", zmax+size)
                gmsh.model.mesh.field.setNumber(i, "Thickness", thermal_transition(size))

                fields_list.append(i)
                i = i + 1

            source_names = {gmsh.model.getEntityName(dim, tag) for dim, tag in thermal_volume_dimtags}
            for key, size in refined_cellsize_override_dict.items():
                if key in source_names:
                    print(f"Mesh size at heat source {key}: {size}")
                elif key in boundary_line_tags_dict and not key.startswith("source_"):
                    print(f"Edge refinement of {key}: {size}")
                    i = refine_along_boundary(boundary_line_tags_dict[key], size, i, size_max=max_cellsize_outside,
                                              dist_max=thermal_transition(size))
                else:
                    print(f"WARNING: refined_cellsize_override: {key} is neither a heat source nor a metal layer of "
                          "this model, ignored")

            if stacked_edge_refinement:
                i = refine_stacked_edges(i, max_cellsize_outside, thermal_transition)

        
        # Optional refinement of mesh at the upper end of the semiconductor

        if z_semi>0 and substrate_refinement:
            # xy dimensions of dielectric boxes from stackup
            x1 = allpolygons.get_xmin() 
            y1 = allpolygons.get_ymin()
            x2 = allpolygons.get_xmax()
            y2 = allpolygons.get_ymax()

            refine_layer_thickness = max(30*refined_cellsize,z_semi/2)
            refine_value = min(10*refined_cellsize, 20)

            # semiconductor with eps_r = 11.9
            max_cellsize_local = min(max_cellsize_air/math.sqrt(11.9), meshsize_max)

            gmsh.model.mesh.field.add("Box", i)
            gmsh.model.mesh.field.setNumber(i, "VIn",  refine_value)
            gmsh.model.mesh.field.setNumber(i, "VOut", max_cellsize_local)
            gmsh.model.mesh.field.setNumber(i, "XMin", x1)
            gmsh.model.mesh.field.setNumber(i, "XMax", x2)
            gmsh.model.mesh.field.setNumber(i, "YMin", y1)
            gmsh.model.mesh.field.setNumber(i, "YMax", y2)
            gmsh.model.mesh.field.setNumber(i, "ZMin", z_semi-refine_layer_thickness)
            gmsh.model.mesh.field.setNumber(i, "ZMax", z_semi)

            fields_list.append(i)
            i = i + 1


        # Iterate over dielectric and set max_cellsize in medium according to permittivity
        for dielectric in dielectrics_list.dielectrics:
            # get CSX material object for this dielectric layers material name
            materialname = dielectric.material
            material = materials_list.get_by_name(materialname)
            permittivity = material.eps

            max_cellsize_local = min(max_cellsize_air/math.sqrt(permittivity), meshsize_max)
            print('Dielectric ',materialname, ' with max_cellsize_local = ', max_cellsize_local, 'units' )

            x1, y1, x2, y2 = dielectric_box_xy(dielectric, allpolygons, margin)

            # add local mesh size according to permittivity
            gmsh.model.mesh.field.add("Box", i)
            gmsh.model.mesh.field.setNumber(i, "VIn",  max_cellsize_local) # inside
            gmsh.model.mesh.field.setNumber(i, "VOut", max_cellsize_air) # outside
            gmsh.model.mesh.field.setNumber(i, "XMin", x1)
            gmsh.model.mesh.field.setNumber(i, "XMax", x2)
            gmsh.model.mesh.field.setNumber(i, "YMin", y1)
            gmsh.model.mesh.field.setNumber(i, "YMax", y2)
            gmsh.model.mesh.field.setNumber(i, "ZMin", dielectric.zmin)
            gmsh.model.mesh.field.setNumber(i, "ZMax", dielectric.zmax)

            fields_list.append(i)
            i = i + 1

        # Set maximum cellsize for surrounding airbox also
        xmin, ymin, zmin, xmax, ymax, zmax = gmsh.model.getBoundingBox(-1, -1) 
        max_cellsize_local = min(max_cellsize_air, 2*meshsize_max)   # factor 2 compared to meshsize_max
        gmsh.model.mesh.field.add("Box", i)
        gmsh.model.mesh.field.setNumber(i, "VIn",  max_cellsize_local) # inside
        gmsh.model.mesh.field.setNumber(i, "VOut", max_cellsize_air) # outside
        gmsh.model.mesh.field.setNumber(i, "XMin", xmin)
        gmsh.model.mesh.field.setNumber(i, "XMax", xmax)
        gmsh.model.mesh.field.setNumber(i, "YMin", ymin)
        gmsh.model.mesh.field.setNumber(i, "YMax", ymax)
        gmsh.model.mesh.field.setNumber(i, "ZMin", zmin)
        gmsh.model.mesh.field.setNumber(i, "ZMax", zmax)

        fields_list.append(i)
        i = i + 1

        # Let's use the minimum of all the fields as the mesh size field:
        gmsh.model.mesh.field.add("Min", i)
        gmsh.model.mesh.field.setNumbers(i, "FieldsList", fields_list)

        gmsh.model.mesh.field.setAsBackgroundMesh(i)

        # When the element size is fully specified by a mesh size field, 
        # it is thus often desirable to set
        gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
        gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 0)
        # This will prevent over-refinement due to small mesh sizes on the boundary.


    # Finally, while the default "Frontal-Delaunay" 2D meshing algorithm
    # (Mesh.Algorithm = 6) usually leads to the highest quality meshes, the
    # "Delaunay" algorithm (Mesh.Algorithm = 5) will handle complex mesh size fields
    # better - in particular size fields with large element size gradients:


    gmsh.option.setNumber("Mesh.Algorithm", 5)
    # 3D: Delaunay (1), the default of gmsh 4. gmsh 5 has another default (11), which gives coarser meshes for the
    # same settings (4 to 12 % fewer nodes on the EM examples, S-parameters differ by up to 0.02); with 1 set here,
    # gmsh 5 gives the meshes of gmsh 4, so results, test references and the coarse thermal device data stay valid.
    gmsh.option.setNumber("Mesh.Algorithm3D", 1)
    gmsh.option.setNumber("Mesh.Optimize", 1)
    gmsh.option.setNumber("Mesh.Smoothing", 10)
    

    # open gmsh GUI with unmeshed geometry, but all mesh settings already applied
    if not no_gui:
        if not no_preview: # display of unmeshed model can be skipped
            gmsh.fltk.run()

    if not preview_only:
        # now generate mesh
        # 3D Delaunay can fail in boundary recovery, e.g. for a large LBE cavity or a backside
        # sheet that covers only part of the substrate bottom; HXT handles those cases. The API
        # default General.AbortOnError = 2 throws on that error and leaves gmsh's mesh lock set,
        # so a retry would be skipped silently ("I'm busy!"). With 0, the failed volumes are
        # left without elements instead, which is checked here.
        def empty_volumes ():
            return [tag for _, tag in gmsh.model.getEntities(3)
                    if sum(len(e) for e in gmsh.model.mesh.getElements(3, tag)[1]) == 0]

        def volumes_without_mesh ():
            # Also elements on nodes that belong to no entity (util_mesh_repair.py): the .msh file then refers to
            # node 0 there, and ElmerGrid crashes (segmentation fault). mesh_3d() repairs the known case; with what
            # is left, these volumes count as failed.
            return empty_volumes() or util_mesh_repair.volumes_with_lost_nodes()

        def mesh_3d (seed, random_factor):
            """One 3D meshing attempt on the 1D and 2D mesh, with the repairs of util_mesh_repair.
            Returns (volumes left without a usable mesh, zero-volume elements of the mesh or None)"""
            gmsh.option.setNumber("Mesh.RandomSeed", seed)
            if random_factor == 0:
                util_mesh_repair.generate_3d_without_random_factor()
            else:
                gmsh.option.setNumber("Mesh.RandomFactor3D", random_factor)
                gmsh.model.mesh.generate(3)
            registered, left = util_mesh_repair.register_lost_nodes()
            unmeshed = volumes_without_mesh() if left else empty_volumes()
            if unmeshed:
                return unmeshed, None
            moved = util_mesh_repair.move_nodes_off_triangle_edges()
            if registered or moved:
                print(f'3D mesh repaired at {max(registered, moved)} node(s) that gmsh added on a metal or '
                      'dielectric surface.')
            return [], util_mesh_repair.zero_volume_elements()

        abort_on_error = gmsh.option.getNumber("General.AbortOnError")
        random_seed = gmsh.option.getNumber("Mesh.RandomSeed")
        random_factor = gmsh.option.getNumber("Mesh.RandomFactor3D")
        first_seed = int(mesh_random_seed if mesh_random_seed is not None else random_seed)
        if mesh_random_seed is not None:
            print(f"3D mesh with Mesh.RandomSeed {first_seed} (settings['mesh_random_seed'])")
        gmsh.option.setNumber("General.AbortOnError", 0)
        degenerate = None   # zero-volume elements of the current mesh, None: not checked yet
        seeds_tried = []
        try:
            # 1D and 2D mesh first, and a copy of it: a failed 3D attempt can leave it changed (nodes moved by
            # gmsh's random factor, triangles replaced around a Steiner point), and gmsh then crashed in the next
            # attempt. Every further attempt starts from the copy, which takes seconds where 2D meshing of a whole
            # chip takes minutes.
            gmsh.model.mesh.generate(2)
            surface_mesh = util_mesh_repair.save_surface_mesh()
            # First attempt without gmsh's random move of the surface nodes (Mesh.RandomFactor3D = 0): that move
            # is what made whole-chip thermal models mesh or fail by chance (issue 136, util_mesh_repair.py): with
            # it, zero-volume elements at metal edges that several layers share, or "Could not recover boundary
            # mesh", for one seed, polygon order or operating system and not for another. Without it, gmsh more
            # often leaves an extra node on a surface, which mesh_3d() repairs.
            unmeshed, degenerate = mesh_3d(first_seed, 0.0)
            # What still fails is tried again as gmsh does it by default, with the next seeds: Delaunay's boundary
            # recovery can fail for one seed and work for another (also for an LBE cavity or a backside sheet, see
            # above).
            for seed in range(first_seed + 1, first_seed + 1 + DELAUNAY_RETRIES):
                if unmeshed:
                    print(f'3D meshing with Delaunay failed, retrying with another random seed ({seed}).')
                elif degenerate:
                    print(f'{len(degenerate)} mesh element(s) with zero volume, meshing 3D again with another '
                          f'random seed ({seed}).')
                else:
                    break
                util_mesh_repair.restore_surface_mesh(surface_mesh)
                seeds_tried.append(seed)
                unmeshed, degenerate = mesh_3d(seed, random_factor)
            if unmeshed:
                # HXT's optimization ("Improving ... tet." lines) removes the zero-volume elements between thin
                # layers of large area. It can run for minutes with an almost constant element count, which
                # looks like a hang; limiting it left zero-volume elements in a test (heat spreader with
                # stacked 720 um metal plates: 255 s with gmsh's default, 2 bad elements with a threshold of 0.02).
                print('3D meshing with Delaunay failed, retrying with HXT algorithm.\n'
                      'With thin layers of large area in the model, its optimization step can take several minutes.')
                util_mesh_repair.restore_surface_mesh(surface_mesh)
                gmsh.option.setNumber("Mesh.Algorithm3D", 10)
                unmeshed, degenerate = mesh_3d(first_seed, random_factor)
            del surface_mesh
        except OSError as error:
            # gmsh can crash in the 3D boundary recovery (an access violation, 4 of 40 polygon orders of a chip
            # cut-out without stacked_edge_refinement, issue 134, with gmsh's random factor). On Windows, ctypes
            # turns it into this OSError (on Linux the process ends with a segmentation fault). gmsh then keeps its
            # mesh lock ("I'm busy!"), so no retry is possible in this process; with another seed from the start,
            # all four meshed.
            tried = seeds_tried[-1] if seeds_tried else first_seed
            print(f'ERROR: gmsh crashed during 3D meshing with Mesh.RandomSeed {tried} ({error}).\n'
                  f"   This can depend on chance: run the model again with settings['mesh_random_seed'] = {tried + 1}.")
            if os.path.exists(msh_name):
                os.remove(msh_name)
            exit(1)
        finally:
            gmsh.option.setNumber("General.AbortOnError", abort_on_error)
            gmsh.option.setNumber("Mesh.RandomSeed", random_seed)
            gmsh.option.setNumber("Mesh.RandomFactor3D", random_factor)

        # never write an incomplete mesh, e.g. a surface-only mesh that Palace would read as 2D
        unmeshed = volumes_without_mesh()
        if unmeshed:
            print(f'ERROR: 3D meshing failed, {len(unmeshed)} volume(s) without mesh elements or with elements on nodes outside the mesh.')
            exit(1)

        # A coarse mesh around small conductors (e.g. 0.7 um metal fingers with a cell size of several um) can leave
        # flat tetrahedra of zero volume in the dielectric between them, which gmsh's optimization keeps. Elmer stops
        # with "Degenerate 3D element" and a NaN solution, Palace with a failed factorization of the direct solver
        # (0.20) or "requires a finite, nonzero real operator diagonal" (0.19): neither message points to the mesh.
        # So stop here and say where, before the mesh is written.
        if degenerate is None:
            degenerate = util_mesh_repair.zero_volume_elements()
        if degenerate:
            seeds = ' and '.join(str(seed) for seed in seeds_tried)
            also = f' (also with Mesh.RandomSeed {seeds})' if seeds_tried else ''
            print(f'ERROR: {len(degenerate)} mesh element(s) with zero volume{also}, at (x, y, z) in drawing units:')
            for name, center in degenerate[:10]:
                print(f'   {name or "unnamed volume"}: ({center[0]:.3f}, {center[1]:.3f}, {center[2]:.3f})')
            if stacked_edges:
                # issue 134: at stacked edges, refined_cellsize and meshsize_max are not the cure, their mesh size is
                size = stacked_edges['size']
                near = sum(1 for _, center in degenerate
                           if distance_to_segments_xy(center, stacked_edges['segments']) <= 2 * size)
                if near:
                    print(f'   {near} of them lie within {2 * size:g} of metal edges that several layers share on one '
                          f'line, which have a mesh size of {size:g}: lower that first, e.g. '
                          f"settings['stacked_edge_refinement'] = {size / 2:g}.")
            elif elmer_thermal and not stacked_edge_refinement:
                print("   settings['stacked_edge_refinement'] is off: metal edges that several layers share on one "
                      'line (pads, octagons, seal rings) are not refined. Turn it on if the location is at such edges.')
            refined_label = "Mesh size at heat sources" if elmer_thermal else "Mesh refinement at metal edges"
            print(f'   Use a finer mesh there: a smaller refined_cellsize ("{refined_label}") or '
                  'meshsize_max ("Mesh cell maximum size").')
            if refined_cellsize_override_dict:
                coarser = ', '.join(f'{name} {value:g}' for name, value in refined_cellsize_override_dict.items()
                                    if value > refined_cellsize)
                if coarser:
                    print(f'   This model has a larger mesh size for some layers (refined_cellsize_override: {coarser}). '
                          'If the location is at one of them, lower that value first.')
            # a mesh file from an earlier build of this model must not be solved in place of this one
            if os.path.exists(msh_name):
                os.remove(msh_name)
            print('   The solver cannot use a mesh with such elements: no mesh file is written.')
            exit(1)

        if elmer and (next_physical_tag[3] >= 1000 or next_physical_tag[2] >= 4000):
            print(f'ERROR: this model has {next_physical_tag[3]} volume and {next_physical_tag[2]} surface groups. '
                  'ElmerGrid keeps the names of at most 999 volume and 3999 surface groups, and Elmer finds the '
                  'materials and heat sources by these names. Merge via arrays (merge_polygon_size) or model a '
                  'smaller region. No mesh file is written.')
            if os.path.exists(msh_name):
                os.remove(msh_name)
            exit(1)

        # Save mesh
        gmsh.option.setNumber("Mesh.Binary", 0)
        gmsh.option.setNumber("Mesh.SaveAll", 0)  # value 1 means: save everything, no matter if in physical group or not - DON'T USE WITH V2.2
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)  # Palace requires mesh version 2.2!

        # write meshed geometry
        gmsh.write(msh_name)
        if hybrid:
            print('Hybrid conductor model: surface impedance by local width')
            util_surface_impedance.apply(
                msh_name, config_name,
                {g['grouptag']: g['layername'] for g in physical_groups_2D if metals_list.getbylayername(g['layername']) is not None},
                metals_list, materials_list, allpolygons, unit, fmax)
        # show meshed model in gmsh GUI
        if not no_gui:

            if no_preview and not elmer_thermal:
                # hide physical volumes in viewer
                # Step 1: Get all physical volumes
                volume_groups = [(dim, tag) for dim, tag in gmsh.model.getPhysicalGroups() if dim == 3]

                if filled_layers:
                    # EM volume-conductor mode: don't hide conductor domains here -
                    # unlike vias/dielectric/airbox, these are the model's actual
                    # metal, and hiding them would leave nothing meaningful visible
                    # in the post-mesh preview.
                    kept_volume_groups = []
                    for dim, tag in volume_groups:
                        layer = metals_list.getbylayername(gmsh.model.getPhysicalName(dim, tag))
                        if layer is None or layer.name not in filled_layers:
                            kept_volume_groups.append((dim, tag))
                    volume_groups = kept_volume_groups

                # Step 2: Collect all volume entities AND their surfaces
                entities_to_hide = []
                for dim, vol_tag in volume_groups:
                    # Get the actual volume entities
                    volumes = gmsh.model.getEntitiesForPhysicalGroup(dim, vol_tag)
                    
                    for vol in volumes:
                        entities_to_hide.append((3, vol))  # hide volume itself
                        # gmsh.model.getAdjacencies(dimFrom, tagFrom) → returns (entityDim[], entityTags[])
                        _, surface_tags = gmsh.model.getAdjacencies(3, vol)  # dimFrom=3, tag=vol
                        for s in surface_tags:
                            entities_to_hide.append((2, s))  # add surface to hide

                # Step 3: Hide everything in the viewer
                gmsh.model.setVisibility(entities_to_hide, False)        

            gmsh.fltk.run()

    
    gmsh.clear()
    gmsh.finalize()

    # Optional convert mesh file to Elmer format
    if elmer:
        util_elmer.convert_mesh_to_elmer (msh_name, ELMER_MPI_THREADS)

    # calibration standards of the port walls, into the same _data folder (run_sim solves them before the device)
    if port_walls is not None and not preview_only:
        for group in port_walls['groups']:
            if group.get('shared_with'):
                continue
            for (tag, factor), record in zip(util_calibration.STANDARDS, group['standards']):
                print(f"Writing calibration standard {record['name']}: thru line of length {record['length']:g}")
                standard, standard_ports = util_calibration.standard_settings(settings, group, record, factor, margin, air_around,
                                                                              boundary_condition)
                if hybrid:
                    standard['_plane_layers'] = plane_layers
                create_model(standard_ports.all_active_excitations(), standard)
                util_calibration.write_key(sim_path, record)

    return config_name, data_dir

