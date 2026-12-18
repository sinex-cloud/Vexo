"""Problems a person can fix, with the fix in the message."""

PACKAGES = {  # command -> Arch package
    "grim": "grim", "wtype": "wtype", "ydotool": "ydotool", "wpctl": "wireplumber",
    "notify-send": "libnotify", "hyprctl": "hyprland", "swaymsg": "sway", "brightnessctl": "brightnessctl",
    "pw-record": "pipewire", "claude": "(Claude Code, see its docs)",
}


class ToolMissing(FileNotFoundError):
    """A command Vexo needs is not installed. A FileNotFoundError, so code that already catches OSError copes."""

    def __init__(self, command: str):
        package = PACKAGES.get(command)
        hint = f" (Arch: sudo pacman -S {package})" if package and not package.startswith("(") else ""
        super().__init__(f"{command} is not installed{hint}. Run 'vexo doctor' to check everything.")
        self.command = command
