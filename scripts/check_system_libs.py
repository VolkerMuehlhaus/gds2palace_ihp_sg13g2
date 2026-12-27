#!/usr/bin/env python3
"""Check the system libraries that gds2palace and setupEM need from this Linux machine.

Two groups, both found with `ldd` (no display needed, well under a second):

- The mesher. gds2palace meshes with gmsh, whose library needs about ten X11 and OpenGL libraries from
  the host even without a window: libGL, libGLU, libX11, libXcursor, libXext, libXfixes, libXft,
  libXinerama, libXrender, fontconfig, libgomp. Without them `import gmsh` fails and gds2palace cannot
  generate a model on this machine. Required.
  gmsh 5 also needs a newer C++ runtime (libstdc++) than RHEL 8 and its relatives have. No package of
  the distribution helps there, but gmsh 4 does: `pip install "gmsh<5"`.
- The setupEM window. PySide6 brings Qt, but its xcb platform plugin loads about 25 X11 libraries
  from the host (libxcb and its helpers, libxkbcommon, libX11, libGL, dbus, fontconfig, freetype,
  glib). A server account may lack a few, most often the libxcb helpers that Qt 6.5 and newer require
  (libxcb-cursor0 on Ubuntu); Qt then stops with "could not load the Qt platform plugin xcb" and no
  hint of the remedy. Optional: the solver and the headless workflow work without them.

For each group with missing libraries, this prints them and the one-line install command for the
administrator, with the package names of the detected distribution family.

    python -m gds2palace.scripts.check_system_libs [--quiet]

Exit code 0 when nothing is missing, 1 when only GUI libraries are missing, 3 when mesher libraries
are missing, 2 when the check could not run (no ldd). Run it as a file (python .../check_system_libs.py)
on a machine where `import gmsh` fails, because `python -m gds2palace...` imports gmsh first.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

__version__ = "0.1.1"

OLDER_GMSH = "gmsh<5"       # for pip: works with the C++ runtime of RHEL 8 (gmsh 5.0.0 needs GLIBCXX_3.4.26, from GCC 9)

# soname -> (Debian/Ubuntu package, RHEL/Rocky/Fedora package)
PACKAGES = {
    "libxcb.so.1": ("libxcb1", "libxcb"),
    "libxcb-cursor.so.0": ("libxcb-cursor0", "xcb-util-cursor"),
    "libxcb-icccm.so.4": ("libxcb-icccm4", "xcb-util-wm"),
    "libxcb-image.so.0": ("libxcb-image0", "xcb-util-image"),
    "libxcb-keysyms.so.1": ("libxcb-keysyms1", "xcb-util-keysyms"),
    "libxcb-render-util.so.0": ("libxcb-render-util0", "xcb-util-renderutil"),
    "libxcb-util.so.1": ("libxcb-util1", "xcb-util"),
    "libxcb-randr.so.0": ("libxcb-randr0", "libxcb"),
    "libxcb-render.so.0": ("libxcb-render0", "libxcb"),
    "libxcb-shape.so.0": ("libxcb-shape0", "libxcb"),
    "libxcb-shm.so.0": ("libxcb-shm0", "libxcb"),
    "libxcb-sync.so.1": ("libxcb-sync1", "libxcb"),
    "libxcb-xfixes.so.0": ("libxcb-xfixes0", "libxcb"),
    "libxcb-xkb.so.1": ("libxcb-xkb1", "libxcb"),
    "libxcb-xinerama.so.0": ("libxcb-xinerama0", "libxcb"),
    "libxcb-xinput.so.0": ("libxcb-xinput0", "libxcb"),
    "libxcb-xv.so.0": ("libxcb-xv0", "libxcb"),
    "libxcb-glx.so.0": ("libxcb-glx0", "libxcb"),
    "libxkbcommon.so.0": ("libxkbcommon0", "libxkbcommon"),
    "libxkbcommon-x11.so.0": ("libxkbcommon-x11-0", "libxkbcommon-x11"),
    "libX11.so.6": ("libx11-6", "libX11"),
    "libX11-xcb.so.1": ("libx11-xcb1", "libX11-xcb"),
    "libGL.so.1": ("libgl1", "mesa-libGL"),
    "libEGL.so.1": ("libegl1", "mesa-libEGL"),
    "libdbus-1.so.3": ("libdbus-1-3", "dbus-libs"),
    "libfontconfig.so.1": ("libfontconfig1", "fontconfig"),
    "libfreetype.so.6": ("libfreetype6", "freetype"),
    "libglib-2.0.so.0": ("libglib2.0-0", "glib2"),
    "libgthread-2.0.so.0": ("libglib2.0-0", "glib2"),
    # the mesher (gmsh)
    "libGLU.so.1": ("libglu1-mesa", "mesa-libGLU"),
    "libXcursor.so.1": ("libxcursor1", "libXcursor"),
    "libXext.so.6": ("libxext6", "libXext"),
    "libXfixes.so.3": ("libxfixes3", "libXfixes"),
    "libXft.so.2": ("libxft2", "libXft"),
    "libXinerama.so.1": ("libxinerama1", "libXinerama"),
    "libXrender.so.1": ("libxrender1", "libXrender"),
    "libgomp.so.1": ("libgomp1", "libgomp"),
}


def distro_family():
    """'debian', 'rhel', 'suse' or 'unknown', from /etc/os-release."""
    ids = []
    try:
        with open("/etc/os-release") as f:
            for line in f:
                m = re.match(r'^(ID|ID_LIKE)=["\']?([^"\']*)', line.strip())
                if m:
                    ids.extend(m.group(2).lower().split())
    except OSError:
        return "unknown"
    if any(i in ("debian", "ubuntu", "linuxmint", "pop") for i in ids):
        return "debian"
    if any(i in ("rhel", "fedora", "centos", "rocky", "almalinux") for i in ids):
        return "rhel"
    if any(i in ("suse", "opensuse", "sles") for i in ids):
        return "suse"
    return "unknown"


def pyside_plugin():
    """Path of PySide6's xcb platform plugin and its Qt lib folder, or (None, None)."""
    try:
        import PySide6
    except ImportError:
        return None, None
    base = os.path.dirname(os.path.abspath(PySide6.__file__))
    plugin = os.path.join(base, "Qt", "plugins", "platforms", "libqxcb.so")
    return (plugin if os.path.isfile(plugin) else None), os.path.join(base, "Qt", "lib")


