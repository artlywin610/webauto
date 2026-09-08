"""Built-in skill definition for a basic text editor."""

from jarvis.plugins.base import AppSkill


SKILL = AppSkill(
    name="notepad",
    window_title="Notepad",
    commands={"windows": ["notepad.exe"], "macos": ["open", "-a", "TextEdit"], "linux": ["gedit"]},
)
