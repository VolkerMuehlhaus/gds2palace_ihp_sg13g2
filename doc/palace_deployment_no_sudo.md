# Installing Palace on Linux without sudo

Status: decision document of 2026-12-04, status updated 2026-12-05. Most of it is implemented in
gds2palace 0.13.2, setupEM 0.21.1 and gds2palace_mcp 0.11.1; the end of section 6 lists what is
done and what is open.

Part I shows what a user will type. Parts II and III explain the problem and the design, for
the maintainer. Part IV holds the measurements.

---

# Part I: what a user will type

This part is written for a designer who has a Linux account without sudo, for example on a
university compute server, and a Windows or Linux laptop for layout work. The commands need
gds2palace 0.13.2 or newer.

## On the Linux machine that will run Palace

```bash
# 1. Python and the workflow. No root needed. uv brings its own Python.
curl -LsSf https://astral.sh/uv/install.sh | sh
uv venv ~/venv/palace --python 3.12
source ~/venv/palace/bin/activate
pip install gds2palace palace-solver

# 2. Write the run_palace command and check that Palace works here.
python -m gds2palace.scripts.install_palace
```

`palace-solver` is the Palace solver as a Python package. It is about 100 MB and contains
Palace, all its libraries and its own MPI. It runs on any 64-bit x86 Linux from 2019 on,
which means RHEL 8, Ubuntu 20.04 or newer, and on 64-bit ARM Linux.

Step 2 writes the `run_palace` command that the `run_sim` scripts of gds2palace call. It
checks the machine, runs a small test model, and prints `Palace <version> is ready` and the
path of the active `run_palace`. If something is missing, it says what, and it names the
alternatives: the container image for machines that have Apptainer, or running Palace on
another machine.

Disk space: about 2 GB for Python, the workflow and Palace, plus your simulation results.
RAM: 32 GB for typical inductor and transformer models, 64 GB or more for large ones. If
your home directory has a small quota, create the venv on a project filesystem instead of
`~/venv/palace`.

## Running a model

Generate the model as described in the user's guide, with `settings['no_gui'] = True` and
`python -u model.py`. Then run Palace from the model's data folder:

```bash
cd palace_model/<model>_data
./run_sim
```

Palace uses the cores of the machine, up to 16 by default. For another number, type
`PALACE_NP=8 ./run_sim`. The results appear in `output/<model>/` and as `<model>.s2p`, as
today.

## Laptop and server

The usual split is: layout, ports and model setup on the laptop with the KLayout plug-in or
setupEM, and Palace on the Linux machine. The **Run** button of setupEM uses
`run_palace_remote`. It copies the model to the server by ssh, runs it there and copies the
results back. This needs passwordless ssh, see `scripts/README.md`. On the laptop you need
only setupEM, nothing from Part I.

Two groups of system libraries matter on the Linux machine, and step 2 checks both. The
mesher of gds2palace, gmsh, needs about ten X11 and OpenGL libraries even without a window
(libGLU, libX11, libXrender and others). Servers used with a graphical EDA tool have them.
Without them, gds2palace cannot generate models on that machine; the check prints the
package names for the administrator, and until then you generate the models on your laptop
and run only Palace on the server. The setupEM window needs about 25 more libraries. If it
does not start, ask the administrator for the packages the check names, or run setupEM on
your laptop. The solver itself needs none of these.

On Windows, Palace keeps running in WSL, installed by the Windows installer as today. There
is a Windows version of `palace-solver`, but it crashes on gds2palace models, see Part IV.

## Updating

Palace gets faster with each release. Update a few times a year:

```bash
pip install -U palace-solver
python -m gds2palace.scripts.install_palace      # rewrites run_palace and reruns the test
```

`pip install -U gds2palace[palace]` updates gds2palace and Palace together. pip then also
raises Palace to the version that the new gds2palace needs.

If you run Palace somewhere else, for example on another machine or in a container, and it
is too old for a new gds2palace, Palace stops at startup with a schema error. The error
names the option it does not know. Update that Palace.

To reproduce an older result with the Palace version it was made with, install that version:
`pip install palace-solver==0.19.0`. The version of each run is recorded in its `palace.json`.

## Less common: a shared cluster with a job scheduler

Skip this section unless your Linux machine is a cluster where programs must be submitted
to a queue with SLURM, PBS or a similar system, and must not run on the login node.

On such a cluster, do steps 1 and 2 once on the login node. Then run each model as a job.
`run_sim` is an ordinary shell script, so it goes into the job script unchanged. With SLURM:

```bash
#!/bin/bash
#SBATCH --job-name=palace
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=04:00:00
source ~/venv/palace/bin/activate
cd palace_model/<model>_data
./run_sim
```

`sbatch job.sh` submits the job. The `#SBATCH` lines are the request to the scheduler: one
machine, 16 cores, 64 GB, at most 4 hours. Palace takes the core count from the job. One job
uses one machine with any number of its cores. Spreading one model over several machines is
not part of this setup.

If the compute nodes have no internet, that is fine. The venv and the solver were installed
on the login node and the compute nodes can see them. If the login node has no internet
either, run `pip download palace-solver gds2palace` on any computer, copy the files over,
and `pip install` them from the copy.

---

# Part II: the problem and what exists today

## 1. The problem

Before gds2palace 0.13.2, a Linux user installed the toolchain only with
[`scripts/install_linux/install_gds2palace.sh`](../scripts/install_linux/README.md). The
script creates a venv, installs setupEM and gds2palace from PyPI, and installs Palace as the
prebuilt Apptainer image `oras://ghcr.io/volkermuehlhaus/palace_0200`, 370 MB. This is still
the default route. Three of its steps need `sudo`:

| Step | Why root is needed | Who is affected |
|---|---|---|
| Apptainer itself | PPA and `apt install apptainer`. Pulling and running the `.sif` needs no root. | Everyone without sudo |
| Qt/XCB runtime libraries for the setupEM GUI | `apt install libxcb-* libxkbcommon-x11-0`, see "Missing libraries" in the setupEM README | GUI users only |
| `python3-venv` and `python3.X-venv` | Debian and Ubuntu ship the venv module as a separate package | Debian and Ubuntu users |