def gmsh_library():
    """Path of the gmsh shared library of this Python environment, or None (gmsh not installed)."""
    import glob
    import importlib.util
    try:
        spec = importlib.util.find_spec("gmsh")
    except (ImportError, ValueError):
        spec = None
    if spec is None or not spec.origin:
        return None
    site = os.path.dirname(os.path.abspath(spec.origin))
    # the gmsh wheel puts libgmsh next to the venv's lib folder, or (older wheels) next to gmsh.py
    for pattern in (os.path.join(site, "..", "..", "libgmsh*.so*"), os.path.join(site, "libgmsh*.so*"),
                    os.path.join(sys.prefix, "lib", "libgmsh*.so*"), os.path.join(site, "..", "..", "..", "lib", "libgmsh*.so*")):
        hits = sorted(glob.glob(pattern))
        if hits:
            return os.path.normpath(hits[0])
    return None


def ldd_lines(targets, lib_dir=None):
    """The "not found" lines of ldd for the given shared objects. None when ldd is missing."""
    ldd = shutil.which("ldd")
    if ldd is None:
        return None
    env = dict(os.environ)
    if lib_dir:
        env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    lines = []
    for t in targets:
        if not t or not os.path.isfile(t):
            continue
        proc = subprocess.run([ldd, t], capture_output=True, text=True, env=env)
        lines += [line.strip() for line in (proc.stdout + "\n" + proc.stderr).splitlines() if "not found" in line]
    return lines


# ldd has two kinds of "not found":
#   libGLU.so.1 => not found
#   /venv/lib/libgmsh.so.5.0: /lib64/libstdc++.so.6: version `GLIBCXX_3.4.26' not found (required by ...)
TOO_OLD = re.compile(r"(\S+): version [`']([^`']+)' not found")


