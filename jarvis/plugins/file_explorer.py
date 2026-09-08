"""Built-in skill definition for the platform file manager."""

from jarvis.plugins.base import AppSkill


SKILL = AppSkill(
    name="file_explorer",
    window_title="File Explorer",
    commands={"windows": ["explorer.exe"], "macos": ["open", "."], "linux": ["xdg-open", "."]},
)
