#!/usr/bin/env bash
#
# install_gds2palace.sh - one-shot Linux setup for the gds2palace/setupEM/
# AWS Palace workflow, for users with little or no Python experience.
#
# What this does:
#   1. Creates a Python venv (default: ~/venv/palace) and installs setupEM
#      there, which pulls in gds2palace, gds_prepare_for_EM, and every other
#      Python dependency (including scikit-rf, needed by combine_snp below) -
#      one venv holds everything, since Palace runs on this same machine.
#   2. Adds that venv's bin/ to PATH via ~/.profile (and ~/.tcshrc or ~/.cshrc
#      when the login shell is tcsh or csh), so setupEM/run_palace/
#      combine_snp are typeable directly in any new terminal - no manual
#      "source .../activate" needed.
#   3. Installs the AWS Palace FEM solver itself: by default as a prebuilt
#      Apptainer container image; without sudo, or when Apptainer cannot be
#      installed or is declined, as the pip package palace-solver instead
#      (--palace pip|apptainer chooses on purpose). --skip-palace skips it.
#      Without python3-venv and without sudo, the Python environment is made
#      with uv, installed into ~/.local/bin, so no sudo is needed anywhere.
#   4. Downloads the helper script palace_summary.py
#      from the gds2palace repo and generates ready-to-use wrapper scripts
#      (run_palace, combine_snp) with the correct, literal paths for THIS
#      machine already filled in - no manual template editing required.
#   5. Prints a short verification report and "what to type next".
#
# Usage:
#   curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh
#   bash install_gds2palace.sh [options]
#   # or in one line, without questions (all defaults, as with --yes):
#   curl -fsSL https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh | bash -s -- [options]
#
# Run in a terminal with NO options at all for an interactive wizard instead (asks for the
# venv location, whether to add KLayout integration, and whether to set up
# Palace now, with defaults shown in brackets - just press Enter to accept).
# Any option at all (even just --yes) skips the wizard and uses the fully
# automatic, script-friendly behavior below instead.
#
# Options:
#   --venv-dir PATH     Where to create the Python venv (default: ~/venv/palace)
#   --palace pip|apptainer  How to install Palace: the Apptainer container
#                        (default) or the pip package palace-solver (the
#                        fallback without sudo)
#   --palace-version X   Palace container tag to pull (default: 0200)
#   --np N               Default core count baked into run_palace (default:
#                        number of real CPU cores, no upper limit)
#   --skip-palace        Only set up the Python side (venv, setupEM,
#                        gds2palace); skip installing the Palace solver itself
#   --with-klayout       Also download the KLayout integration helper script
#   --yes                Non-interactive: never prompt, accept all defaults
#                        (automatic when the script is piped, e.g. curl | bash)
#   -h, --help            Show this help and exit
#
# Safe to re-run: every step below is idempotent (skips work that is already
# done) so you can re-run this after a partial failure, or to pick up updates.
#
# Linux only - no macOS support (Apptainer containers don't run natively on
# macOS; see doc/building-palace-spack.md if you need a from-source build
# there instead). Works the same whether run on native Linux or inside WSL2.

set -euo pipefail

