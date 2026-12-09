"""Repairs of the 3D mesh (util_mesh_repair.py, issue 136): the copy of the 1D and 2D mesh that further 3D attempts start
from, and the node that gmsh's boundary recovery can leave exactly on an edge of a surface triangle, which gives a flat
triangle and flat tetrahedra.

The third repair, register_lost_nodes(), needs a mesh that only gmsh's boundary recovery produces (a node in no
entity, gmsh 4.15.1 and 4.15.2); it has no test here. It was checked on whole-chip thermal models.
"""
import gmsh
import numpy as np
import pytest

from gds2palace import util_mesh_repair


@pytest.fixture
def model():
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("test")
    yield
    gmsh.finalize()


def counts(dimensions):
    nodes = sum(len(gmsh.model.mesh.getNodes(dim, tag)[0]) for dim in dimensions for _, tag in gmsh.model.getEntities(dim))
    elements = sum(len(tags) for dim in dimensions for _, tag in gmsh.model.getEntities(dim)
                   for tags in gmsh.model.mesh.getElements(dim, tag)[1])
    return nodes, elements


def test_restored_surface_mesh_is_the_saved_one(model):
    """two stacked plates: after a 3D mesh, the restored mesh is the 1D and 2D mesh from before, and meshes again"""
    lower = gmsh.model.occ.addBox(0, 0, 0, 10, 10, 1)
    upper = gmsh.model.occ.addBox(2, 2, 1, 6, 6, 0.5)
    gmsh.model.occ.fragment([(3, lower)], [(3, upper)])
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", 2)
    gmsh.model.mesh.generate(2)
    before = counts((0, 1, 2))
    coordinates = gmsh.model.mesh.getNodes()[1].copy()
    saved = util_mesh_repair.save_surface_mesh()

    gmsh.model.mesh.generate(3)
    first = counts((3,))
    assert first[1] > 0

    util_mesh_repair.restore_surface_mesh(saved)
    assert counts((0, 1, 2)) == before
    assert counts((3,)) == (0, 0)
    assert np.array_equal(gmsh.model.mesh.getNodes()[1], coordinates)

    util_mesh_repair.generate_3d_without_random_factor()
    assert all(sum(len(tags) for tags in gmsh.model.mesh.getElements(3, tag)[1]) > 0
               for _, tag in gmsh.model.getEntities(3))
    assert gmsh.model.mesh.getNodes(2, gmsh.model.getEntities(2)[0][1])[0].size == saved[
        [n for n, item in enumerate(saved) if item[0] == 2][0]][2].size     # the surface mesh was kept, not made again
    assert not util_mesh_repair.zero_volume_elements()
    assert util_mesh_repair.register_lost_nodes() == (0, 0)
    assert util_mesh_repair.volumes_with_lost_nodes() == []


def test_node_on_a_triangle_edge_is_moved_into_the_triangle(model):
    """A surface triangle split at a node on one of its edges: two triangles and a flat one, with a flat tetrahedron
    above and below. After the repair the node is inside the triangle and no element is flat."""
    surface = gmsh.model.addDiscreteEntity(2)
    above = gmsh.model.addDiscreteEntity(3, -1, [surface])
    below = gmsh.model.addDiscreteEntity(3, -1, [surface])
    # corners 1, 2, 3 of the triangle and node 4 in the middle of the edge 1-2
    gmsh.model.mesh.addNodes(2, surface, [1, 2, 3, 4], [0, 0, 0, 10, 0, 0, 4, 8, 0, 5, 0, 0])
    gmsh.model.mesh.addNodes(3, above, [5], [5, 3, 0.5])
    gmsh.model.mesh.addNodes(3, below, [6], [5, 3, -0.5])
    gmsh.model.mesh.addElementsByType(surface, 2, [], [1, 2, 4, 2, 3, 4, 3, 1, 4])
    gmsh.model.mesh.addElementsByType(above, 4, [], [1, 2, 4, 5, 2, 3, 4, 5, 3, 1, 4, 5])
    gmsh.model.mesh.addElementsByType(below, 4, [], [2, 1, 4, 6, 3, 2, 4, 6, 1, 3, 4, 6])
    assert len(util_mesh_repair.zero_volume_elements()) == 2

    assert util_mesh_repair.move_nodes_off_triangle_edges() == 1

    assert not util_mesh_repair.zero_volume_elements()
    x, y, z = gmsh.model.mesh.getNode(4)[0]
    assert z == 0 and y > 0.05                    # still on the surface, off the edge y = 0
    assert y < 8 and 0 < x < 10                   # and inside the triangle
    for tag in (above, below):                    # all six tetrahedra have a volume now
        element_tags = gmsh.model.mesh.getElements(3, tag)[1][0]
        assert min(gmsh.model.mesh.getElementQualities(element_tags, "volume")) > 0.1


def test_mesh_without_flat_elements_is_left_alone(model):
    gmsh.model.occ.addBox(0, 0, 0, 1, 1, 1)
    gmsh.model.occ.synchronize()
    gmsh.model.mesh.generate(3)
    coordinates = gmsh.model.mesh.getNodes()[1].copy()
    assert util_mesh_repair.move_nodes_off_triangle_edges() == 0
    assert util_mesh_repair.register_lost_nodes() == (0, 0)
    assert np.array_equal(gmsh.model.mesh.getNodes()[1], coordinates)
