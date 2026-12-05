"""gds2palace loads its modules on first use, so the parts that don't mesh start without gmsh.

gmsh's library needs X11 and OpenGL libraries from the host even without a window; on a server without them,
'import gmsh' fails. Each test runs in a fresh Python with gmsh blocked the way a missing libGLU blocks it.
"""

import subprocess
import sys
import textwrap

BLOCK_GMSH = textwrap.dedent("""\
    import sys
    class BlockGmsh:
        def find_spec(self, name, path=None, target=None):
            if name == "gmsh":
                raise ImportError("libGLU.so.1: cannot open shared object file: No such file or directory")
    sys.meta_path.insert(0, BlockGmsh())
""")

# what "from gds2palace import *" gave before the lazy loading
STAR_NAMES = ['calibration', 'gds_reader', 'simulation_setup', 'stackup_reader', 'util_calibration', 'util_elmer',
              'util_gds_reader', 'util_simulation_setup', 'util_stackup_reader', 'util_utilities', 'utilities']


def run(code, block_gmsh=False):
    script = (BLOCK_GMSH if block_gmsh else "") + textwrap.dedent(code)
    return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120)


def test_star_import_gives_the_same_names_as_before():
    result = run("""
        ns = {}
        exec("from gds2palace import *", ns)
        print(sorted(k for k in ns if not k.startswith("__")))
        import sys
        print("gmsh" in sys.modules)
    """)
    assert result.returncode == 0, result.stderr
    names, gmsh_loaded = result.stdout.splitlines()
    assert names == str(STAR_NAMES)
    assert gmsh_loaded == "True"     # a model script needs gmsh, and gets it at the import line as before


def test_package_and_non_meshing_modules_load_without_gmsh():
    result = run("""
        import sys
        import gds2palace
        from gds2palace import stackup_reader, gds_reader, utilities, calibration
        print(gds2palace.__version__, "gmsh" in sys.modules)
    """, block_gmsh=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split()[1] == "False"


def test_without_gmsh_a_model_script_stops_at_the_import_line():
    result = run("""
        from gds2palace import *
        print("not reached")
    """, block_gmsh=True)
    assert result.returncode != 0
    assert "not reached" not in result.stdout
    assert "libGLU.so.1" in result.stderr


def test_without_gmsh_simulation_setup_raises_the_import_error():
    result = run("""
        import gds2palace
        try:
            gds2palace.simulation_setup
        except ImportError as e:
            print("ImportError:", e)
    """, block_gmsh=True)
    assert result.returncode == 0, result.stderr
    assert "ImportError: libGLU.so.1" in result.stdout


def test_unknown_attribute_is_an_attribute_error():
    result = run("""
        import gds2palace
        print(hasattr(gds2palace, "no_such_module"), "util_thermal_map" in dir(gds2palace))
    """)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["False", "False"]