# The whole script is one block: bash reads all of it before running any of it. Piped through
# curl | bash, the script comes in on stdin, and a command that reads stdin would otherwise take
# the script's own next lines as its input.
{

# ---------------------------------------------------------------------------
# Defaults / option parsing
# ---------------------------------------------------------------------------

VENV_DIR="${HOME}/venv/palace"
PALACE_VERSION="0200"
PALACE_ROUTE="apptainer"   # or "pip": Palace from the PyPI package palace-solver
RUN_NP=""
NP_GIVEN=0
SKIP_PALACE=0
WITH_KLAYOUT=0
ASSUME_YES=0

GDS2PALACE_REPO_RAW="https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main"
SETUPEM_REPO_RAW="https://raw.githubusercontent.com/VolkerMuehlhaus/setupEM/main"

usage() {
  # A literal heredoc rather than reading "$0" via sed: when this script is
  # invoked as `curl -fsSL ... | bash -s -- --help` (the documented usage
  # above), $0 is "bash", not this file's path, so reading "$0" silently
  # finds nothing and --help prints no output at all.
  cat <<'EOF'
install_gds2palace.sh - one-shot Linux setup for the gds2palace/setupEM/
AWS Palace workflow, for users with little or no Python experience.

What this does:
  1. Creates a Python venv (default: ~/venv/palace) and installs setupEM
     there, which pulls in gds2palace, gds_prepare_for_EM, and every other
     Python dependency (including scikit-rf, needed by combine_snp below) -
     one venv holds everything, since Palace runs on this same machine.
  2. Adds that venv's bin/ to PATH via ~/.profile (and ~/.tcshrc or ~/.cshrc
     when the login shell is tcsh or csh), so setupEM/run_palace/
     combine_snp are typeable directly in any new terminal - no manual
     "source .../activate" needed.
  3. Installs the AWS Palace FEM solver itself: by default as a prebuilt
     Apptainer container image; without sudo, or when Apptainer cannot be
     installed or is declined, as the pip package palace-solver instead
     (--palace pip|apptainer chooses on purpose). --skip-palace skips it.
     Without python3-venv and without sudo, the Python environment is made
     with uv, installed into ~/.local/bin, so no sudo is needed anywhere.
  4. Downloads the helper script palace_summary.py
     from the gds2palace repo and generates ready-to-use wrapper scripts
     (run_palace, combine_snp) with the correct, literal paths for THIS
     machine already filled in - no manual template editing required.
  5. Prints a short verification report and "what to type next".

Usage:
  curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh
  bash install_gds2palace.sh [options]
  # or in one line, without questions (all defaults, as with --yes):
  curl -fsSL https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main/scripts/install_linux/install_gds2palace.sh | bash -s -- [options]

Run in a terminal with NO options at all for an interactive wizard instead (asks for the
venv location, whether to add KLayout integration, and whether to set up
Palace now, with defaults shown in brackets - just press Enter to accept).
Any option at all (even just --yes) skips the wizard and uses the fully
automatic, script-friendly behavior below instead.

Options:
  --venv-dir PATH     Where to create the Python venv (default: ~/venv/palace)
  --palace pip|apptainer  How to install Palace: the Apptainer container
                       (default) or the pip package palace-solver, the fallback
                       taken without sudo, when Apptainer cannot be installed,
                       or when its installation is declined
  --palace-version X   Palace container tag to pull (default: 0200)
  --np N               Default core count baked into run_palace (default:
                       number of real CPU cores, no upper limit; the pip
                       route caps the default at 16)
  --skip-palace        Only set up the Python side (venv, setupEM,
                       gds2palace); skip installing the Palace solver itself
  --with-klayout       Also download the KLayout integration helper script
  --yes                Non-interactive: never prompt, accept all defaults
                       (automatic when the script is piped, e.g. curl | bash)
  -h, --help            Show this help and exit

Safe to re-run: every step below is idempotent (skips work that is already
done) so you can re-run this after a partial failure, or to pick up updates.

Linux only - no macOS support (Apptainer containers don't run natively on
macOS; see doc/building-palace-spack.md if you need a from-source build
there instead). Works the same whether run on native Linux or inside WSL2.
EOF
}

# No options at all (e.g. just double-clicked, or `bash install_gds2palace.sh`
# with nothing after it) drops into an interactive wizard for the handful of
# settings worth asking about; any option at all (even just --yes) keeps the
# fully-automatic, script-friendly behavior with no prompts - checked here,
# before the option-parsing loop below consumes "$@".
NO_ARGS=0
[ $# -eq 0 ] && NO_ARGS=1

while [ $# -gt 0 ]; do
  case "$1" in
    --venv-dir) VENV_DIR="$2"; shift 2 ;;
    --palace-version) PALACE_VERSION="$2"; shift 2 ;;
    --palace)
      case "$2" in
        pip|apptainer) PALACE_ROUTE="$2" ;;
        *) echo "--palace takes pip or apptainer, not '$2'" >&2; exit 1 ;;
      esac
      shift 2 ;;
    --np) RUN_NP="$2"; NP_GIVEN=1; shift 2 ;;
    --skip-palace) SKIP_PALACE=1; shift ;;
    --with-klayout) WITH_KLAYOUT=1; shift ;;
    --yes) ASSUME_YES=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

C_BOLD="\033[1m"; C_GREEN="\033[32m"; C_YELLOW="\033[33m"; C_RED="\033[31m"; C_RESET="\033[0m"

step()  { printf "\n${C_BOLD}==> %s${C_RESET}\n" "$*"; }
info()  { printf "    %s\n" "$*"; }
ok()    { printf "    ${C_GREEN}OK:${C_RESET} %s\n" "$*"; }
warn()  { printf "    ${C_YELLOW}WARN:${C_RESET} %s\n" "$*"; }
fail()  { printf "    ${C_RED}ERROR:${C_RESET} %s\n" "$*" >&2; exit 1; }

confirm() {
  # confirm "question" - returns 0 (yes) unless the user explicitly says no.
  # Always yes in --yes mode.
  [ "$ASSUME_YES" = 1 ] && return 0
  local reply
  read -r -p "    $1 [Y/n] " reply || true
  case "$reply" in
    [nN]|[nN][oO]) return 1 ;;
    *) return 0 ;;
  esac
}

