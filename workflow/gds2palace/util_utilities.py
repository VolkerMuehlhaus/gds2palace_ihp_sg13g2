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

# -*- coding: utf-8 -*-

import os, tempfile, platform, sys, importlib
from . import util_elmer 

__version__ = "1.5.0"

# ============================== filename and path  =================================

def get_script_path(filename):
    """Get path from full filename
    Args:
        filename (string): full filename inclduing path
    Returns:
        string: path only
    """

    # Define paths and directories
    script_path = os.path.normcase(os.path.dirname(filename))
    return script_path


def get_basename (filename):
    """Remove suffix .py or .gds from filename
    Args:
        filename (string): filename including suffix
    Returns:
        string: filename without suffix
    """

    # get file basename without .gds or .py extension
    basename = os.path.basename(filename).replace('.gds', '')
    basename = basename.replace('.py','')
    return basename

def create_sim_path (script_path, model_basename, dirname='palace_model'):
    """set directory for simulation output, create path if it does not exist. 

    Args:
        script_path (string): path where simulation script is located
        model_basename (string): base name to be used for naming output directory

    Returns:
        _type_: _description_
    """
    # set directory for simulation output, create path if it does not exist
    base_path = os.path.join(script_path, dirname)

    # check if we might run into path length issues, leave some margin for nested subdiretories and filenames
    if platform.system() == "Windows" and len(base_path) > 200:
        print('[WARNING] Path length limitation, using temp directory for simulation data')
        base_path =  os.path.join(tempfile.gettempdir(), dirname)

    # try to create data directory
    try: 
        sim_path = os.path.join(base_path, model_basename + '_data')
        if not os.path.exists(sim_path):
            os.makedirs(sim_path, exist_ok=True)
    except:
        print('[WARNING] Could not create simulation data directory ', sim_path)
        print('Now trying to use temp directory for simulation data!\n')
        base_path =  os.path.join(tempfile.gettempdir(), dirname)
        sim_path = os.path.join(base_path, model_basename + '_data')

    return sim_path


# ============================== stackup files  =================================

def get_stackup_dir ():
    """Folder with the latest IHP stackup files that ship with gds2palace
    (SG13G2_FEM_300um.xml, SG13G2_FEM_300um_passi3D.xml, the same two for 200um, SG13CMOS5L_300um.xml,
    IntM4TM2_FEM_300um.xml).
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, 'stackups'),                                 # pip installed package
                  os.path.join(here, '..', '..', 'XML_stackup', 'latest', 'IHP')]  # git clone or editable install
    for candidate in candidates:
        if os.path.isdir(candidate):
            return os.path.normpath(candidate)
    return None


def copy_combine_script (destination_path):
    """Copy combine_extend_snp.py (the version shipped with this gds2palace) next to the model, for run_sim.
    Returns:
        bool: True when the file was written
    """
    scripts_dir = get_scripts_dir()
    if scripts_dir is None:
        return False
    source = os.path.join(scripts_dir, 'combine_extend_snp.py')
    if not os.path.isfile(source):
        return False
    with open(source, 'r', encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(destination_path, 'combine_extend_snp.py'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return True


def get_scripts_dir ():
    """Folder with the result tools combine_extend_snp.py (Palace/Elmer results to
    Touchstone) and palace_summary.py (run summary), which ship with gds2palace.
    They need scikit-rf, which gds2palace itself does not install.
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, 'scripts'),               # pip installed package
                  os.path.join(here, '..', '..', 'scripts')]  # git clone or editable install
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, 'palace_summary.py')):
            return os.path.normpath(candidate)
    return None


