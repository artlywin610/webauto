from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionManager
from jarvis.core.workflow import research_remember_and_open
from jarvis.tools.memory import save_memory


class Collection:
    def __init__(self): self.entries = {}
    def add(self, ids, documents, metadatas): self.entries[ids[0]] = documents[0]


class Client:
    def __init__(self): self.collection = Collection()
    def get_or_create_collection(self, name): return self.collection


def test_research_memory_and_desktop_workflow_uses_safe_tool_sequence(tmp_path):
    config = tmp_path / "permissions.yaml"
    config.write_text('{"allowlisted_apps":["notepad"],"always_allow":{"apps":[],"folders":[]}}')
    prompts = []
    permissions = PermissionManager(config, tmp_path / "audit.jsonl", lambda request: prompts.append(request) or "yes")
    store = MemoryStore(tmp_path / "chroma", "facts", client=Client())
    calls = []

    def search(query, *, permission_manager):
        calls.append(("search", query))
        return [{"title": "Local source", "url": "https://example.test", "snippet": "Useful result"}]

    def open_application(app_name, *, permission_manager):
        calls.append(("open", app_name))
        permission_manager.authorize(__import__("jarvis.core.permissions", fromlist=["PermissionRequest"]).PermissionRequest("open_app", 1, "I want to open notepad.", "apps", app_name))
        return {"app": app_name, "status": "launched"}

    def control_application(app_name, action, target, *, permission_manager):
        calls.append(("control", app_name, action, target))
        permission_manager.authorize(__import__("jarvis.core.permissions", fromlist=["PermissionRequest"]).PermissionRequest("control_app", 2, "I want to type the source."))
        return {"status": "completed"}

    result = research_remember_and_open(
        "local assistants", app_name="notepad", permission_manager=permissions, memory_store=store,
        search=search, save=save_memory, open_application=open_application, control_application=control_application,
    )

    assert [call[0] for call in calls] == ["search", "open", "control"]
    assert result["result"]["url"] == "https://example.test"
    assert len(store.collection.entries) == 1
    assert [request.tier for request in prompts] == [2, 1, 2]