require_sudo() {
  # Validates (and caches) sudo credentials ONCE, so the "sudo apt-get ..."
  # calls that follow in the same step don't each prompt for a password
  # separately. Returns 1 with a clear, specific message if this account has
  # no sudo access at all - instead of silently retrying apt-get two or three
  # times in a row, each one prompting again and failing the same way, then
  # ending on a generic "install it manually" message that's actually
  # useless advice when the real problem is "this account can't install
  # anything, with or without a manual command".
  [ "$(id -u)" = "0" ] && return 0
  if ! command -v sudo >/dev/null 2>&1; then
    warn "No sudo found, and this isn't running as root. Ask whoever administers this system to install the needed packages."
    return 1
  fi
  if [ -t 0 ]; then
    # Real terminal attached: let sudo prompt normally (once, then cached
    # for this step's remaining sudo calls). Fails fast with sudo's own
    # "not in sudoers" message if this account has no rights at all - no
    # hang risk, since sudo can actually show/read a real prompt here.
    if ! sudo -v; then
      warn "This account doesn't have sudo access, so packages can't be installed automatically. Ask your system administrator to install them, or re-run this script from an account that has sudo access."
      return 1
    fi
  else
    # No terminal (e.g. piped through curl | bash): sudo -v here can HANG
    # indefinitely instead of failing, on systems where it still tries some
    # other prompt mechanism despite stdin not being a TTY (confirmed by
    # testing). "-n" makes sudo never attempt to prompt at all, so this only
    # succeeds if credentials are already cached or passwordless sudo is
    # configured - failing immediately otherwise, rather than risking a
    # silent, indefinite hang waiting for input that can never arrive.
    if ! sudo -n -v 2>/dev/null; then
      warn "No terminal available to prompt for a sudo password (this looks like a piped/non-interactive run), and no cached sudo credentials were found. Run 'sudo -v' yourself first, or run this script interactively instead."
      return 1
    fi
  fi
  return 0
}

switch_to_pip() {
  # Called where today's Apptainer route would stop. Explains why and continues with palace-solver.
  PALACE_ROUTE="pip"
  warn "$1"
  info "Installing Palace as a pip package (palace-solver) instead. It needs no sudo and no Apptainer."
}

have_sudo() {
  # True when this account can get root: running as root, or sudo works without a prompt or with one.
  [ "$(id -u)" = "0" ] && return 0
  command -v sudo >/dev/null 2>&1 || return 1
  if [ -t 0 ]; then sudo -v 2>/dev/null; else sudo -n -v 2>/dev/null; fi
}

fetch() {
  # fetch URL FILE: download with curl or wget, whichever exists. Returns 1 when neither exists.
  if command -v curl >/dev/null 2>&1; then curl -fsSL -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then wget -q -O "$2" "$1"
  else return 1; fi
}

install_uv() {
  # uv, installed into ~/.local/bin without root. It brings its own Python for the venv.
  UV="$HOME/.local/bin/uv"
  if [ -x "$UV" ]; then ok "uv found: $($UV --version)"; return 0; fi
  step "Installing uv into ~/.local/bin (a Python installer that needs no sudo)"
  UV_SCRIPT="$(mktemp)"
  fetch https://astral.sh/uv/install.sh "$UV_SCRIPT" || fail "Neither curl nor wget is installed, so uv cannot be
    downloaded (https://astral.sh/uv). Ask an administrator for curl, or for python3-venv with Python 3.10 or
    newer, then re-run this script."
  env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$UV_SCRIPT" \
    || fail "The uv installer failed. See https://docs.astral.sh/uv/getting-started/installation/ and re-run."
  rm -f "$UV_SCRIPT"
  [ -x "$UV" ] || fail "uv was not installed to $UV."
  ok "uv installed: $($UV --version)"
}

interactive_wizard() {
  step "No options given - interactive setup. Press Enter to accept each default shown in brackets."
  echo

  local reply
  read -r -p "Python venv location [$VENV_DIR]: " reply
  [ -n "$reply" ] && VENV_DIR="$reply"

  read -r -p "Also install the KLayout integration script? [y/N]: " reply
  case "$reply" in [yY]*) WITH_KLAYOUT=1 ;; esac

  read -r -p "Set up AWS Palace now too? [Y/n]: " reply
  case "$reply" in
    [nN]*)
      SKIP_PALACE=1
      ;;
    *)
      read -r -p "Palace container version [$PALACE_VERSION]: " reply
      [ -n "$reply" ] && PALACE_VERSION="$reply"
      read -r -p "Cores for run_palace, blank = auto [auto]: " reply
      [ -n "$reply" ] && { RUN_NP="$reply"; NP_GIVEN=1; }
      ;;
  esac
  echo
}

