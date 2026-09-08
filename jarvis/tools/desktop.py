"""Safety-guarded desktop launch, control, and screen-reading tools."""

from __future__ import annotations

import subprocess
import sys
from typing import Any

from jarvis.core.permissions import PermissionManager, PermissionTier, requires_permission
from jarvis.plugins.registry import get_skill


class DesktopToolError(RuntimeError):
    """A clear failure from local desktop integration."""


def _open_tier(values: dict[str, Any]) -> PermissionTier:
    manager: PermissionManager = values["permission_manager"]
    app_name = str(values["app_name"]).strip().lower()
    return PermissionTier.SESSION_APPROVAL if manager.is_allowlisted("apps", app_name) else PermissionTier.ALWAYS_CONFIRM


@requires_permission(
    tier=_open_tier,
    description=lambda values: f"I want to open {values['app_name']}.",
    resource_type="apps",
    resource_argument="app_name",
)
def open_app(app_name: str, *, permission_manager: PermissionManager) -> dict[str, str]:
    """Launch a registered app without invoking a shell."""
    try:
        skill = get_skill(app_name)
        subprocess.Popen(skill.launch_command())
        return {"app": skill.name, "status": "launched"}
    except (OSError, RuntimeError, ValueError) as exc:
        raise DesktopToolError(f"Could not open {app_name}: {exc}") from exc


def _focus_window(window_title: str) -> None:
    """Bring the requested window to the foreground using platform facilities."""
    try:
        if sys.platform.startswith("win"):
            import win32con
            import win32gui

            handle = win32gui.FindWindow(None, window_title)
            if not handle:
                raise DesktopToolError(f"No window matching '{window_title}' was found.")
            win32gui.ShowWindow(handle, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(handle)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'tell application "{window_title}" to activate'], check=True)
        else:
            subprocess.run(["wmctrl", "-a", window_title], check=True)
    except (OSError, subprocess.CalledProcessError, ImportError) as exc:
        raise DesktopToolError(f"Could not focus '{window_title}'. Ensure the app is open and focus support is installed.") from exc


@requires_permission(
    tier=PermissionTier.READ_ONLY,
    description="I want to read the current screen using a local screenshot and OCR.",
)
def read_screen(*, permission_manager: PermissionManager) -> dict[str, str]:
    """Capture the screen and return locally OCR'd text before automation acts."""
    try:
        import pyautogui
        import pytesseract

        screenshot = pyautogui.screenshot()
        return {"text": pytesseract.image_to_string(screenshot), "status": "captured"}
    except Exception as exc:
        raise DesktopToolError(
            "Could not OCR the screen. Install Tesseract, ensure it is on PATH, and run pip install -r requirements.txt."
        ) from exc


@requires_permission(
    tier=PermissionTier.ALWAYS_CONFIRM,
    description=lambda values: (
        f"I want to control {values['app_name']} by {values['action']}: {values['target']}. "
        "I will first read the current screen locally."
    ),
)
def control_app(
    app_name: str,
    action: str,
    target: str,
    *,
    permission_manager: PermissionManager,
) -> dict[str, str]:
    """Focus a known app, inspect the screen, then perform one explicit input action."""
    try:
        skill = get_skill(app_name)
        _focus_window(skill.window_title)
        screen = read_screen(permission_manager=permission_manager)
        import pyautogui

        if action == "type":
            pyautogui.write(target)
        elif action == "press":
            pyautogui.press(target)
        elif action == "hotkey":
            pyautogui.hotkey(*target.split("+"))
        elif action == "click":
            x, y = (int(value.strip()) for value in target.split(",", 1))
            pyautogui.click(x, y)
        else:
            raise DesktopToolError("Unsupported action. Use type, press, hotkey, or click (x,y).")
        return {"app": skill.name, "action": action, "status": "completed", "screen_text": screen["text"][:2000]}
    except (ValueError, DesktopToolError) as exc:
        raise DesktopToolError(f"Could not control {app_name}: {exc}") from exc