Users of other solvers type one command, and the package fetches its binaries by itself.
Two constraints shape what we can do:

- gds2palace, setupEM and the other Python packages release often. Palace releases rarely,
  with 0.18.1, 0.19.0 and 0.20.0 in 2026. The Python side and the solver must be versioned
  and delivered separately. The Python side must know which solver version it needs.
- Users without sudo mostly work on university and HPC servers. These run RHEL 8 and 9,
  Rocky, or Ubuntu 22.04. Container features are often switched off by the administrator.
  There is often a job scheduler. Environment modules often put other MPI and BLAS libraries
  on `LD_LIBRARY_PATH`.

## 2. What exists today (verified 2026-12-04)

### 2.1 Upstream Palace

- The GitHub releases carry no binaries. v0.20.0 has zero assets. There is no public
  container image.
- Since April 2026, upstream CI builds Spack-based OCI and SIF images for every release
  (PRs #698 and #714). It builds them for `x86_64_v3`, `x86_64_v4`, `sapphirerapids`,
  `aarch64`, Neoverse and CUDA. The images go to a private Amazon ECR repository and a
  private S3 bucket. The bucket `palace-ci-containers` answers HTTP 403. No documentation
  page mentions these images.
- The documentation recommends Spack. In issue #60 from 2023, the maintainers wrote that they
  prefer to supply container recipes rather than registered containers.
- No package index has Palace binaries from upstream. It is not on conda-forge, not in
  Spack's public build caches or E4S, not in Homebrew, nixpkgs or Flatpak. The Spack recipe
  knows versions up to 0.18.1 plus `develop`. The PyPI name `palace-fem` is an empty
  reservation.

### 2.2 `palace-solver`: Palace as a PyPI wheel (third party)

[palace-solver](https://github.com/benvial/palace-solver) packages Palace as binary wheels
on PyPI. The license is Apache-2.0. The repository was created on 2026-09-04 and has one
maintainer. `pip install palace-solver` gives Palace 0.19.0, released 2026-11-18, three weeks
after the upstream tag. The build has the full feature set: SuperLU_DIST, STRUMPACK with ZFP,
MUMPS, SLEPc, ARPACK, libxsmm, GSLIB, OpenMP, 32-bit integers. The wheel includes an MPICH
with its Hydra launcher, available as `palace-mpiexec`. The `palace` command takes the same
options as the upstream wrapper, for example `palace --np 4 config.json`.

Wheels per release:

| Wheel | Size | Runs on |
|---|---|---|
| `manylinux_2_28_x86_64` | 104 MB | glibc 2.28 or newer, which is RHEL 8, Debian 10, Ubuntu 20.04 and later. Any x86-64 CPU. |
| `manylinux_2_28_aarch64` | 65 MB | same glibc, any ARMv8-A CPU |
| `macosx_15_0_arm64` | 62 MB | macOS 15, Apple Silicon |
| `win_amd64` | 53 MB | Windows 10 or newer, with MS-MPI included |

What the unpacked x86_64 wheel shows:

- The binary `palace-real` needs only GLIBC 2.14 and GLIBCXX 3.4.21. The included libraries
  need at most GLIBC 2.27.
- The RPATH is `$ORIGIN/../../palace_solver.libs`, written as `DT_RPATH`. The dynamic loader
  searches `DT_RPATH` before `LD_LIBRARY_PATH`, so libraries from the environment cannot
  replace the included ones.
- auditwheel renamed the libraries with a hash, for example `libmpi-0a04396a.so.12.5.2`. A
  site library with the normal name cannot shadow them.
- A `glibc-hwcaps/x86-64-v3` directory holds AVX2 builds of libpalace, MFEM, hypre and
  libCEED. glibc 2.33 or newer loads them by itself on AVX2 CPUs. The README quotes 1.1 to
  1.3 times faster sweeps than the baseline build. OpenBLAS selects its kernels at run time.
  There is no AVX-512 code.
- libstdc++, libgcc_s and `libatomic.so.1` come from the host. The manylinux_2_28 policy
  allows all three.
- The package refuses to start a rank that was launched without an MPI rendezvous. The author
  measured this failure: without the check, every rank solves the whole problem and
  overwrites the output of the others, with exit code 0.
- Maintenance: a weekly workflow opens a version-bump pull request when upstream releases.
  A second workflow installs the published wheel on every platform and runs a solve. The
  PyPI file-size increase above the 100 MB default is already granted.

Part IV has the measurements. On Linux the wheel gives the same results as our Apptainer
image, with a 5 to 10 percent longer run time. The Windows wheel crashes on gds2palace
models.

### 2.3 The gsim and PalaceToolkit pattern

[gsim](https://github.com/gdsfactory/gsim) from gdsfactory is installed with `pip install
gsim`. For a local Palace run on Linux x86_64 it downloads a Palace runtime packaged as a
wheel from the GitHub releases of
[EpsilonForge/PalaceToolkit](https://github.com/EpsilonForge/PalaceToolkit). The file is
`palacetoolkit_palace_cpu-0.18.0-py3-none-linux_x86_64.whl`, 132 MB. gsim unpacks it into
`~/.cache/palacetoolkit/runtime/` and runs its `bin/palace`. The wheel is a plain CMake
superbuild on `ubuntu-24.04` runners. The libraries are collected with `ldd`, the RPATH is
`$ORIGIN/../lib`, and a wrapper sets `OPAL_PREFIX` for the included Open MPI. I inspected
the wheel: it needs glibc 2.38 and the gcc-13 libstdc++ of the host. So it runs only on
Ubuntu 24.04-class systems, and only for Palace 0.18.0. The mechanism is good.
`palace-solver` does the same with a much lower glibc requirement.

### 2.4 Our own container image

The published `palace_0200` image is a Spack build on Ubuntu 24.04 with glibc 2.39, for
`x86_64_v3`, 370 MB. Its recipe is
[`palace_container/palace_0200.def`](palace_container/palace_0200.def), including the fix
for libCEED's `-march=native`. It runs wherever Apptainer runs. Images for 0.18.1, 0.19.0 and
0.20.0 exist. The 0.19.0 image is the reference for the measurements in Part IV.

The first version of this document planned to build a relocatable tarball from this image.
The runtime packages are about 550 MB uncompressed, and only glibc comes from the host, so
this would work. With `palace-solver` available, the tarball is not needed. The image stays
as the fallback for machines that cannot run the wheel.

### 2.5 Apptainer without root

Apptainer itself can be installed without root in two ways: the official
`tools/install-unprivileged.sh`, or the conda-forge package `apptainer` 1.6.0, updated
2026-12-02. Both need unprivileged user namespaces in the kernel. Shared machines often block
them: `user.max_user_namespaces=0`, on Debian `kernel.unprivileged_userns_clone=0`, on Ubuntu
24.04 and newer the AppArmor setting `apparmor_restrict_unprivileged_userns=1`. The
`--fakeroot` option also needs entries in `/etc/subuid`. A user cannot change any of these.
So Apptainer without sudo works on many machines, but not on all. Docker needs a daemon.
Rootless Podman needs user namespaces too. A pip wheel needs none of this.

### 2.6 EMStudio's Palace CI build

EMStudio from IHP has two workflows for Palace. `publish-palace-ci-bin.yml` does not compile
Palace. It pulls the Docker image `ghcr.io/benvial/palace:v0.16.0`, which is by the author of
`palace-solver`. It copies `bin/palace*` and every library that `ldd` lists into a tarball,
adds an `env.sh` that prepends `LD_LIBRARY_PATH`, and attaches the tarball to a GitHub
release `palace-bin-v0.16.0`, 64 MB. `palace-e2e-nightly.yml` runs one end-to-end test every
night. It uses a prebaked mesh because gmsh hangs on GitHub runners, runs Palace in Docker,
and compares with a golden Touchstone file.

The tarball needs glibc 2.38, since its base is Ubuntu 24.04. Its `RUNPATH` is an absolute
path from the image, so it only works with `env.sh`. The smoke test is `palace --help`. This
is a CI asset, not a distribution for users. The idea to keep is the nightly end-to-end test
with a golden Touchstone file.

### 2.7 How other open-source solvers do it

| Solver | One-command install without root | What it gives up |
|---|---|---|
| FEniCSx / dolfinx | conda-forge (`fenics-dolfinx mpich`), Docker | generic MPICH, no site MPI |
| Meep | `pip install pymeep` with an `mpich` wheel | MPICH ABI only |
| PyMFEM | `pip install "mfem[mpich]"` | MPICH wheel MPI only |
| NGSolve | pip wheels, MPI-parallel binaries since 24.04 | generic MPI |
| gmsh | `pip install gmsh`, a 40 MB manylinux wheel | nothing, it is serial |
| openEMS | none on Linux. Source build script, Windows zip only | |
| Elmer | none. Source releases, PPA that needs root | |

`palace-solver` follows the Meep and PyMFEM pattern: an included MPICH, single node, pip.

### 2.8 The GUI side

setupEM uses PySide6 from PyPI. PySide6 includes Qt, but its xcb platform plugin needs
`libxcb-*` and `libxkbcommon-x11` from the host. The `python3-venv` problem exists only on
Debian and Ubuntu. Red Hat systems ship `venv` with Python.

## 3. Options

| | Option | No root | Needs user namespaces | glibc needed | Effort for us | Verdict |
|---|---|---|---|---|---|---|
| A | `pip install palace-solver` plus a small `run_palace` writer in gds2palace | yes | no | 2.28 | small: one script, installer and setupEM changes | **main path** |
| B | Keep the `.sif`. Install Apptainer via conda-forge or `install-unprivileged.sh` | yes | **yes** | none, the image has its own | small: installer branch and docs | fallback |
| C | Own relocatable tarball built in CI, the plan of the first version | yes | no | 2.34 | medium, ongoing | insurance only: a fork of the `palace-solver` build if that package stops |
| D | Spack binary cache on ghcr.io | yes | no | glibc of the build image | medium, and users must install Spack | no |
| E | conda-forge feedstock for Palace | yes | no | conda's own | large and ongoing | no |
| F | Remote run with `run_palace_remote` on a machine that has Palace | yes | no | none | exists | keep documenting |

---

# Part III: recommended design

## 4.1 The solver: `palace-solver` from PyPI

The solver is installed with `pip install palace-solver` into the same venv as gds2palace.
We add little:

- **A dependency extra, not a hard dependency.** `gds2palace[palace]` requires
  `palace-solver>=0.19; sys_platform == "linux"` (implemented in 0.13.2). setupEM is to get the
  same extra (open). It is not a
  hard dependency because many users run Palace elsewhere, on a remote server, in Apptainer
  or from Spack, and Windows users run it in WSL. The installers use the extra.
- **The version floor lives only in that specifier.** gds2palace writes config options that
  older Palace releases do not know. Examples are `ComplexCoarseSolve`, on by default since
  gds2palace 0.8.0, `Verbose`, and the port-wall settings. The floor is the oldest Palace
  that accepts the configs gds2palace writes today. It is raised in `pyproject.toml` when a
  new option is adopted. pip enforces it at every install and upgrade.
- **No version constant and no runtime check in the code.** Palace validates `config.json`
  against its embedded schema. The schema has `additionalProperties: false` in 62 places, so
  Palace stops at startup with an error that names the unknown key. A too-old Palace
  therefore fails early and clearly on its own. A check inside gds2palace would also be wrong
  whenever the Palace that runs the model is not the one in the venv, as with
  `run_palace_remote`, WSL or Apptainer. Instead, the FAQ gets an entry (open): "Palace stops with
  a schema error after a gds2palace update. That Palace is older than the option named in
  the error." `palace_summary` already reads the Palace version from `palace.json`.
- **Newest by default.** pip installs the newest release, and `pip install -U palace-solver`
  updates. We pin no version, because Palace gets faster with each release. Installing an
  older version with `pip install palace-solver==X` is a deliberate choice, made to reproduce
  an older result.

## 4.2 `run_palace`: the contract stays the same

`run_sim`, written by `create_run_script()`, calls `run_palace config.json` and then
`combine_snp`. Both must be on `PATH`. setupEM checks for exactly these two commands. The MCP
server's `submit_simulation` starts the `run_palace` of a target. None of this changes.

`python -m gds2palace.scripts.install_palace` (implemented 2026-12-04 in
`scripts/install_palace.py`, about 250 lines) does three things:

- **Checks.** The system is Linux on x86_64 or aarch64 with glibc 2.28 or newer.
  `palace-solver` is importable in this venv. If not, the script says so, and `--install`
  runs the pip install. `libatomic.so.1` can be loaded. It is missing on minimal RHEL
  systems. The message names the package, `libatomic` on RHEL and `libatomic1` on Debian
  and Ubuntu, and the alternatives if it cannot be installed. It also runs the GUI library
  check of `check_system_libs` (section 4.5) and prints what the user has and its limits.
- **Writes `run_palace`** into `sys.prefix/bin`, and says so if that directory is not on
  `PATH`:

  ```bash
  #!/bin/bash
  # written by gds2palace install_palace for palace-solver (Palace 0.19.0)
  exec "<venv>/bin/palace" --np "${PALACE_NP:-N}" "$1"
  ```

  N is the core count of the machine at install time, capped at 16. The option `--np` sets
  another value. `PALACE_NP` overrides it for one run. This replaces the `-np 8` that users
  edit by hand in today's `run_palace`. The comment line is a marker. A later run of the
  script overwrites its own wrapper, but keeps a hand-written `run_palace` unless `--force`
  is given. Section 4.4 has the variant for job schedulers, which the script writes on every
  machine. If no `combine_snp` is on `PATH`, it writes one next to `run_palace`, with the same
  marker rule.
- **Runs the Palace smoke test**, described below, and prints `Palace 0.19.0 is ready:
  <path>`. It then prints which `run_palace` comes first on `PATH` and which Palace that one
  starts. A stale wrapper from an older installation cannot hide the new one unnoticed.

**The Palace smoke test.** One small test model, used in three places.

- *At install time*, as the last step of `install_palace`. This is the proof that Palace
  works on this machine. It runs through `run_palace`, not through `palace` directly, so the
  whole chain is tested: the wrapper, the core count, the MPI launcher, the output files.
  The size target for the model was a few seconds of solve time on a workstation, so that
  the install does not feel stuck; it is a design target for the model, not a limit.
- *On demand*, as `python -m gds2palace.scripts.check_palace` (implemented 2026-12-04, in
  `scripts/check_palace.py`), and in setupEM as Simulator > Check Solver Installation (setupEM
  0.21.1). When a user reports that a
  model fails, the first question is whether the test passes. That separates a broken Palace
  installation from a broken model.
- *For the maintainer*, as a pytest marker `palace` in gds2palace that runs reference models
  through the installed Palace and compares with stored results (implemented 2026-12-04 in
  `tests/test_palace_runs.py`: the smoke test thru line, the L2n0 inductor and the rfcmim
  capacitor, stored in `tests/golden/palace/`). This test
  runs before a new Palace version is accepted and before the version floor in
  `pyproject.toml` is raised. `pytest -m examples` meshes the examples today but never
  solves them, so this gap exists regardless of `palace-solver`.

What the test checks: 1 rank and 2 ranks give the same S-parameters. The values match the
stored ones within a tolerance. `combine_snp` produces a Touchstone file. The physics is
right: S21 near 0 dB and S11 well below -30 dB for a matched thru line. The test prints the
differences and the run times, not only pass or fail. Run time is never a criterion: the
model solves in seconds on a workstation and may take a minute or more on a laptop or in
WSL. A timeout of 30 minutes catches only a hung run.

Two design points:

- The package ships the mesh, not the layout. Meshing takes longer than the solve and
  depends on the gmsh version, so the test carries a ready `config.json`, a small `.msh` and
  the expected `port-S.csv`. This isolates Palace. The `line_viaport` example is too big for
  this, 7 MB of mesh and a minute on 16 cores. A short thru line with a coarse mesh and two
  or three frequencies gives a small file and a few seconds. As built: a 120 µm line written by
  code, a 25 µm chip, two frequencies, a 0.16 MB mesh, 10 s on one rank and 4 s on two ranks
  with Palace 0.20.0 on the workstation of Part IV.
- The tolerance must allow for Palace versions. Measured with the shipped thru line: Palace
  0.19.0 against the stored 0.20.0 values differs by 8e-4 dB, and 1 against 2 ranks of 0.20.0
  by 2.6e-4 dB, because the direct solvers partition differently. The stored values therefore
  get a tolerance of 5e-3 dB and 0.05 degrees, and the rank comparison 2e-3 dB and 0.02
  degrees. A solver problem shows up as 0.01 dB or more. The physics check catches a gross
  error whatever the version.

Why a written wrapper and not a `run_palace` console script in gds2palace: gds2palace is
also installed on Windows. A `run_palace.exe` in the Windows venv would compete with the
installer's `run_palace.bat`, which forwards to WSL. On Linux, a console script would
silently replace a user's own `run_palace` for Apptainer or Spack as soon as the venv comes
first on `PATH`. An explicit step with a printed result is safer.

**`combine_snp` stays with gds2palace.** `combine_extend_snp.py` has changed with gds2palace
releases. That is why `create_run_script()` copies it next to each model, and why the
wrapper prefers that copy. The fallback for models without that copy, older than 0.10.0, was
a copy downloaded from `main` at install time, which goes stale. On Linux it is now
`python -m gds2palace.scripts.combine_extend_snp` from the venv (implemented 2026-12-04), so
it always matches the installed gds2palace, and the Linux installer no longer downloads it.
The installer still downloads `palace_summary.py`; `python -m gds2palace.scripts.palace_summary`
does the same. The WSL helper venv keeps its downloaded copy (decided 2026-12-04): it has no
gds2palace, and a gds2palace there would drift from the one in the Windows venv anyway.

**Installers and setupEM.** `install_gds2palace.sh` keeps the Apptainer container as the
default (decided 2026-12-04) and takes the pip route when there is no sudo, when Apptainer
cannot be installed, or when the user declines it; `--palace pip|apptainer` chooses on
purpose. It says why it switches, installs `palace-solver`, runs `install_palace`, and ends
with the smoke test result and how to switch later. Without `python3-venv`, or with a system
Python older than 3.10 (RHEL 9 has 3.9, too old for palace-solver), and without sudo, it
installs uv into `~/.local/bin` and makes the venv with uv's Python 3.12. curl is optional
(wget is used instead, or the optional downloads are skipped). All of this is implemented
(2026-12-04, tested in containers).

setupEM (0.21.1, implemented 2026-12-05) has one entry, Simulator > Check Solver
Installation, and no separate install entry, so that a user meets one route per machine.
It checks the solver selected in the Simulator menu; for Palace it runs `check_palace` in a
window, in WSL on Windows (for Elmer, `check_elmer`, natively). When the check finds no `run_palace`,
the window offers the install route of the machine: on Linux a button that runs
`install_palace --install` in the same window, ending with the check; on Windows a pointer to
the Windows installer. setupEM runs both scripts as files of the installed gds2palace, so an
editable install and WSL without gds2palace work too.

Open is the WSL side. The plan was that
`install_palace_wsl.sh` does the same inside WSL, which would remove Apptainer and its PPA
from the Windows installation. But the WSL helper venv has no gds2palace (see
`combine_snp` above), and the smoke test data of `install_palace` ships with gds2palace. It
would have to be downloaded too, as `check_palace --testdata` allows. So WSL keeps Apptainer
until that route is chosen.

**Process names in setupEM and the MCP server.** Both find running Palace processes by the
name `palace-x86_64`. setupEM sums the memory of these processes for its status line and
kills them when the RAM limit is reached (`setupEM.py`, `_measure_palace_memory_gb` and
`_kill_palace_process_for_ram_limit`). The MCP server uses the name in `palace_run.py` to
see whether Palace runs on a target. The binary inside `palace-solver` is called
`palace-real`. With the wheel, setupEM therefore showed 0 GB and the RAM limit never fired,
see Part IV, 8.3. The Stop button is not affected.

Implemented 2026-12-04 (setupEM 0.21.1, gds2palace_mcp 0.11.1): both match a fixed list of
the Palace binaries, `palace-x86_64` (Apptainer image, Spack), `palace-aarch64` and
`palace-arm64` (ARM) and `palace-real` (`palace-solver`). Taking the name from `run_palace`
was not done: `run_palace` is a user's script and need not name the binary. A second bug
came up on the way. Under WSL, setupEM ran the RAM-limit kill as
`bash -lc "pkill -f palace-x86_64 || pkill -f run_palace"`. The names stood in the command
line of that shell, so `pkill` killed its own shell, and the second name was never tried. It
now runs `wsl.exe -e pkill -f "<name>|<name>|..."` without a shell.

## 4.3 Windows

The `win_amd64` wheel installs, and `palace --help` runs without an MS-MPI installation. But
the first gds2palace model crashed before solving, see Part IV. So Palace stays in WSL on
Windows, with the simplification described above.

For the record, the Windows session read the source of setupEM and the installers on
2026-12-04. A native Windows path would need the following:

- `run_sim` is a bash script. It uses `if`, `cmp`, `cp`, `date`, `command -v` and `grep` for
  the port-wall calibration standards. gds2palace would have to write a native runner, as it
  already writes `run_elmer.bat` for Elmer on Windows.
- setupEM checks WSL with `wsl.exe -l -q` and `bash -lc "command -v run_palace"`. These would
  become `shutil.which`, as on Linux. The memory poll runs `ps -eo rss,args` through WSL and
  sums the Palace processes. The RAM-limit kill runs `pkill -f` through WSL. Both need native
  versions with the executable names of the Windows wheel.
- After the crash, the wheel's `smpd.exe` kept running and locked the venv until it was
  killed by hand. A native Stop would have to clean up `smpd` and `mpiexec` too. pip cannot
  upgrade or remove the wheel while they run.
- `combine_snp` could run natively as `python -m gds2palace.scripts.combine_extend_snp` in
  the Windows venv. That needs scikit-rf there.

Revisit this when a later `palace-solver` release runs a gds2palace model on Windows. A
1-rank run and other libCEED backends were not tried.

## 4.4 Job schedulers (less common)

This applies to clusters with SLURM or PBS, where programs must not run on the login node.
The user view is the last section of Part I.

- Install on the login node, including the smoke test of `install_palace`, a small model on 1
  and 2 ranks. Solve inside a job. `run_sim` goes into the job script unchanged.
- Inside a job, the wrapper should use the core count of the allocation. For this,
  `install_palace` writes the line
  `np="${PALACE_NP:-${SLURM_CPUS_PER_TASK:-${SLURM_CPUS_ON_NODE:-N}}}"` instead of the plain
  line in 4.2. It can do this always, because the extra variables are simply unset on other
  machines. `PALACE_NP` still wins. The cap of 16 at install time keeps a default install from
  starting 64 ranks on a login node.
- With `--ntasks=1` and `--cpus-per-task=N`, `palace --np N` starts the N ranks with the
  included Hydra launcher inside the allocation. The included MPICH has no Slurm or network
  fabric integration and is single node by design. `palace-solver` refuses ranks started by
  a foreign launcher without a rendezvous. A mistaken `srun palace ...` therefore fails with a
  message instead of producing N copies of the same result.
- The MCP server's `submit_simulation` starts `run_palace` detached on a target. On a
  scheduler host it should submit a job instead. That is a change in gds2palace_mcp, noted
  here and not designed here.

## 4.5 Python and the GUI without root

- **Python.** `uv` installs into the user's home with one `curl | sh` and brings its own
  CPython. Neither `python3-venv` nor an old system Python matters then. The recommended
  form is `uv venv ~/venv/palace --python 3.12`, followed by `pip install` as today. The venv
  layout and path that all documentation assumes stay the same.
- **The mesher, a finding of 2026-12-04.** gmsh's library needs about ten host libraries
  even headless: libGL, libGLU, libX11, libXcursor, libXext, libXfixes, libXft, libXinerama,
  libXrender, libfontconfig and libgomp (measured in bare Debian 13, Ubuntu 22.04 and Rocky 9
  images). Without them `import gmsh` fails with `libGLU.so.1: cannot open shared object
  file`, so gds2palace cannot generate a model there. Up to 0.13.1, `python -m
  gds2palace.scripts.X` could not even start, because importing the package imported gmsh.
  Since 0.13.2 the package loads its modules on first use, and only `simulation_setup`
  imports gmsh, so the check and result tools start without these libraries. The no-sudo story is
  therefore: the solver needs nothing from the host but glibc and libatomic; the mesher needs
  these ten libraries; the GUI needs 25 more. Servers used with graphical EDA tools have the
  first ten. The installer runs the scripts as files, found through
  `importlib.util.find_spec`, which also works with older gds2palace versions.
- **The system library check.** `python -m gds2palace.scripts.check_system_libs` (implemented
  2026-12-04; as a file where gmsh fails) runs `ldd` on gmsh's library and on PySide6's xcb
  plugin, lists the missing libraries of each group, and prints the one-line install command
  for the administrator with the package names of the detected distribution family
  (Debian/Ubuntu or RHEL/Rocky). The installer runs it after installing setupEM.
- **The GUI.** The setupEM window needs 25 X11 libraries from the host, measured with
  `ldd` on the PySide6 xcb plugin in a bare `ubuntu:22.04` container: `libxcb` and eleven
  `libxcb-*` utilities, `libxkbcommon`, `libX11`, `libGL`, `libEGL`, `libdbus-1`,
  `libfontconfig`, `libfreetype` and `libglib`. Every Linux desktop has them. A server
  account without sudo may lack the xcb ones. A conda-forge environment could supply all of
  them, since `qt6-main` depends on exactly this set and conda-forge `pyside6` carries a
  dist-info that pip accepts. It was not pursued: it means a second package manager and a
  500 MB environment for the user, a Qt version behind PyPI, an untested mix of conda-forge
  Mesa with the host's graphics driver for the 3D field viewer, and one more install path to
  support, for the few users who want a Qt window on a server. The decision: the no-sudo goal
  is the solver and the headless workflow. The GUI belongs on the laptop, and on a server the
  administrator installs the packages from the setupEM README.

## 4.6 Fallbacks and insurance

- **Apptainer image.** Keep publishing `palace_<version>.sif` for machines where the wheel's
  checks fail and for users who already have Apptainer. Building it in CI from the existing
  `.def` would end the manual builds. Low priority.
- **If `palace-solver` stops being maintained.** Its build is fully scripted in
  `wheelbuild/`, `scripts/build-in-container.sh` and GitHub Actions, and the license is
  Apache-2.0. The insurance is a fork under our own name, published to PyPI under a new name,
  and a one-line change of the extra in gds2palace. That fork would be the `palace-runtime`
  repository that the first version of this document proposed. It is created only if needed.

## 5. Risks and limits

- **One third-party maintainer** stands between us and the solver. The scripted build and the
  license limit the risk, see 4.6. We pin nothing, so a stalled package shows up as "no new
  Palace version", not as a breakage.
- **Release lag.** Palace 0.20.0 was tagged on 2026-11-23. On 2026-12-04 and 2026-12-05,
  `palace-solver` is still at 0.19.0. The weekly bump workflow exists, but the release itself is a manual step.
- **`libatomic.so.1` comes from the host.** The manylinux policy allows this. On Ubuntu and
  Debian the package has priority "important" and is always installed. On RHEL 8 it is a
  separate package, and minimal container images lack it. `install_palace` checks for it.
- **5 to 10 percent slower** than our `x86_64_v3` Spack build on this workstation, see
  Part IV. This is the price of a baseline build with hwcaps variants and MPICH. It is
  acceptable for a one-command install. Users who need the last 10 percent build with Spack.
- **Single node.** Multi-node users rebuild with Spack or use the MPI of their site. Every pip
  or conda solver makes the same trade.
- **Trust.** Users install a binary from PyPI, the same channel they already use for
  gds2palace, gmsh and PySide6. Sites that want more can use pip's hash checking with
  `--require-hashes`.
- **Windows.** No native path for now. WSL stays.

## 6. Assessment: how much this helps

A sober look at the plan, written for the maintainer.

**For users**

- The plan removes one real blocker for a small group: Linux users without sudo on a
  workstation or server. For them the install goes from "impossible without an
  administrator" to five commands. Linux users with sudo already have a working installer.
  Windows users, probably the majority, see no change. WSL stays. The only gain there is that
  Apptainer disappears inside WSL, where sudo was rarely the problem.
- Nothing else gets simpler. The model script, ports, stackup choice, mesh settings and
  `run_sim` are untouched. If most support questions are about modelling and not about
  installation, this plan addresses the smaller share.
- The GUI stays out of reach without root. A conda-forge route exists on paper and was
  dropped as not worth its cost, see 4.5. The honest Part I is a headless workflow plus a
  laptop, not a one-command experience.
- "Always newest" now depends on a third party. Palace 0.20.0 was two weeks old on
  2026-12-04 and `palace-solver` was still at 0.19.0. Our own image was ready three days
  after the tag. Users get new Palace releases later than today, not sooner.
- Untested where it matters: glibc 2.28 was tested in a container, not on a real RHEL 8
  login node with environment modules loaded. Run times were measured on one-minute models
  only. The uv path was never run end to end.

**For the maintainer**

- Work saved: no CI build of Palace, no `palace-runtime` repository, no fetcher, and the
  manual Apptainer builds can stop. That is the real saving, about a day per Palace release.
- Work added: the `install_palace` script with the smoke test model, extras in two
  `pyproject.toml` files, three installer scripts, a setupEM menu entry, the process-name fix
  in setupEM and the MCP server, the pytest marker, and the documentation that mentions
  Apptainer today in the README, the user's guide, the FAQ and `AGENTS.md`. Several days
  once. Then ongoing: every `palace-solver` release needs the regression run, and every
  config schema change needs new stored values for the smoke test.
- Two install paths instead of one. Unless the Apptainer image becomes legacy, the support
  matrix grows. Keeping it as a fallback is the right first step and the wrong steady state.
- Problems we cannot fix: a broken wheel, the Windows crash or a lagging release live in
  another person's repository, and our users report them to us. The smoke test helps triage.
  The fork is the insurance, but a fork means doing the build work the plan saved.
- Once Part I is in the README and the user's guide, this document is the record of the
  decision and the measurements.

**Order of implementation.** The small parts first, because they pay off regardless: the
process-name fix, the smoke test, the pytest marker, the `combine_snp` fallback. Then the
extra and `install_palace`. Decide after a few months of `palace-solver` releases whether the
Apptainer image becomes legacy. The maintainer dropped the conda-forge route for the GUI. Do not expect fewer support questions beyond the
installation ones.

**Status on 2026-12-05.** Done, in gds2palace 0.13.2, setupEM 0.21.1 and gds2palace_mcp
0.11.1 (pull requests open, not released):

- the process names in setupEM and the MCP server, and the shell-free RAM-limit kill under WSL;
- the smoke test `check_palace` with its shipped thru line;
- the pytest marker `palace` with three reference models;
- the `combine_snp` fallback, Linux only;
- the extra `gds2palace[palace]`;
- `install_palace`, including the job scheduler line;
- `check_system_libs`;
- the fallback in `install_gds2palace.sh`: pip route without sudo, `--palace pip|apptainer`,
  uv for Python;
- gds2palace loads gmsh only when a model is built;
- `AGENTS.md` names `install_palace` and `check_palace`; `scripts/README.md` has
  `check_palace`;
- setupEM: Simulator > Check Solver Installation, with the install button on Linux when no
  Palace is found.

Open:

- the user documentation: README, user's guide and FAQ still describe only Apptainer; the FAQ
  entry on schema errors (4.1);
- setupEM: the extra `setupEM[palace]`;
- WSL: Palace from `palace-solver` instead of Apptainer, see 4.2;
- `check_palace` on Windows from the command line, through `run_palace.bat` (setupEM runs it
  in WSL);
- the MCP server's `submit_simulation` on a scheduler host (4.4);
- a test on a real cluster login node with environment modules, and an end-to-end run of the
  uv path on a real machine;
- an empty `scripts/__init__.py`, so that `python -m gds2palace.scripts.X` also works in an
  editable install;
- the decision whether the Apptainer image becomes legacy, after a few `palace-solver`
  releases.

## 7. History of this document (2026-12-04)

The first version planned an own build: a relocatable tarball from a Spack build on Rocky 9,
in a new repository `palace-runtime`, with a fetcher script. Two reviews changed it. A
critical review found that `DT_RUNPATH` loses to `LD_LIBRARY_PATH`, that two build recipes
for one solver double the testing, that a fetcher taken from `main` goes stale, that gds2palace
had no version floor for Palace, that `nproc` is a bad default core count on login nodes, and
that home directories can be `noexec` or quota-limited. A review by an RFIC designer new to
the workflow showed that a user could not tell what to type. Part I, the laptop-and-server
split and the real test at the end come from that review.

The third version follows the discovery of `palace-solver` while comparing the Palace CI
build of EMStudio. The wheel does what the own build was meant to do, with a lower glibc
requirement. The measurements in Part IV confirmed it on Linux and ruled it out on Windows.
The own build is now insurance, not a plan. The maintainer then decided three things: the
newest Palace is always the default, the version floor is only the specifier of the
dependency extra, and the cluster case is a less common item kept apart from the typical case.

---

# Part IV: measurements (2026-12-04)

## 8.1 Linux: `palace-solver` 0.19.0 against the `palace_0190` Apptainer image

Workstation: AMD Ryzen 9, 32 logical cores, Ubuntu 25.10 with glibc 2.43. Both builds are
Palace v0.19.0. The models were generated once with gds2palace 0.13.1 and `no_gui`. The same
`config.json` and `.msh` were then run with each build, with 16 MPI ranks, one run after the
other. The commands were `apptainer exec palace_0190_x86_64_v3.sif palace -np 16 config.json`
and `palace --np 16 config.json` from the venv of the wheel.

| Model | Build | Wall time | Palace total | Peak RAM (Palace report) | GMRES iterations | Not converged |
|---|---|---|---|---|---|---|
| `palace_line_viaport`, 738 218 DOF, 42 frequencies | Apptainer image | 63 s | 62.2 s | 9.9 GB | 187 in 9 solves | 0 |
| | `palace-solver` wheel | 66 s | 65.9 s | 9.7 GB | 187 in 9 solves | 0 |
| `palace_L2n0`, 246 222 DOF, 102 frequencies | Apptainer image | 36 s | 34.5 s | 4.5 GB | 371 in 13 solves | 0 |
| | `palace-solver` wheel | 39 s | 38.6 s | 4.3 GB | 371 in 13 solves | 0 |

The S-parameters in `port-S.csv` were compared over all entries and all frequencies. The
largest difference between the two builds is 2.5e-7 for the line, in a phase in degrees, and
5.2e-7 for the inductor. The degrees of freedom and the iteration counts are identical. This
is the same solver, down to numerical noise. The run time is 5 to 10 percent longer with the
wheel.

Portability checks of the wheel on the same day:

- **CPU dispatch.** `LD_DEBUG=libs` shows that glibc loads the `glibc-hwcaps/x86-64-v3`
  variants of libpalace, MFEM, hypre and libCEED on this host.
- **glibc requirement.** The `palace-real` binary of the wheel, with its included `mpiexec`,
  ran the `rings` example of Palace with 2 ranks inside a `rockylinux:8` container with glibc
  2.28 and inside an `ubuntu:22.04` container with glibc 2.35. Each run took 27 s. Both
  minimal images lack `libatomic.so.1`. With a `libatomic` supplied on `LD_LIBRARY_PATH`, the
  runs completed. Both the host's `libatomic` and the one from our Spack image worked. Each
  needs only GLIBC 2.14.
- **`LD_LIBRARY_PATH` shadowing.** A directory of bogus libraries was put on
  `LD_LIBRARY_PATH`. It contained files named `libmpi.so.12` and `libopenblas.so.0`, and
  bogus copies under the wheel's own hashed names `libmpi-0a04396a.so.12.5.2`,
  `libopenblasp-r0-0e52a401.3.34.so` and `libHYPRE-d708c02f.so.3.2.0`. `palace --np 2` on
  `rings` still completed, and `LD_DEBUG` shows that the included files were loaded.
  `DT_RPATH` wins.

## 8.2 Windows: `palace-solver` 0.19.0 `win_amd64`

This test was done in a second session on a Windows 11 laptop with 16 logical CPUs, in a
Python 3.13 venv, with `pip install palace_solver-0.19.0-py3-none-win_amd64.whl`.

- `palace --help` works. No MS-MPI installation was needed. The wheel brings `mpiexec.exe`,
  `smpd.exe` and `msmpi.dll`, and sets `MSMPI_LOCAL_ONLY`. There was no firewall dialog and
  no antivirus delay. The path had no spaces.
- `workflow/palace_line_viaport.py` was generated with the installed gds2palace. Then
  `palace.exe --np 8 config.json` ran in a copy of the `_data` folder. The banner showed
  v0.19.0, 8 ranks and the libCEED backend `/cpu/self/xsmm/blocked`. The mesh was read and
  partitioned, 106 808 elements and 23 923 vertices. Then rank 2 exited with `0xc00000fd`,
  which is `STATUS_STACK_OVERFLOW`, and MS-MPI terminated the other ranks. No frequency was
  solved. `output/` holds only `config_resolved.json` and `palace.json`.
- Afterwards `smpd.exe` kept running from the venv and locked it until it was killed by hand.
- Not tried, because the investigation was stopped there: 1 and 4 ranks, and a libCEED
  backend without xsmm. The 1 MB default thread stack of Windows, against 8 MB on Linux, is a
  plausible cause, but not a proven one.

## 8.3 Linux: setupEM's RAM poll, RAM-limit kill and Stop button with `palace-solver`

Tested on the same workstation with the line model and 16 ranks, started through `run_sim`
with a `run_palace` that calls the `palace` command of the wheel. setupEM itself was not
clicked. Its three mechanisms were reproduced from the source: the RAM poll is
`ps -eo rss,args` filtered for `palace-x86_64`, the RAM-limit kill is
`pkill -f palace-x86_64`, and the Stop button is `QProcess.terminate()`, two seconds,
`QProcess.kill()` on the `run_sim` shell. The Stop button was run with a real `QProcess`
whose stdout is piped, as in setupEM.

| Mechanism | With `palace-solver` | With the Apptainer image, as control |
|---|---|---|
| RAM poll | 0.00 GB, while 16 `palace-real` processes used 7.8 GB | works |
| RAM-limit kill | matches no process. The run continued and wrote its results. | works |
| Stop button | all 18 processes gone after 3 s, no results written | all 20 processes gone after 8 s, no results written |

The Stop button works although it only signals the shell. setupEM holds the output pipe of
the run. When the shell exits and the pipe closes, the MPI launcher gets a write error and
ends its ranks. An emulation with the output redirected to a file instead of a pipe left all
ranks running for both builds. That emulation does not describe setupEM and was discarded.

## 9. Sources

- Palace repository, releases, workflows: <https://github.com/awslabs/palace>, issue #60,
  PRs #698 and #714, `.github/workflows/publish-containers.yml`
- Palace installation docs: <https://awslabs.github.io/palace/stable/install/>
- `palace-solver`: <https://github.com/benvial/palace-solver>, <https://pypi.org/project/palace-solver>,
  `README.md`, `docs/mpi.md`, `wheelbuild/superbuild.py` for the feature flags,
  `palace_solver/_launcher.py` for the rendezvous check, `.github/workflows/palace-release.yml`
- `palace-docker`, the image EMStudio repackages: <https://github.com/benvial/palace-docker>
- EMStudio workflows: <https://github.com/IHP-GmbH/EMStudio>,
  `.github/workflows/publish-palace-ci-bin.yml`, `.github/workflows/palace-e2e-nightly.yml`,
  `tools/package_palace_ci_bin.sh`, release `palace-bin-v0.16.0`
- gsim: <https://github.com/gdsfactory/gsim>, `src/gsim/palace/runtime.py`.
  PalaceToolkit: <https://github.com/EpsilonForge/PalaceToolkit>, release `palace-cpu-v0.18.0`
- Apptainer: <https://apptainer.org/docs/admin/main/installation.html>,
  <https://apptainer.org/docs/admin/1.5/user_namespace.html>,
  <https://anaconda.org/conda-forge/apptainer>
- manylinux policy, the library whitelist with `libatomic.so.1`:
  <https://github.com/pypa/auditwheel/blob/main/src/auditwheel/policy/manylinux-policy.json>
- `ld.so(8)`: the search order is `DT_RPATH` (unless `DT_RUNPATH` is present), then
  `LD_LIBRARY_PATH`, then `DT_RUNPATH`
- Local inspection and runs on 2026-12-04: `objdump`, `readelf` and `LD_DEBUG` on the
  unpacked wheels of palace-solver 0.19.0, PalaceToolkit 0.18.0 and EMStudio palace-bin
  0.16.0, and on `palace_0200_x86_64_v3.sif`. The four comparison runs with their
  `palace.log` and `output/*/palace.json`.