if [ ! -t 0 ]; then
  # No terminal (piped through curl | bash, or started by another program): nobody can answer, and a
  # question would read the pipe instead. Use the defaults, as with --yes.
  NO_ARGS=0
  ASSUME_YES=1
  info "No terminal for questions (e.g. piped through curl | bash): using the defaults, as with --yes."
fi
[ "$NO_ARGS" = 1 ] && interactive_wizard

# ---------------------------------------------------------------------------
# Step 0: platform check
# ---------------------------------------------------------------------------

step "Checking your platform"

UNAME_S="$(uname -s)"
IS_WSL=0

case "$UNAME_S" in
  Linux)
    if grep -qi microsoft /proc/version 2>/dev/null || [ -n "${WSL_DISTRO_NAME:-}" ]; then
      IS_WSL=1
    fi
    ;;
  Darwin)
    fail "This script does not support macOS (Apptainer containers don't run
    natively on macOS). See doc/building-palace-spack.md for a from-source
    build there instead."
    ;;
  *)
    fail "Unsupported platform: $UNAME_S. This script is Linux-only (native
    or WSL2)."
    ;;
esac

if [ "$IS_WSL" = 1 ]; then
  ok "Linux under WSL2 (distro: ${WSL_DISTRO_NAME:-unknown})"
else
  ok "Native Linux ($(uname -m))"
fi

# Real cores, not threads: nproc counts a core with hyper-threading twice, and the MPI in the
# Palace container refuses to start more processes than there are real cores.
real_cores() {
  local cores threads
  threads="$(nproc 2>/dev/null || echo 4)"
  cores="$(lscpu -p=CORE,SOCKET 2>/dev/null | grep -v '^#' | sort -u | wc -l || true)"
  if [ "${cores:-0}" -ge 1 ] && [ "$cores" -lt "$threads" ]; then echo "$cores"; else echo "$threads"; fi
}

if [ -z "$RUN_NP" ]; then
  RUN_NP="$(real_cores)"
fi

info "venv directory:    $VENV_DIR"
info "Palace route:      $PALACE_ROUTE (container $PALACE_VERSION, or the pip package palace-solver)"
info "run_palace cores:  $RUN_NP  (override with --venv-dir / --palace / --palace-version / --np)"

# ---------------------------------------------------------------------------
# Step 1: system prerequisites (Python venv module, Qt runtime libs)
# ---------------------------------------------------------------------------

step "Checking system prerequisites"

USE_UV=0
UV=""
if command -v python3 >/dev/null 2>&1 && python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
  ok "python3 found: $(python3 --version)"
elif command -v python3 >/dev/null 2>&1; then
  warn "python3 found, but $(python3 --version) is older than 3.10, which the Palace pip package needs."
  info "Python 3.12 comes from uv instead (installed into your home folder)."
  install_uv
  USE_UV=1
else
  warn "python3 not found. Without sudo, Python comes from uv instead (installed into your home folder)."
  install_uv
  USE_UV=1
fi

if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1 && have_sudo; then
    step "Installing curl (used to download helper scripts)"
    sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
    sudo apt-get install -y curl || warn "Could not install curl with apt-get."
  fi
fi
if command -v curl >/dev/null 2>&1; then
  ok "curl found: $(curl --version | head -1)"
elif command -v wget >/dev/null 2>&1; then
  ok "wget found (used instead of curl)"
else
  warn "Neither curl nor wget is installed: the optional helper downloads (run_palace_remote template, KLayout
    script) are skipped. Everything else comes through pip."
fi

if [ "$USE_UV" = 0 ] && ! python3 -c "import venv, ensurepip" >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1 && have_sudo; then
    step "Installing python3-venv (needed to create the venv)"
    sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
    sudo apt-get install -y python3-venv || warn "Could not install python3-venv with apt-get."
  fi
  if ! python3 -c "import venv, ensurepip" >/dev/null 2>&1; then
    warn "Python's venv module (python3-venv) is missing and cannot be installed without sudo."
    info "The Python environment is made with uv instead, which brings its own Python."
    install_uv
    USE_UV=1
  fi
fi
[ "$USE_UV" = 1 ] || ok "python3 'venv' module available"

