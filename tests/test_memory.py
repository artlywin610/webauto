from jarvis.core.conversation import ConversationStore
from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionManager
from jarvis.tools.memory import delete_memory, recall_memory, save_memory


class Collection:
    def __init__(self): self.entries = {}
    def add(self, ids, documents, metadatas): self.entries[ids[0]] = (documents[0], metadatas[0])
    def query(self, query_texts, n_results):
        ids = list(self.entries)[:n_results]
        return {"ids": [ids], "documents": [[self.entries[i][0] for i in ids]]}
    def get(self, include):
        ids = list(self.entries)
        return {"ids": ids, "documents": [self.entries[i][0] for i in ids], "metadatas": [self.entries[i][1] for i in ids]}
    def update(self, ids, documents): self.entries[ids[0]] = (documents[0], self.entries[ids[0]][1])
    def delete(self, ids): self.entries.pop(ids[0])


class Client:
    def __init__(self): self.collection = Collection()
    def get_or_create_collection(self, name): return self.collection


def manager(tmp_path, responses):
    config = tmp_path / "permissions.yaml"
    config.write_text('{"always_allow":{"apps":[],"folders":[]}}')
    return PermissionManager(config, tmp_path / "audit.jsonl", lambda _: responses.pop(0))


def test_conversation_store_persists_complete_session_history(tmp_path):
    store = ConversationStore(tmp_path / "history.db")
    store.append("user", "hello", "session-a")
    store.append("assistant", "hi", "session-a")
    assert [entry["content"] for entry in store.history("session-a")] == ["hello", "hi"]


def test_memory_tools_recall_and_protect_writes(tmp_path):
    store = MemoryStore(tmp_path / "chroma", "facts", client=Client())
    permissions = manager(tmp_path, ["yes", "yes"])
    memory_id = save_memory("My preferred editor is Vim.", permission_manager=permissions, memory_store=store)
    assert recall_memory("editor", permission_manager=permissions, memory_store=store) == [{"id": memory_id, "fact": "My preferred editor is Vim."}]
    delete_memory(memory_id, permission_manager=permissions, memory_store=store)
    assert store.list_all() == []
