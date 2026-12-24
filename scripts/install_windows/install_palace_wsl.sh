#!/usr/bin/env bash
#
# install_palace_wsl.sh - installs ONLY the AWS Palace solver, the small
# Touchstone-conversion venv, and the run_palace/combine_snp helper scripts,
# inside a WSL2 Linux distro.
#
# This is the WSL-side half of the gds2palace/setupEM Windows workflow. It is
# normally invoked automatically by install_gds2palace.bat (via
# `wsl.exe -- bash -lc "bash '<path>' <args>"`), NOT run by hand. setupEM and
# gds2palace themselves are installed Windows-native by that .bat, not here -
# this script only sets up the pieces that must be Linux (Palace itself) or
# that setupEM's Windows->WSL hand-off expects to find on the WSL login
# shell's PATH (run_palace, combine_snp).
#
# It can also be run directly inside an already-open WSL/Linux terminal if
# you want to (re)install just the Palace side, e.g.:
#   bash install_palace_wsl.sh --yes
#
# Safe to re-run: every step below is idempotent (skips work that is already
# done).

set -euo pipefail

# ---------------------------------------------------------------------------
# Defaults / option parsing
# ---------------------------------------------------------------------------

VENV_DIR="${HOME}/venv/palace"
PALACE_VERSION="0200"
RUN_NP=""
ASSUME_YES=0

GDS2PALACE_REPO_RAW="https://raw.githubusercontent.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/main"

usage() {
  cat <<'EOF'
install_palace_wsl.sh - installs AWS Palace (Apptainer container), a small
Touchstone-conversion venv, and the run_palace/combine_snp helper scripts
inside WSL2/Linux.

Usage:
  bash install_palace_wsl.sh [options]

Options:
  --venv-dir PATH       Where to create the helper Python venv
                         (default: ~/venv/palace)
  --palace-version X    Palace container tag to pull (default: 0200)
  --np N                Default core count baked into run_palace
                         (default: number of real CPU cores)
  --yes                 Non-interactive: never prompt, accept all defaults
  -h, --help             Show this help and exit
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --venv-dir) VENV_DIR="$2"; shift 2 ;;
    --palace-version) PALACE_VERSION="$2"; shift 2 ;;
    --np) RUN_NP="$2"; shift 2 ;;
    --yes) ASSUME_YES=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

step()  { printf "\n==> %s\n" "$*"; }
info()  { printf "    %s\n" "$*"; }
ok()    { printf "    OK: %s\n" "$*"; }
warn()  { printf "    WARN: %s\n" "$*"; }
fail()  { printf "    ERROR: %s\n" "$*" >&2; exit 1; }