if [ "$USE_UV" = 0 ] && command -v apt-get >/dev/null 2>&1; then
  # On Debian/Ubuntu, "import venv" above can succeed even when ensurepip's
  # bundled pip wheels are missing - those live in a SEPARATE, Python-version
  # -specific package (e.g. python3.12-venv) that the generic python3-venv
  # doesn't always pull in. Confirmed by testing: venv creation itself then
  # fails with "ensurepip is not available", naming exactly this package -
  # so ensure it's present upfront instead of waiting to hit that failure
  # deep inside install_windows/install_palace_wsl.sh (this Linux-native
  # installer has its own separate copy of the same detection logic).
  # Best-effort/non-fatal: some distros don't split it out this way at
  # all, so a missing/failed package name
  # here isn't treated as fatal on its own - the actual venv creation below
  # is still the real arbiter of success.
  PYVER="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
  PYVENV_PKG="python${PYVER}-venv"
  if ! dpkg -s "$PYVENV_PKG" >/dev/null 2>&1; then
    step "Installing $PYVENV_PKG (the version-specific package ensurepip needs)"
    if require_sudo; then
      sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
      sudo apt-get install -y "$PYVENV_PKG" 2>/dev/null || warn "Could not install $PYVENV_PKG automatically (it may not exist as a separate package on this distro, or apt failed) - if venv creation fails below with an 'ensurepip is not available' error, run: sudo apt-get update && sudo apt-get install -y $PYVENV_PKG"
    else
      warn "Skipping $PYVENV_PKG install (no sudo access) - if venv creation fails below with an 'ensurepip is not available' error, ask an administrator to run: sudo apt-get update && sudo apt-get install -y $PYVENV_PKG"
    fi
  fi
fi

if command -v apt-get >/dev/null 2>&1; then
  # These are the Qt/XCB runtime libraries setupEM's GUI needs on Linux
  # (see setupEM README, "Missing libraries on installation").
  QT_PKGS="libxcb-cursor0 libxcb-xinerama0 libxcb-xkb1 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-render0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-xfixes0 libxcb-xinput0 libxcb-xv0 libxcb-util1 libxkbcommon-x11-0"
  MISSING_PKGS=""
  for pkg in $QT_PKGS; do
    dpkg -s "$pkg" >/dev/null 2>&1 || MISSING_PKGS="$MISSING_PKGS $pkg"
  done
  if [ -n "$MISSING_PKGS" ]; then
    step "Installing Qt runtime libraries needed by the setupEM GUI"
    info "Missing:$MISSING_PKGS"
    if confirm "Install these now with sudo apt-get?" && require_sudo; then
      sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
      # shellcheck disable=SC2086 # intentionally unquoted: MISSING_PKGS is a
      # space-separated list that must word-split into separate apt-get args
      if sudo apt-get install -y $MISSING_PKGS; then
        ok "Qt runtime libraries installed"
      else
        warn "apt-get install failed. Install these packages manually: sudo apt-get install -y$MISSING_PKGS"
      fi
    else
      warn "Skipped. setupEM's GUI may fail to start until these are installed: sudo apt-get install -y$MISSING_PKGS"
    fi
  else
    ok "Qt runtime libraries already present"
  fi
else
  warn "Not an apt-based system - please make sure the XCB/Qt runtime libraries
    setupEM needs are installed via your distro's package manager if the GUI
    fails to start (see setupEM README, 'Missing libraries on installation')."
fi

# ---------------------------------------------------------------------------
# Step 2: Python venv + setupEM (pulls in gds2palace + scikit-rf automatically)
# ---------------------------------------------------------------------------

step "Setting up the Python environment at $VENV_DIR"

if [ -f "$VENV_DIR/bin/activate" ]; then
  ok "venv already exists, reusing it"
else
  mkdir -p "$(dirname "$VENV_DIR")"
  if [ "$USE_UV" = 1 ]; then
    "$UV" venv --seed --python 3.12 "$VENV_DIR" || fail "uv could not create the venv at $VENV_DIR."
    ok "Created venv with uv's Python 3.12"
  else
    python3 -m venv "$VENV_DIR"
    ok "Created venv"
  fi
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip --quiet

step "Installing setupEM (this also installs gds2palace, gds_prepare_for_EM, scikit-rf, and every other Python dependency)"
pip install --upgrade setupEM --quiet
if [ -n "${GDS2PALACE_WHEEL:-}" ]; then
  # for testing this installer with an unreleased gds2palace: path of a wheel file
  pip install --quiet --force-reinstall --no-deps "$GDS2PALACE_WHEEL"
fi