def get_testdata_dir (name='palace_smoke'):
    """Folder with small ready-made test models that ship with gds2palace. 'palace_smoke': config.json,
    mesh, port_information.json and the expected port-S.csv, used by gds2palace.scripts.check_palace
    (the Palace smoke test) and by the tests with marker `palace`. 'elmer_smoke': a thermal and an EM
    model for Elmer with their expected results (expected.json), used by gds2palace.scripts.check_elmer.
    Args:
        name (string): model name, default 'palace_smoke'
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.join(here, 'testdata', name)
    if os.path.isfile(os.path.join(candidate, 'config.json')) or os.path.isfile(os.path.join(candidate, 'expected.json')):
        return os.path.normpath(candidate)
    return None


def get_agents_guide_path ():
    """AGENTS.md, the guide for AI coding agents that write model scripts, as it ships with this
    version of gds2palace. Its links are relative to the root of the gds2palace_ihp_sg13g2 repository.
    Returns:
        string: path of AGENTS.md, or None if it is not found
    """

    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, 'guide', 'AGENTS.md'),        # pip installed package
                  os.path.join(here, '..', '..', 'AGENTS.md')]     # git clone or editable install
    for candidate in candidates:
        if os.path.isfile(candidate):
            return os.path.normpath(candidate)
    return None


def get_stackup_path (filename=None):
    """Full path of a stackup file that ships with gds2palace, e.g.
    XML_filename = utilities.get_stackup_path('SG13G2_FEM_300um.xml')
    Without a filename, prints the stackup folder and the available files.
    Args:
        filename (string): stackup file name without path
    Returns:
        string: full path of the stackup file, or of the stackup folder if no filename is given
    """

    stackup_dir = get_stackup_dir()
    if filename is None:
        print(f"Stackup folder: {stackup_dir}")
        if stackup_dir is not None:
            for f in sorted(os.listdir(stackup_dir)):
                if f.endswith('.xml'):
                    print(f"  {f}")
        return stackup_dir
    if stackup_dir is not None:
        path = os.path.join(stackup_dir, filename)
        if os.path.isfile(path):
            return path
        available = sorted(f for f in os.listdir(stackup_dir) if f.endswith('.xml'))
    else:
        available = []
    raise FileNotFoundError(f"Stackup file {filename} is not included with gds2palace, available files: {available}")


def create_run_script (destination_path):
    """Create run script that can be used to start Palace simulation and then run postprocessing.
    With port walls, the calibration standards listed in port_information.json are solved first (an earlier result
    with the same key is reused), then the device.
    Args:
        destination_path (string): target path for run script file
    """
    from . import util_calibration
    txt = '#!/bin/bash\n'
    for line in util_calibration.run_script_lines(destination_path):
        txt = txt + line + '\n'
    txt = txt + 'run_palace config.json\n'
    # the model's own copy of combine_extend_snp.py, from the gds2palace that wrote the model: the combine_snp
    # wrapper runs it when it is there, so the result conversion can't be older than the model (a wrapper from
    # before gds2palace 0.10.0 runs the copy in ~/scripts instead, which may lack e.g. the port wall calibration)
    if copy_combine_script(destination_path):
        txt = txt + 'wrapper=$(command -v combine_snp)\n'
        txt = txt + ('if [ -n "$wrapper" ] && ! grep -q "\\./combine_extend_snp.py" "$wrapper"; then echo "WARNING: your '
                     'combine_snp runs the copy of combine_extend_snp.py in ~/scripts, not the one written next to '
                     'this model; update combine_snp from gds2palace/scripts (see scripts/README.md)"; fi\n')
    txt = txt + 'combine_snp\n'

    cmd_filename = os.path.join(destination_path, 'run_sim')
    with open(cmd_filename, "w", newline='\n') as f:  # write with UNIX EOL
        f.write(txt)
    f.close()   
    
    if sys.platform.startswith("linux"):
        # make it executable
        os.chmod(cmd_filename, 0o755)        


def create_elmer_run_script (destination_path, settings):
    """Create run script that can be used to start Elmer simulation and then run postprocessing
    Args:
        destination_path (string): target path for run script file
        settings (dict): dictionary of model settings, we need to check multithreading setting here
    """

    ELMER_MPI_THREADS = util_elmer.get_ELMER_MPI_THREADS(settings)

    if platform.system() == "Windows":
        # No mpirun on Windows - MS-MPI ships mpiexec instead (different flag: -n, not -np).
        # Plain .bat content, no "#!/bin/bash" shebang line (that's meaningless to cmd.exe
        # and would print a bogus "not recognized" line, though otherwise harmless there).
        if ELMER_MPI_THREADS == 1:
            txt = 'ElmerSolver\n'
        else:
            txt = f'mpiexec -n {ELMER_MPI_THREADS} ElmerSolver case.sif\n'
        txt = txt + 'combine_snp\n'
        cmd_filename = os.path.join(destination_path, 'run_elmer.bat')
        with open(cmd_filename, "w", newline='\r\n') as f:  # write with Windows EOL
            f.write(txt)
    else:
        if ELMER_MPI_THREADS==1:
            txt = '#!/bin/bash\n'
            txt = txt + 'ElmerSolver\n'
            txt = txt + 'combine_snp\n'
        else:
            txt = '#!/bin/bash\n'
            txt = txt + f'mpirun -np {ELMER_MPI_THREADS} ElmerSolver case.sif\n'
            txt = txt + 'combine_snp\n'

        cmd_filename = os.path.join(destination_path, 'run_elmer')
        with open(cmd_filename, "w", newline='\n') as f:  # write with UNIX EOL
            f.write(txt)


def check_module_version(module_name, expected_version):
    """Check version of a module
    Args:
        module_name (string): name of module
        expected_version (_type_): expected module version

    Raises:
        RuntimeError: version mismatch
        RuntimeError: does not provide version information
    """
    module = importlib.import_module(module_name)
    version = getattr(module, "__version__", None)
    if version is not None:
        if getattr(module, "__version__", None) < expected_version:
            raise RuntimeError(f"{module_name} version mismatch: expected {expected_version}, got {module.__version__}")
    else:
            raise RuntimeError(f"{module_name} does not provide version information, please update!")
