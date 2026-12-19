"""Threads for gmsh: several with gmsh 5 and newer, where they must not change the mesh, and one with gmsh 4."""
import os

import gmsh
import numpy as np
import pytest

from gds2palace import util_simulation_setup as setup


@pytest.fixture
def cores(monkeypatch):
    def use(number):
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(number)), raising=False)
    return use


def test_one_thread_with_gmsh_4(monkeypatch, cores):
    cores(16)
    monkeypatch.setattr(gmsh, "GMSH_API_VERSION_MAJOR", 4)
    assert setup.mesh_threads() == 1


@pytest.mark.parametrize("available, threads", [(1, 1), (6, 6), (8, 8), (32, 8)])
def test_up_to_eight_threads_with_gmsh_5(monkeypatch, cores, available, threads):
    cores(available)
    monkeypatch.setattr(gmsh, "GMSH_API_VERSION_MAJOR", 5)
    assert setup.mesh_threads() == threads


def test_cores_without_sched_getaffinity(monkeypatch):
    """Windows and macOS"""
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(gmsh, "GMSH_API_VERSION_MAJOR", 5)
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    assert setup.mesh_threads() == 4
    monkeypatch.setattr(os, "cpu_count", lambda: None)
    assert setup.mesh_threads() == 1


def mesh(threads):
    """a plate with 25 small blocks on it, meshed with the algorithms of create_model()"""
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.NumThreads", threads)
        gmsh.option.setNumber("Mesh.Algorithm", 5)
        gmsh.option.setNumber("Mesh.Algorithm3D", 1)
        gmsh.option.setNumber("Mesh.MeshSizeMax", 1.5)
        gmsh.model.add("test")
        plate = gmsh.model.occ.addBox(0, 0, 0, 25, 25, 1)
        blocks = [(3, gmsh.model.occ.addBox(5 * i + 1, 5 * j + 1, 1, 2, 3, 0.5)) for i in range(5) for j in range(5)]
        gmsh.model.occ.fragment([(3, plate)], blocks)
        gmsh.model.occ.synchronize()
        gmsh.model.mesh.generate(3)
        tags, coordinates, _ = gmsh.model.mesh.getNodes()
        _, elements, nodes = gmsh.model.mesh.getElements(3)
        return tags, coordinates, elements[0], nodes[0]
    finally:
        gmsh.finalize()


@pytest.mark.skipif(gmsh.GMSH_API_VERSION_MAJOR < 5, reason="gds2palace uses one thread with gmsh 4")
def test_threads_do_not_change_the_mesh():
    one = mesh(1)
    assert len(one[2]) > 1000
    for _ in range(3):
        assert all(np.array_equal(a, b) for a, b in zip(one, mesh(8)))