# gmsh 5 needs a newer C++ runtime (GLIBCXX_3.4.26) than RHEL 8 has, but pip installs it there. gmsh 4 works.
gmsh_too_new() {
  local lib
  for lib in "$VENV_DIR"/lib/libgmsh*.so*; do
    [ -f "$lib" ] && ldd "$lib" 2>&1 | grep "version .* not found" >/dev/null && return 0
  done
  return 1
}
if gmsh_too_new; then
  info "This Linux is too old for the newest gmsh (the mesher). Installing gmsh 4 instead."
  pip install --quiet "gmsh<5" || warn "gmsh 4 could not be installed. Try: $VENV_DIR/bin/python -m pip install \"gmsh<5\""
fi
ok "setupEM installed: $(python -c 'import setupEM; print(getattr(setupEM, "__version__", "unknown"))' 2>/dev/null || echo 'installed')"
ok "gds2palace installed: $(python -c 'import gds2palace; print(getattr(gds2palace, "__version__", "unknown"))' 2>/dev/null || echo 'installed')"

# Can gds2palace mesh and can the setupEM window start here? gmsh needs about ten X11/OpenGL libraries
# from the system even without a window, PySide6's xcb plugin about 25. The check runs ldd on both and
# names the missing packages for the administrator (gds2palace 0.13.2+). It is run as a file, not as
# python -m gds2palace..., because that would import gmsh, which is what may be broken here.
GDS2PALACE_SCRIPTS="$(python -c 'import importlib.util as u, os; s=u.find_spec("gds2palace"); print(os.path.join(list(s.submodule_search_locations)[0], "scripts") if s else "")' 2>/dev/null)"
SYSLIBS_RC=0
if [ -n "$GDS2PALACE_SCRIPTS" ] && [ -f "$GDS2PALACE_SCRIPTS/check_system_libs.py" ]; then
  set +e
  python "$GDS2PALACE_SCRIPTS/check_system_libs.py"
  SYSLIBS_RC=$?
  set -e
  if [ "$SYSLIBS_RC" = 3 ]; then
    warn "gds2palace cannot generate models on this machine until the problem with the mesher above is solved."
  fi
fi

# ---------------------------------------------------------------------------
# Step 3: put $VENV_DIR/bin on PATH for LOGIN shells
# ---------------------------------------------------------------------------

step "Adding $VENV_DIR/bin to PATH in ~/.profile"

PROFILE_LINE="export PATH=\"$VENV_DIR/bin:\$PATH\""
if grep -qF "$VENV_DIR/bin" "$HOME/.profile" 2>/dev/null; then
  ok "~/.profile already updated"
else
  echo "$PROFILE_LINE" >> "$HOME/.profile"
  ok "Added to ~/.profile (new terminals/logins pick this up automatically)"
fi

# tcsh and csh (the login shell on many RHEL servers, where csh is tcsh) never read ~/.profile: they read
# ~/.cshrc, and tcsh reads ~/.tcshrc instead when it exists. They read it in every shell, also for commands run over ssh.
CSH_RC=""
case "$(basename "${SHELL:-}")" in
  tcsh|csh) if [ -f "$HOME/.tcshrc" ]; then CSH_RC="$HOME/.tcshrc"; else CSH_RC="$HOME/.cshrc"; fi ;;
esac
if [ -n "$CSH_RC" ]; then
  step "Your login shell is $(basename "$SHELL"): adding $VENV_DIR/bin to PATH in ${CSH_RC/#$HOME/\~}"
  if grep -qF "$VENV_DIR/bin" "$CSH_RC" 2>/dev/null; then
    ok "${CSH_RC/#$HOME/\~} already updated"
  else
    echo "setenv PATH \"$VENV_DIR/bin:\${PATH}\"" >> "$CSH_RC"
    ok "Added to ${CSH_RC/#$HOME/\~} (new terminals pick this up automatically)"
  fi
fi

if [ "$WITH_KLAYOUT" = 1 ]; then
  step "Downloading KLayout integration script"
  mkdir -p "$HOME/scripts"
  if fetch "$SETUPEM_REPO_RAW/src/scripts/klayout_setupEM.py" "$HOME/scripts/klayout_setupEM.py"; then
    ok "Saved to ~/scripts/klayout_setupEM.py - see the setupEM User's Guide, 'KLayout integration', to wire this into KLayout's Tools menu."
  else
    warn "Could not download klayout_setupEM.py (no curl or wget)."
  fi
fi

# ---------------------------------------------------------------------------
# Step 4: AWS Palace solver itself: Apptainer container (default) or pip package
# ---------------------------------------------------------------------------

PALACE_SIF=""   # absolute path to the .sif container image, set below if installed
PALACE_PIP_OK=0  # 1 when palace-solver was set up and its smoke test passed

