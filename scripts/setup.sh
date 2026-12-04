#!/usr/bin/env bash
set -euo pipefail

# Installs Intel Fortran (ifx) and compiles the legacy model executables that
# the parity suite compares against (mise run test:parity). The pipeline itself
# is Python plus the tidemap wheel and needs none of this.
#
# Project language tooling is out of scope. Use:
#   mise install
#   mise run install

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_DIR="${TSDHN_TOOLS_DIR:-$ROOT_DIR/.tsdhn/tools}"
ENV_FILE="$ROOT_DIR/.tsdhn/env"

INSTALL_APT=false
INSTALL_IFX=false
BUILD_TOOLS=false
ASSUME_YES=false

log_info() { printf "\n==> %s\n" "$1"; }
log_ok() { printf "ok: %s\n" "$1"; }
log_warn() { printf "warn: %s\n" "$1"; }
log_error() { printf "error: %s\n" "$1" >&2; }

usage() {
    cat <<EOF
Usage: scripts/setup.sh [options]

Options:
  --yes              Run without confirmation prompts.
  --skip-apt         Do not install missing apt packages.
  --skip-ifx         Do not install Intel Fortran Essentials.
  --skip-tools       Do not compile fault_plane/deform/tsunami.
  --tools-dir DIR    Directory for compiled model executables.
  -h, --help         Show this help.

Environment:
  TSDHN_TOOLS_DIR    Output directory for compiled tools. Default: $TOOLS_DIR
EOF
}

while (($#)); do
    case "$1" in
        --yes)
            ASSUME_YES=true
            ;;
        --skip-apt)
            INSTALL_APT=skip
            ;;
        --skip-ifx)
            INSTALL_IFX=skip
            ;;
        --skip-tools)
            BUILD_TOOLS=skip
            ;;
        --tools-dir)
            shift
            TOOLS_DIR="${1:?--tools-dir requires a directory}"
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            log_error "Unknown option: $1"
            usage
            exit 2
            ;;
    esac
    shift
done

cmd_exists() {
    command -v "$1" >/dev/null 2>&1
}

apt_installed() {
    dpkg -s "$1" >/dev/null 2>&1
}

run() {
    log_info "$1"
    shift
    "$@"
}

# Other oneAPI packages can install a newer compiler directory than the Fortran
# compiler's, which leaves compiler/latest pointing at a directory with no ifx.
# Only version directories are candidates: latest is the link being replaced.
link_ifx_latest() {
    local ifx_bin
    ifx_bin="$(printf '%s\n' /opt/intel/oneapi/compiler/[0-9]*/bin/ifx | sort -V | tail -n1)"
    [[ -x "$ifx_bin" ]] || return 1
    sudo ln -sfn "$(dirname "$(dirname "$ifx_bin")")" /opt/intel/oneapi/compiler/latest
}

load_ifx_env() {
    if cmd_exists ifx; then
        return 0
    fi

    local setvars
    for setvars in \
        /opt/intel/oneapi/setvars.sh \
        "$HOME/intel/oneapi/setvars.sh"
    do
        if [[ -f "$setvars" ]]; then
            # shellcheck disable=SC1090
            source "$setvars" >/dev/null 2>&1 || true
            cmd_exists ifx && return 0
        fi
    done

    return 1
}

add_bashrc_line() {
    local marker="$1"
    local line="$2"

    touch "$HOME/.bashrc"
    if ! grep -Fq "$line" "$HOME/.bashrc"; then
        {
            printf "\n# %s\n" "$marker"
            printf "%s\n" "$line"
        } >> "$HOME/.bashrc"
    fi
}

# make and a C toolchain for model/Makefile; the rest fetch Intel's apt key.
APT_PACKAGES=(
    build-essential
    ca-certificates
    gnupg
    make
    wget
)

missing_apt=()
for pkg in "${APT_PACKAGES[@]}"; do
    apt_installed "$pkg" || missing_apt+=("$pkg")
done

