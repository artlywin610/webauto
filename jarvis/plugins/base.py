"""Small declarative contract for desktop-application plug-ins."""

from __future__ import annotations

from dataclasses import dataclass
import sys


@dataclass(frozen=True)
class AppSkill:
    """One known application and the local command used to launch it."""

    name: str
    window_title: str
    commands: dict[str, list[str]]

    def launch_command(self) -> list[str]:
        """Return the platform-specific executable command without invoking a shell."""
        platform = "windows" if sys.platform.startswith("win") else "macos" if sys.platform == "darwin" else "linux"
        command = self.commands.get(platform)
        if not command:
            raise RuntimeError(f"{self.name} does not have a launch command for {platform}.")
        return command
