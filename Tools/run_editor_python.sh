#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! -f "$1" ]]; then
    printf 'Usage: bash %s /path/to/script.py\n' "$0" >&2
    exit 2
fi

workspace="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
toolchain="$workspace/.toolchain"
script="$(realpath -- "$1")"
steam_root="$HOME/.local/share/Steam"
export STEAM_COMPAT_CLIENT_INSTALL_PATH="$steam_root"
export STEAM_COMPAT_DATA_PATH="$toolchain/proton-editor"
export PROTON_USE_WINED3D=1
export WINEDEBUG="${WINEDEBUG:--all}"
winarg() { printf 'Z:%s' "${1//\//\\}"; }

log="$toolchain/$(basename -- "$script" .py).log"
printf 'Unreal Editor log: %s\n' "$log"
"$steam_root/steamapps/common/Proton - Experimental/proton" run \
    "$toolchain/drg-engine/Engine/Binaries/Win64/UE4Editor-Cmd.exe" \
    "$(winarg "$toolchain/Community-Modkit-main/FSD.uproject")" \
    -run=pythonscript "-script=$(winarg "$script")" "-abslog=$(winarg "$log")" \
    -NullRHI -unattended -nop4 -nosplash -Multiprocess