if [[ "$INSTALL_APT" != "skip" && ${#missing_apt[@]} -gt 0 ]]; then
    INSTALL_APT=true
fi

if load_ifx_env; then
    log_ok "ifx is installed ($(ifx --version | head -n1))"
else
    log_warn "ifx is not installed"
    [[ "$INSTALL_IFX" != "skip" ]] && INSTALL_IFX=true
fi

if [[ "$BUILD_TOOLS" != "skip" ]]; then
    if [[ ! -x "$TOOLS_DIR/fault_plane" || ! -x "$TOOLS_DIR/deform" || ! -x "$TOOLS_DIR/tsunami" ]]; then
        BUILD_TOOLS=true
    fi
fi

if [[ "$INSTALL_APT" != true &&
      "$INSTALL_IFX" != true &&
      "$BUILD_TOOLS" != true ]]; then
    log_ok "Parity tools are already installed"
    exit 0
fi

log_info "Planned actions"
[[ "$INSTALL_APT" == true ]] && printf -- "- Install missing apt packages: %s\n" "${missing_apt[*]}"
[[ "$INSTALL_IFX" == true ]] && printf -- "- Install Intel Fortran Essentials from Intel's apt repository\n"
[[ "$BUILD_TOOLS" == true ]] && printf -- "- Compile model executables into %s\n" "$TOOLS_DIR"

if ! $ASSUME_YES; then
    printf "\nContinue? [y/N] "
    read -r reply
    case "$reply" in
        y|Y|yes|YES) ;;
        *) log_info "Aborted"; exit 1 ;;
    esac
fi

if [[ "$INSTALL_APT" == true ]]; then
    run "Updating apt metadata" sudo apt-get update
    run "Installing apt prerequisites" sudo apt-get install -y --no-install-recommends "${missing_apt[@]}"
fi

if [[ "$INSTALL_IFX" == true ]]; then
    run "Adding Intel oneAPI apt key" bash -c \
        'wget -O- https://apt.repos.intel.com/intel-gpg-keys/GPG-PUB-KEY-INTEL-SW-PRODUCTS.PUB | gpg --dearmor | sudo tee /usr/share/keyrings/oneapi-archive-keyring.gpg >/dev/null'
    run "Adding Intel oneAPI apt repository" bash -c \
        'echo "deb [signed-by=/usr/share/keyrings/oneapi-archive-keyring.gpg] https://apt.repos.intel.com/oneapi all main" | sudo tee /etc/apt/sources.list.d/oneAPI.list >/dev/null'
    run "Updating apt metadata for oneAPI" sudo apt-get update
    run "Installing Intel Fortran Essentials" sudo apt-get install -y --no-install-recommends intel-fortran-essentials
    run "Pointing oneAPI compiler/latest at the Fortran compiler" link_ifx_latest

    add_bashrc_line "Intel oneAPI" '[ -f /opt/intel/oneapi/setvars.sh ] && source /opt/intel/oneapi/setvars.sh > /dev/null'
    load_ifx_env || {
        log_error "ifx was installed but is not available in this shell"
        exit 1
    }
fi

if [[ "$BUILD_TOOLS" == true ]]; then
    load_ifx_env || {
        log_error "Cannot compile model tools without ifx"
        exit 1
    }

    mkdir -p "$TOOLS_DIR"
    run "Compiling model executables" make -C "$ROOT_DIR/model" OUT="$TOOLS_DIR"
fi

mkdir -p "$(dirname "$ENV_FILE")"
cat > "$ENV_FILE" <<EOF
TSDHN_MODEL_DIR="$ROOT_DIR/model"
TSDHN_TOOLS_DIR="$TOOLS_DIR"
EOF

log_info "Verifying parity tools"

fail=false
if ! load_ifx_env; then
    log_error "ifx is not available"
    fail=true
else
    log_ok "ifx"
fi

for exe in fault_plane deform tsunami; do
    if [[ ! -x "$TOOLS_DIR/$exe" ]]; then
        log_error "$TOOLS_DIR/$exe is missing or not executable"
        fail=true
    else
        log_ok "$TOOLS_DIR/$exe"
    fi
done

if $fail; then
    log_error "Parity tool setup is incomplete"
    exit 1
fi

log_ok "Parity tool setup complete"
printf "\nLoad the tool paths with:\n"
printf "  source %s\n" "$ENV_FILE"
