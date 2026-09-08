import sys

from jarvis.core.permissions import PermissionManager
from jarvis.tools.desktop import control_app, open_app, read_screen


def manager(tmp_path, responses, allowed_apps=None):
    config = tmp_path / "permissions.yaml"
    allowed = allowed_apps or []
    config.write_text('{"allowlisted_apps": ' + str(allowed).replace("'", '"') + ', "always_allow":{"apps":[],"folders":[]}}')
    return PermissionManager(config, tmp_path / "audit.jsonl", lambda _: responses.pop(0))


def test_allowlisted_open_is_tier_one_and_uses_registered_command(monkeypatch, tmp_path):
    commands = []
    monkeypatch.setattr("jarvis.tools.desktop.subprocess.Popen", lambda command: commands.append(command))
    result = open_app("notepad", permission_manager=manager(tmp_path, ["yes"], ["notepad"]))
    assert result == {"app": "notepad", "status": "launched"}
    assert commands


def test_unallowlisted_open_is_tier_two_and_denial_prevents_launch(monkeypatch, tmp_path):
    monkeypatch.setattr("jarvis.tools.desktop.subprocess.Popen", lambda command: (_ for _ in ()).throw(AssertionError("must not launch")))
    try:
        open_app("notepad", permission_manager=manager(tmp_path, ["no"]))
    except Exception as exc:
        assert "Permission denied" in str(exc)
    else:
        raise AssertionError("Expected denial")


def test_read_screen_is_tier_zero(monkeypatch, tmp_path):
    class AutoGui:
        @staticmethod
        def screenshot(): return object()
    class Tesseract:
        @staticmethod
        def image_to_string(image): return "Visible text"
    monkeypatch.setitem(sys.modules, "pyautogui", AutoGui)
    monkeypatch.setitem(sys.modules, "pytesseract", Tesseract)
    result = read_screen(permission_manager=manager(tmp_path, []))
    assert result == {"text": "Visible text", "status": "captured"}


def test_control_is_tier_two_and_reads_screen_first(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr("jarvis.tools.desktop._focus_window", lambda title: calls.append(("focus", title)))
    monkeypatch.setattr("jarvis.tools.desktop.read_screen", lambda **kwargs: {"text": "screen"})
    class AutoGui:
        @staticmethod
        def write(text): calls.append(("type", text))
    monkeypatch.setitem(sys.modules, "pyautogui", AutoGui)
    result = control_app("notepad", "type", "hello", permission_manager=manager(tmp_path, ["yes"]))
    assert result["status"] == "completed"
    assert calls == [("focus", "Notepad"), ("type", "hello")]
