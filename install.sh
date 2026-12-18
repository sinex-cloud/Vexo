#!/usr/bin/env bash
# Installs the `vexo` command with uv. It never uses sudo and never installs system packages:
# it only tells you which ones are missing. Run `vexo setup` afterwards.
#   ./install.sh            install from GitHub
#   ./install.sh --gpu      also install the NVIDIA libraries for fast speech (about 2 GB)
#   ./install.sh --dry-run  show what it would do, change nothing (combine with --gpu if you like)
set -euo pipefail

SOURCE="git+https://github.com/sinex-cloud/Vexo"
DRY=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY=1 ;;
        --gpu) SOURCE="vexo-assistant[gpu] @ $SOURCE" ;;
        *) echo "vexo: unknown option $arg" >&2; exit 2 ;;
    esac
done

if ! command -v uv >/dev/null 2>&1; then
    echo "vexo: uv is not installed. Get it from https://docs.astral.sh/uv/ and run this again." >&2
    exit 1
fi

missing=()
for tool in grim wtype ydotool pw-record wpctl; do
    command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if ! command -v hyprctl >/dev/null 2>&1 && ! command -v swaymsg >/dev/null 2>&1; then
    missing+=("hyprctl or swaymsg")
fi
if [ "${#missing[@]}" -gt 0 ]; then
    echo "vexo: these tools are missing: ${missing[*]}"
    echo "      On Arch or Omarchy: sudo pacman -S grim wtype ydotool pipewire wireplumber hyprland   (or sway instead of hyprland)"
    echo "      (vexo doctor explains each one after the install.)"
fi

if [ "$DRY" = 1 ]; then
    echo "would run: uv tool install $SOURCE"
    exit 0
fi
uv tool install "$SOURCE"
echo "Done. Next: vexo setup"