if [ "$SKIP_PALACE" = 1 ]; then
  step "Skipping Palace solver installation (--skip-palace)"
  warn "You'll need to install Palace yourself and re-run with --skip-palace
    omitted (or edit $VENV_DIR/bin/run_palace by hand) before you can run
    simulations."
fi

if [ "$SKIP_PALACE" != 1 ] && [ "$PALACE_ROUTE" = apptainer ]; then
  step "Installing AWS Palace via prebuilt Apptainer container (version $PALACE_VERSION)"

  if ! command -v apptainer >/dev/null 2>&1; then
    if ! have_sudo; then
      switch_to_pip "No sudo rights, so Apptainer cannot be installed."
    elif ! command -v apt-get >/dev/null 2>&1; then
      switch_to_pip "Apptainer is not installed and this is not an apt-based system, so this script cannot install it
    (see https://apptainer.org/docs/admin/main/installation.html for your distribution)."
    elif ! confirm "Apptainer is not installed. Install it now via the Apptainer PPA?"; then
      switch_to_pip "Apptainer installation declined."
    else
      if sudo add-apt-repository -y ppa:apptainer/ppa && sudo apt-get update -y && sudo apt-get install -y apptainer; then
        ok "apptainer installed"
      else
        switch_to_pip "Apptainer could not be installed (the PPA or apt-get failed)."
      fi
    fi
  fi
fi

if [ "$SKIP_PALACE" != 1 ] && [ "$PALACE_ROUTE" = apptainer ]; then
  ok "apptainer found: $(apptainer --version)"

  PALACE_SIF="$HOME/palace_${PALACE_VERSION}.sif"
  if [ -f "$PALACE_SIF" ]; then
    ok "Container image already present at $PALACE_SIF, reusing it"
  else
    step "Pulling palace_${PALACE_VERSION} container image (about 310 MB download)"
    apptainer pull "$PALACE_SIF" "oras://ghcr.io/volkermuehlhaus/palace_${PALACE_VERSION}:latest"
    ok "Downloaded to $PALACE_SIF"
  fi

  step "Verifying the Palace container"
  apptainer exec "$PALACE_SIF" palace --version || fail "Palace container did not run correctly."

  # images of other Palace versions from earlier runs: run_palace no longer uses them
  OTHER_SIF=""
  for sif in "$HOME"/palace_[0-9]*.sif; do
    [ -f "$sif" ] && [ "$sif" != "$PALACE_SIF" ] && OTHER_SIF="$OTHER_SIF $sif"
  done
  if [ -n "$OTHER_SIF" ]; then
    info "Other Palace images are still in your home folder:$OTHER_SIF"
    info "run_palace uses $PALACE_SIF from now on. Delete the others if you don't need them (rm <file>)."
  fi
fi

if [ "$SKIP_PALACE" != 1 ] && [ "$PALACE_ROUTE" = pip ]; then
  step "Installing AWS Palace as the pip package palace-solver"
  info "palace-solver (https://github.com/benvial/palace-solver) is Palace with all its libraries and its own
    MPI, installed with pip: no sudo, no Apptainer. One machine, any number of its cores."
  pip install --upgrade --quiet "palace-solver>=0.19" || fail "pip could not install palace-solver. Is there internet
    access? palace-solver has wheels for Linux x86_64 and aarch64 with Python 3.10 or newer."
  # install_palace checks the machine (glibc, libatomic), writes run_palace (and combine_snp if missing) into the
  # venv, and runs the smoke test check_palace through them. Its exit code: 0 ready, 1 test failed, 2 not usable.
  NP_ARG=""
  [ "$NP_GIVEN" = 1 ] && NP_ARG="--np $RUN_NP"
  [ -n "$GDS2PALACE_SCRIPTS" ] && [ -f "$GDS2PALACE_SCRIPTS/install_palace.py" ] || fail "install_palace.py not found in the installed
    gds2palace (needs gds2palace 0.13.2 or newer)."
  set +e
  # run as a file, see the system library check above
  # shellcheck disable=SC2086 # NP_ARG is empty or two words
  python "$GDS2PALACE_SCRIPTS/install_palace.py" --bin-dir "$VENV_DIR/bin" --force --no-libs-check $NP_ARG
  rc=$?
  set -e
  case $rc in
    0) PALACE_PIP_OK=1; ok "Palace (palace-solver) is set up and passed the smoke test" ;;
    1) warn "palace-solver is installed, but the smoke test reported a problem (see above)." ;;
    *) fail "palace-solver cannot be used on this machine (see above). Alternatives: Apptainer, if an
    administrator installs it (then re-run with --palace apptainer), or Palace on another Linux computer
    with run_palace_remote (scripts/README.md)." ;;
  esac
fi

