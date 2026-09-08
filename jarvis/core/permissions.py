"""Mandatory permission checks for every side-effecting assistant tool."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum
from functools import wraps
import inspect
import json
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

import yaml

from jarvis.core.config import REPOSITORY_ROOT


DEFAULT_PERMISSIONS_PATH = REPOSITORY_ROOT / "config" / "permissions.yaml"
DEFAULT_AUDIT_LOG_PATH = REPOSITORY_ROOT / "logs" / "permissions-audit.jsonl"


class PermissionTier(IntEnum):
    """Risk levels defined by the assistant safety policy."""

    READ_ONLY = 0
    SESSION_APPROVAL = 1
    ALWAYS_CONFIRM = 2


class PermissionDenied(RuntimeError):
    """Raised when a protected tool may not run."""


@dataclass(frozen=True)
class PermissionRequest:
    """A human-readable description of one proposed tool action."""

    tool_name: str
    tier: PermissionTier
    description: str
    resource_type: str | None = None
    resource: str | None = None


ConfirmationProvider = Callable[[PermissionRequest], str]
DescriptionBuilder = Callable[[dict[str, Any]], str]
TierBuilder = Callable[[dict[str, Any]], PermissionTier | int]
P = ParamSpec("P")
R = TypeVar("R")


def terminal_confirmation(request: PermissionRequest) -> str:
    """Ask for a plain-language approval in the terminal interface."""
    print(f"Permission required (Tier {request.tier}): {request.description}")
    if request.tier == PermissionTier.SESSION_APPROVAL:
        return input("Proceed? [yes/no/always allow this] ").strip()
    return input("Proceed? [yes/no] ").strip()


class PermissionManager:
    """Apply policy, collect confirmations, and append an immutable local audit trail."""

    def __init__(
        self,
        config_path: Path | str = DEFAULT_PERMISSIONS_PATH,
        audit_log_path: Path | str = DEFAULT_AUDIT_LOG_PATH,
        confirmation_provider: ConfirmationProvider = terminal_confirmation,
    ) -> None:
        self.config_path = Path(config_path)
        self.audit_log_path = Path(audit_log_path)
        self.confirmation_provider = confirmation_provider
        self._session_approvals: set[tuple[str, str | None, str | None]] = set()

    def authorize(self, request: PermissionRequest) -> None:
        """Require the policy-mandated approval or raise ``PermissionDenied``.

        Tier 0 has no prompt or audit event. Tier 1 can be approved for this
        session, or persisted only with the explicit ``always allow this``
        choice. Tier 2 is prompted and audited on *every* invocation.
        """
        if request.tier == PermissionTier.READ_ONLY:
            return

        key = (request.tool_name, request.resource_type, request.resource)
        config = self._load_config()
        if request.tier == PermissionTier.SESSION_APPROVAL and (
            key in self._session_approvals or self._is_persistently_allowed(request, config)
        ):
            return

        choice = self.confirmation_provider(request).strip().lower()
        if choice in {"yes", "y"}:
            self._session_approvals.add(key)
            self._audit(request, "approved")
            return
        if request.tier == PermissionTier.SESSION_APPROVAL and choice == "always allow this":
            self._remember(request, config)
            self._session_approvals.add(key)
            self._audit(request, "always_allowed")
            return

        self._audit(request, "denied")
        raise PermissionDenied(f"Permission denied: {request.description}")

    def _load_config(self) -> dict[str, Any]:
        try:
            config = yaml.safe_load(self.config_path.read_text()) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise PermissionDenied(f"Cannot read permission configuration: {self.config_path}") from exc
        config.setdefault("allowlisted_apps", [])
        config.setdefault("allowlisted_folders", [])
        config.setdefault("always_allow", {"apps": [], "folders": []})
        return config

    def is_allowlisted(self, resource_type: str, resource: str) -> bool:
        """Return whether a configured app or folder is pre-approved as known."""
        config = self._load_config()
        key = "allowlisted_apps" if resource_type == "apps" else "allowlisted_folders"
        return resource in config.get(key, [])

    @staticmethod
    def _is_persistently_allowed(request: PermissionRequest, config: dict[str, Any]) -> bool:
        if request.resource_type not in {"apps", "folders"} or not request.resource:
            return False
        allowed = config["always_allow"].get(request.resource_type, [])
        return request.resource in allowed

    def _remember(self, request: PermissionRequest, config: dict[str, Any]) -> None:
        """Persist only an explicit Tier 1 'always allow' choice for an app/folder."""
        if request.resource_type not in {"apps", "folders"} or not request.resource:
            return
        choices = config["always_allow"].setdefault(request.resource_type, [])
        if request.resource not in choices:
            choices.append(request.resource)
            self.config_path.write_text(yaml.safe_dump(config, sort_keys=False))

    def _audit(self, request: PermissionRequest, outcome: str) -> None:
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": request.tool_name,
            "tier": int(request.tier),
            "description": request.description,
            "resource_type": request.resource_type,
            "resource": request.resource,
            "outcome": outcome,
        }
        with self.audit_log_path.open("a", encoding="utf-8") as audit_file:
            audit_file.write(json.dumps(event, sort_keys=True) + "\n")


def requires_permission(
    *,
    tier: PermissionTier | int | TierBuilder,
    description: str | DescriptionBuilder,
    resource_type: str | None = None,
    resource_argument: str | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Prevent a tool from executing until the supplied manager authorizes it.

    New tools must declare their risk tier with this decorator and accept a
    keyword-only ``permission_manager`` argument. The wrapper intentionally
    fails closed if a caller omits the manager, which prevents a new tool from
    silently bypassing the safety layer.
    """
    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        signature = inspect.signature(function)

        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            manager = bound.arguments.get("permission_manager")
            if not isinstance(manager, PermissionManager):
                raise PermissionDenied(
                    f"{function.__name__} requires a PermissionManager; refusing to bypass safety checks."
                )
            values = dict(bound.arguments)
            permission_tier = PermissionTier(tier(values)) if callable(tier) else PermissionTier(tier)
            resource = str(values[resource_argument]) if resource_argument and values.get(resource_argument) else None
            text = description(values) if callable(description) else description
            manager.authorize(
                PermissionRequest(function.__name__, permission_tier, text, resource_type, resource)
            )
            return function(*args, **kwargs)

        return wrapped

    return decorate