def missing_libraries(targets, lib_dir=None):
    """Sonames that are not on this machine, for the given shared objects. None when ldd is missing."""
    lines = ldd_lines(targets, lib_dir)
    if lines is None:
        return None
    return sorted({line.split()[0] for line in lines if re.search(r"=>\s*not found", line)})


def too_old_libraries(targets, lib_dir=None):
    """Libraries that are there, but older than the given shared objects need: ["libstdc++.so.6 without GLIBCXX_3.4.26"].
    No package installs them: the program has to be an older one."""
    found = [TOO_OLD.search(line) for line in ldd_lines(targets, lib_dir) or []]
    return sorted({f"{os.path.basename(m.group(1))} without {m.group(2)}" for m in found if m})


def install_command(missing, family):
    """The administrator's one-line install command, or None for an unknown family."""
    if family == "debian":
        pkgs = sorted({PACKAGES.get(m, (m, None))[0] for m in missing})
        return "sudo apt-get install -y " + " ".join(pkgs)
    if family == "rhel":
        pkgs = sorted({PACKAGES.get(m, (None, m))[1] for m in missing})
        return "sudo dnf install -y " + " ".join(pkgs)
    return None


def admin_line(missing, family):
    cmd = install_command(missing, family)
    if cmd:
        print("   An administrator installs them with:")
        print("      " + cmd)
    else:
        print("   An administrator installs the packages that provide these libraries (distribution not recognised).")


def report(quiet=False):
    """Run both checks and print the result. Returns the exit code."""
    if shutil.which("ldd") is None:
        print("System libraries: ldd not found, cannot check.")
        return 2
    family = distro_family()
    code = 0

    gmsh_lib = gmsh_library()
    if gmsh_lib is None:
        if not quiet:
            print("Mesher libraries: gmsh is not installed in this Python, nothing to check.")
    else:
        missing = missing_libraries([gmsh_lib])
        too_old = too_old_libraries([gmsh_lib])
        if too_old:
            code = 3
            print("Mesher libraries: this Linux is too old for the installed version of gmsh, the mesher of gds2palace:")
            print("   " + ", ".join(too_old))
            print("   An older gmsh works, no administrator is needed:")
            print(f'      "{sys.executable}" -m pip install "{OLDER_GMSH}"')
        if not missing:
            if not quiet and not too_old:
                print("Mesher libraries: all system libraries that gmsh (the mesher of gds2palace) needs are present.")
        else:
            code = 3
            print("Mesher libraries: gds2palace cannot generate models on this machine. Its mesher gmsh misses:")
            print("   " + " ".join(missing))
            admin_line(missing, family)
            print("   Without them, `import gmsh` fails. Generate the models on another machine (a laptop with setupEM),")
            print("   and run Palace here; the Palace solver itself does not need them.")

    plugin, qt_lib = pyside_plugin()
    if plugin is None:
        if not quiet:
            print("GUI libraries: PySide6 (setupEM) is not installed in this Python, nothing to check.")
    else:
        missing = missing_libraries([plugin, os.path.join(qt_lib, "libQt6XcbQpa.so.6")], qt_lib)
        if not missing:
            if not quiet:
                print("GUI libraries: all X11 libraries that the setupEM window needs are present.")
        else:
            code = code or 1
            print("GUI libraries: the setupEM window cannot start on this machine. PySide6's xcb plugin misses:")
            print("   " + " ".join(missing))
            admin_line(missing, family)
            print("   The Palace solver and the headless workflow (model scripts, run_sim) work without them, and setupEM")
            print("   runs on a laptop with run_palace_remote. On a Wayland desktop session, Qt may start without xcb.")
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the system libraries that gds2palace's mesher and the setupEM window need.")
    parser.add_argument("--quiet", action="store_true", help="print nothing when nothing is missing")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    return report(quiet=args.quiet)


if __name__ == "__main__":
    sys.exit(main())
