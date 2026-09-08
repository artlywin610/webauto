"""Registry for independently maintained desktop application skills."""

from jarvis.plugins.base import AppSkill
from jarvis.plugins.chrome import SKILL as CHROME
from jarvis.plugins.file_explorer import SKILL as FILE_EXPLORER
from jarvis.plugins.notepad import SKILL as NOTEPAD


SKILLS: dict[str, AppSkill] = {skill.name: skill for skill in (NOTEPAD, CHROME, FILE_EXPLORER)}


def get_skill(app_name: str) -> AppSkill:
    """Resolve an installed application skill by its stable lowercase name."""
    try:
        return SKILLS[app_name.strip().lower()]
    except KeyError as exc:
        available = ", ".join(sorted(SKILLS))
        raise ValueError(f"Unknown app skill '{app_name}'. Available: {available}.") from exc
