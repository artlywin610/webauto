import json
from pathlib import Path

import yaml

from jarvis.core.permissions import (
    PermissionDenied,
    PermissionManager,
    PermissionRequest,
    PermissionTier,
    requires_permission,
)


def make_manager(tmp_path: Path, responses: list[str]) -> PermissionManager:
    config_path = tmp_path / "permissions.yaml"
    config_path.write_text(yaml.safe_dump({"allowlisted_apps": [], "allowlisted_folders": [], "always_allow": {"apps": [], "folders": []}}))
    return PermissionManager(config_path, tmp_path / "audit.jsonl", lambda _: responses.pop(0))


@requires_permission(
    tier=PermissionTier.SESSION_APPROVAL,
    description=lambda values: f"I want to open {values['app_name']}.",
    resource_type="apps",
    resource_argument="app_name",
)
def protected_open(app_name: str, *, permission_manager: PermissionManager) -> str:
    return f"opened {app_name}"


@requires_permission(tier=PermissionTier.ALWAYS_CONFIRM, description="I want to modify a file.")
def protected_write(*, permission_manager: PermissionManager) -> str:
    return "written"


def test_tier_zero_passes_without_prompt_or_audit(tmp_path):
    manager = make_manager(tmp_path, [])
    manager.authorize(PermissionRequest("read", PermissionTier.READ_ONLY, "I want to read a page."))
    assert not (tmp_path / "audit.jsonl").exists()


def test_tier_one_session_approval_is_prompted_once_and_audited(tmp_path):
    manager = make_manager(tmp_path, ["yes"])
    assert protected_open("Notepad", permission_manager=manager) == "opened Notepad"
    assert protected_open("Notepad", permission_manager=manager) == "opened Notepad"
    events = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["approved"]


def test_tier_two_always_prompts_and_cannot_be_persisted(tmp_path):
    manager = make_manager(tmp_path, ["yes", "yes"])
    assert protected_write(permission_manager=manager) == "written"
    assert protected_write(permission_manager=manager) == "written"
    events = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["approved", "approved"]


def test_denial_blocks_execution_and_is_audited(tmp_path):
    manager = make_manager(tmp_path, ["no"])
    try:
        protected_open("Notepad", permission_manager=manager)
    except PermissionDenied:
        pass
    else:
        raise AssertionError("A denied operation must not execute")
    assert json.loads((tmp_path / "audit.jsonl").read_text())["outcome"] == "denied"


def test_always_allow_persists_only_tier_one_app_choice(tmp_path):
    manager = make_manager(tmp_path, ["always allow this"])
    protected_open("Notepad", permission_manager=manager)
    saved = yaml.safe_load((tmp_path / "permissions.yaml").read_text())
    assert saved["always_allow"]["apps"] == ["Notepad"]