# ---------------------------------------------------------------------------
# Step 5: helper scripts, with real paths already filled in
# ---------------------------------------------------------------------------

step "Installing helper scripts into $VENV_DIR/bin"

if fetch "$GDS2PALACE_REPO_RAW/scripts/palace_summary.py" "$VENV_DIR/bin/palace_summary.py"; then
  chmod +x "$VENV_DIR/bin/palace_summary.py"
  ok "Downloaded palace_summary.py"
else
  info "palace_summary.py not downloaded (no curl or wget); python -m gds2palace.scripts.palace_summary does the same."
fi

if [ "$PALACE_ROUTE" = pip ] && [ -f "$VENV_DIR/bin/combine_snp" ]; then
  ok "combine_snp written by install_palace"
else
cat > "$VENV_DIR/bin/combine_snp" <<EOF
#!/bin/sh
# Auto-generated by install_gds2palace.sh - converts Palace S-parameter
# output to Touchstone SnP format. A model written by gds2palace 0.10.0 or
# later carries its own combine_extend_snp.py (the version matching the
# model); it is used when present. Older models use the one of the
# gds2palace installed in this venv, so it is updated with gds2palace.
if [ -f ./combine_extend_snp.py ]; then
  exec "$VENV_DIR/bin/python" ./combine_extend_snp.py "\$@"
fi
exec "$VENV_DIR/bin/python" -m gds2palace.scripts.combine_extend_snp "\$@"
EOF
chmod +x "$VENV_DIR/bin/combine_snp"
ok "Generated combine_snp"
fi

if [ "$SKIP_PALACE" != 1 ] && [ -n "$PALACE_SIF" ]; then
  cat > "$VENV_DIR/bin/run_palace" <<EOF
#!/bin/bash
# Auto-generated by install_gds2palace.sh
# Runs Palace from the Apptainer container image at $PALACE_SIF
# Core count: PALACE_NP, else the job scheduler's allocation, else ${RUN_NP}.
# For one run with 8 cores: PALACE_NP=8 ./run_sim (bash), env PALACE_NP=8 ./run_sim (any shell).
np="\${PALACE_NP:-\${SLURM_CPUS_PER_TASK:-\${SLURM_CPUS_ON_NODE:-${RUN_NP}}}}"
apptainer -q exec "$PALACE_SIF" palace -np "\$np" "\$1"
EOF
  chmod +x "$VENV_DIR/bin/run_palace"
  ok "Generated run_palace (using $RUN_NP cores by default)"
fi

# Also fetch the remote-simulation template for users who want to send jobs
# to a separate simulation server - left unconfigured (needs a real
# USERNAME/SERVER/TARGETDIR), since that's specific to each user's setup.
fetch "$GDS2PALACE_REPO_RAW/scripts/run_palace_remote" "$VENV_DIR/bin/run_palace_remote.template" 2>/dev/null || true
if [ -f "$VENV_DIR/bin/run_palace_remote.template" ]; then
  info "Also saved run_palace_remote.template - edit USERNAME/SERVER/TARGETDIR
    and rename to 'run_palace' if you want to simulate on a remote machine
    instead of locally."
fi

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------

step "Setup complete"

if [ -n "$CSH_RC" ]; then
  info "Everything below \$VENV_DIR/bin is already on your PATH in any NEW terminal (${CSH_RC/#$HOME/\~})."
  ACTIVATE="$VENV_DIR/bin/activate.csh"
else
  info "Everything below \$VENV_DIR/bin is already on your PATH in any NEW terminal (~/.profile)."
  ACTIVATE="$VENV_DIR/bin/activate"
fi
echo
echo "  To start working right now in THIS terminal, run:"
echo
echo "      source $ACTIVATE"
echo "      setupEM"
echo
if [ "$SKIP_PALACE" = 1 ]; then
  warn "Palace solver install was skipped - simulations won't run until that's set up."
fi
echo "  What was installed:"
echo "    - setupEM + gds2palace (Python GUI and workflow)              -> $VENV_DIR"
[ -n "$PALACE_SIF" ] && echo "    - AWS Palace (container)                                       -> $PALACE_SIF"
if [ "$PALACE_ROUTE" = pip ] && [ "$SKIP_PALACE" != 1 ]; then
  echo "    - AWS Palace (pip package palace-solver, one machine only)     -> $VENV_DIR"
  echo "      To switch to the Apptainer container later: ask an administrator to install Apptainer, then"
  echo "      re-run this script with --palace apptainer."
fi
echo "    - run_palace / combine_snp (already pointing at the above)    -> $VENV_DIR/bin"
echo
echo "  Re-run this script any time - it will skip anything already done."

}