confirm() {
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

# ---------------------------------------------------------------------------
# Step 0: sanity check - this must run inside a real Linux/WSL shell
# ---------------------------------------------------------------------------

step "Checking environment"

[ "$(uname -s)" = "Linux" ] || fail "This script must run inside WSL/Linux, not on Windows directly."
if grep -qi microsoft /proc/version 2>/dev/null || [ -n "${WSL_DISTRO_NAME:-}" ]; then
  ok "Running inside WSL2 (distro: ${WSL_DISTRO_NAME:-unknown})"
else
  ok "Running on native Linux ($(uname -m))"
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
info "helper venv directory: $VENV_DIR"
info "Palace container tag:  $PALACE_VERSION"
info "run_palace cores:      $RUN_NP  (override with --venv-dir / --palace-version / --np)"

# ---------------------------------------------------------------------------
# Step 1: system prerequisites (python3 + venv module)
# ---------------------------------------------------------------------------

step "Checking system prerequisites"

command -v python3 >/dev/null 2>&1 || fail "python3 not found. Install it first (e.g. 'sudo apt install python3 python3-venv'), then re-run."
ok "python3 found: $(python3 --version)"

if ! command -v curl >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    step "Installing curl (needed to download helper scripts)"
    require_sudo || fail "Install curl yourself (as an account with sudo/root access): sudo apt-get update && sudo apt-get install -y curl - then re-run this script."
    sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
    sudo apt-get install -y curl || fail "Could not install curl automatically. Install it manually: sudo apt-get install -y curl - then re-run this script."
  else
    fail "curl not found and could not be auto-installed on this system (no apt-get found). Install it manually with your distro's package manager (it's needed to download helper scripts later in this script) and re-run."
  fi
fi
ok "curl found: $(curl --version | head -1)"

if ! python3 -c "import venv" >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    step "Installing python3-venv (needed to create the helper venv)"
    require_sudo || fail "Install python3-venv yourself (as an account with sudo/root access): sudo apt-get update && sudo apt-get install -y python3-venv - then re-run this script."
    sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
    sudo apt-get install -y python3-venv || fail "Could not install python3-venv automatically. Install it manually: sudo apt-get install -y python3-venv - then re-run this script."
  else
    fail "Python's 'venv' module is missing and could not be auto-installed on this system. Install it manually with your distro's package manager and re-run."
  fi
fi
ok "python3 'venv' module available"

if command -v apt-get >/dev/null 2>&1; then
  # On Debian/Ubuntu, "import venv" above can succeed even when ensurepip's
  # bundled pip wheels are missing - those live in a SEPARATE, Python-version
  # -specific package (e.g. python3.12-venv) that the generic python3-venv
  # doesn't always pull in. Confirmed by testing: venv creation itself then
  # fails with "ensurepip is not available", naming exactly this package -
  # so ensure it's present upfront instead of waiting to hit that failure
  # inside the actual venv creation step below. Best-effort/non-fatal: some
  # distros don't split it out this way at all, so a missing/failed package
  # name here isn't treated as fatal on its own - the venv creation itself
  # is still the real arbiter of success.
  PYVER="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
  PYVENV_PKG="python${PYVER}-venv"
  if ! dpkg -s "$PYVENV_PKG" >/dev/null 2>&1; then
    step "Installing $PYVENV_PKG (the version-specific package ensurepip needs)"
    if require_sudo; then
      # apt's package lists may still be empty/stale on a genuinely fresh
      # account (e.g. one where the earlier curl/python3-venv blocks above
      # were both skipped because those were already present) - confirmed
      # by testing: without this, "Package python3.12-venv is not available"
      # even though it exists upstream, purely because "apt update" was
      # never run on this system yet.
      sudo apt-get update -y || warn "apt-get update reported errors (continuing anyway)"
      sudo apt-get install -y "$PYVENV_PKG" 2>/dev/null || warn "Could not install $PYVENV_PKG automatically (it may not exist as a separate package on this distro, or apt failed) - if venv creation fails below with an 'ensurepip is not available' error, run: sudo apt-get update && sudo apt-get install -y $PYVENV_PKG"
    else
      warn "Skipping $PYVENV_PKG install (no sudo access) - if venv creation fails below with an 'ensurepip is not available' error, ask an administrator to run: sudo apt-get update && sudo apt-get install -y $PYVENV_PKG"
    fi
  fi
fi

# ---------------------------------------------------------------------------
# Step 2: small helper venv (only needs numpy + scikit-rf, for combine_snp)
# ---------------------------------------------------------------------------

step "Setting up the Touchstone-conversion helper venv at $VENV_DIR"

if [ -f "$VENV_DIR/bin/activate" ]; then
  ok "venv already exists, reusing it"
else
  mkdir -p "$(dirname "$VENV_DIR")"
  python3 -m venv "$VENV_DIR"
  ok "Created venv"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip --quiet
pip install --upgrade numpy scikit-rf --quiet
ok "numpy + scikit-rf installed (used by combine_snp to build Touchstone .snp files)"

# ---------------------------------------------------------------------------
# Step 3: AWS Palace solver via prebuilt Apptainer container
# ---------------------------------------------------------------------------

step "Installing AWS Palace via prebuilt Apptainer container (version $PALACE_VERSION)"

if ! command -v apptainer >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    if confirm "Apptainer is not installed. Install it now via the Apptainer PPA?" && require_sudo; then
      sudo add-apt-repository -y ppa:apptainer/ppa
      sudo apt-get update -y
      sudo apt-get install -y apptainer
    else
      fail "Apptainer is required. Install it yourself (as an account with
    sudo/root access): sudo add-apt-repository -y ppa:apptainer/ppa &&
    sudo apt-get update && sudo apt-get install -y apptainer - or see
    (https://apptainer.org/docs/admin/main/installation.html) and re-run."
    fi
  else
    fail "Apptainer is required and could not be auto-installed on this system
    (no apt-get found). Install it manually
    (https://apptainer.org/docs/admin/main/installation.html) and re-run."
  fi
fi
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

# ---------------------------------------------------------------------------
# Step 4: helper scripts, with real paths already filled in
# ---------------------------------------------------------------------------

step "Installing helper scripts into $VENV_DIR/bin"

curl -fsSL -o "$VENV_DIR/bin/combine_extend_snp.py" "$GDS2PALACE_REPO_RAW/scripts/combine_extend_snp.py"
curl -fsSL -o "$VENV_DIR/bin/palace_summary.py" "$GDS2PALACE_REPO_RAW/scripts/palace_summary.py"
chmod +x "$VENV_DIR/bin/combine_extend_snp.py" "$VENV_DIR/bin/palace_summary.py"
ok "Downloaded combine_extend_snp.py and palace_summary.py"

cat > "$VENV_DIR/bin/combine_snp" <<EOF
#!/bin/sh
# Auto-generated by install_palace_wsl.sh - converts Palace S-parameter
# output to Touchstone SnP format.
"$VENV_DIR/bin/python" "$VENV_DIR/bin/combine_extend_snp.py" "\$@"
EOF
chmod +x "$VENV_DIR/bin/combine_snp"
ok "Generated combine_snp"

cat > "$VENV_DIR/bin/run_palace" <<EOF
#!/bin/bash
# Auto-generated by install_palace_wsl.sh
# Runs Palace from the Apptainer container image at $PALACE_SIF
# Core count: PALACE_NP, else the job scheduler's allocation, else ${RUN_NP}.
# For one run with 8 cores: PALACE_NP=8 ./run_sim (bash), env PALACE_NP=8 ./run_sim (any shell).
np="\${PALACE_NP:-\${SLURM_CPUS_PER_TASK:-\${SLURM_CPUS_ON_NODE:-${RUN_NP}}}}"
apptainer -q exec "$PALACE_SIF" palace -np "\$np" "\$1"
EOF
chmod +x "$VENV_DIR/bin/run_palace"
ok "Generated run_palace (using $RUN_NP cores by default)"

curl -fsSL -o "$VENV_DIR/bin/run_palace_remote.template" "$GDS2PALACE_REPO_RAW/scripts/run_palace_remote" 2>/dev/null || true
if [ -f "$VENV_DIR/bin/run_palace_remote.template" ]; then
  info "Also saved run_palace_remote.template - edit USERNAME/SERVER/TARGETDIR
    and rename to 'run_palace' if you want to simulate on a remote machine
    instead of locally."
fi

# ---------------------------------------------------------------------------
# Step 5: put $VENV_DIR/bin on PATH for LOGIN shells
# ---------------------------------------------------------------------------
#
# setupEM's Windows->WSL hand-off runs `wsl.exe --cd <dir> -- bash -lc
# ./run_sim`, i.e. a *login* shell, which reads ~/.profile (not ~/.bashrc).
# Add the PATH line there so run_palace/combine_snp resolve the same way
# whether launched from setupEM on Windows or typed by hand in a WSL
# terminal.

step "Adding $VENV_DIR/bin to PATH in ~/.profile"

PROFILE_LINE="export PATH=\"$VENV_DIR/bin:\$PATH\""
if grep -qF "$VENV_DIR/bin" "$HOME/.profile" 2>/dev/null; then
  ok "~/.profile already updated"
else
  echo "$PROFILE_LINE" >> "$HOME/.profile"
  ok "Added to ~/.profile (new terminals/logins pick this up automatically)"
fi

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------

step "Palace/WSL setup complete"

echo "  What was installed in WSL:"
echo "    - AWS Palace (container)                                       -> $PALACE_SIF"
echo "    - run_palace / combine_snp (already pointing at the above)     -> $VENV_DIR/bin"
echo
echo "  setupEM and gds2palace themselves run natively on Windows (not in WSL)."
echo "  When you click 'Start Simulation' in setupEM, it will hand off into WSL"
echo "  automatically and find run_palace/combine_snp here."
echo
echo "  Re-run this script any time - it will skip anything already done."
