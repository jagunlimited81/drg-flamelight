#!/usr/bin/env bash
set -euo pipefail

workspace="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
toolchain="$workspace/.toolchain"
engine="$toolchain/drg-engine/Engine/Binaries/Win64"
project="$toolchain/Community-Modkit-main/FSD.uproject"
project_content="$(dirname -- "$project")/Content/FlameLight"
steam_root="$HOME/.local/share/Steam"
proton="$steam_root/steamapps/common/Proton - Experimental/proton"

assets=(InitCave InitSpacerig BP_BurningEnemyLight BP_StickyFlameLight BP_FlameStreamLight BP_FlameStreamPulseLight BP_IncendiaryLight
    BP_FlameLightHubRegistration BP_FlameLightSettingFlag WBP_FlameLightSettings)
packages=()
for asset in "${assets[@]}"; do
    packages+=("/Game/FlameLight/$asset")
done
printf -v maps '%s+' "${packages[@]}"
for path in "$project" "$engine/UE4Editor-Cmd.exe" "$engine/UnrealPak.exe" "$proton" \
    "${assets[@]/%/.uasset}"; do
    if [[ "$path" != /* ]]; then
        path="$project_content/$path"
    fi
    if [[ ! -f "$path" ]]; then
        printf 'Required build input is missing: %s\n' "$path" >&2
        exit 1
    fi
done

windows_path() {
    printf 'Z:%s' "${1//\//\\}"
}

export STEAM_COMPAT_CLIENT_INSTALL_PATH="$steam_root"
export STEAM_COMPAT_DATA_PATH="$toolchain/proton-editor"
export PROTON_USE_WINED3D=1
export WINEDEBUG="${WINEDEBUG:--all,err+module,err+seh,err+winediag}"
mkdir -p "$STEAM_COMPAT_DATA_PATH"

build="$(mktemp -d "$toolchain/flame-light-build.XXXXXXXX")"
cook_log="$build/cook.log"
printf 'Cooking Flame Light. Log: %s\n' "$cook_log"
"$proton" run "$engine/UE4Editor-Cmd.exe" "$(windows_path "$project")" \
    -run=Cook -TargetPlatform=WindowsNoEditor -CookSinglePackageNoRefs \
    "-Map=${maps%+}" \
    "-OutputDir=$(windows_path "$build/cooked/[Platform]")" \
    -SkipEditorContent \
    -NullRHI -unattended -nop4 -nosplash -Multiprocess "-abslog=$(windows_path "$cook_log")"

shopt -s nullglob
candidates=("$build"/cooked/WindowsNoEditor/*/Content/FlameLight)
if (( ${#candidates[@]} != 1 )); then
    printf 'Cooked mod content is missing or ambiguous. See %s\n' "$cook_log" >&2
    exit 1
fi

content="${candidates[0]}"
for asset in "${assets[@]}"; do
    if [[ ! -s "$content/$asset.uasset" || ! -s "$content/$asset.uexp" ]]; then
        printf 'Missing cooked package or sidecar for %s. See %s\n' "$asset" "$cook_log" >&2
        exit 1
    fi
done

registry="${content%/Content/FlameLight}/AssetRegistry.bin"
if [[ ! -s "$registry" ]]; then
    printf 'Cooked AssetRegistry.bin is missing. See %s\n' "$cook_log" >&2
    exit 1
fi

response="$build/pak-files.txt"
printf '"%s" "../../../FSD/AssetRegistry.bin"\r\n' "$(windows_path "$registry")" > "$response"
for asset in "${assets[@]}"; do
    for file in "$content/$asset".{uasset,uexp,ubulk}; do
        if [[ -f "$file" ]]; then
            printf '"%s" "../../../FSD/Content/FlameLight/%s"\r\n' \
                "$(windows_path "$file")" "${file##*/}" >> "$response"
        fi
    done
done

output="$build/FlameLight.pak"
"$proton" run "$engine/UnrealPak.exe" "$(windows_path "$output")" "-Create=$(windows_path "$response")"
if [[ ! -s "$output" ]]; then
    printf 'UnrealPak did not create %s\n' "$output" >&2
    exit 1
fi
"$proton" run "$engine/UnrealPak.exe" "$(windows_path "$output")" -Test
printf 'Flame Light package: %s\n' "$output"
