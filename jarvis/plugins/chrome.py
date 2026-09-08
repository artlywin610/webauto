"""Built-in skill definition for Google Chrome."""

from jarvis.plugins.base import AppSkill


SKILL = AppSkill(
    name="chrome",
    window_title="Chrome",
    commands={"windows": ["chrome.exe"], "macos": ["open", "-a", "Google Chrome"], "linux": ["google-chrome"]},
)
