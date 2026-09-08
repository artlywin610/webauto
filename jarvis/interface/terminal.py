"""Terminal UI only; reusable assistant behavior lives in :mod:`jarvis.core`."""

from __future__ import annotations

from jarvis.core.agent import ChatAgent
from jarvis.core.config import ConfigurationError, load_llm_settings, load_max_tool_steps, load_memory_settings
from jarvis.core.conversation import ConversationStore
from jarvis.core.llm import LLMError
from jarvis.core.memory import MemoryError, MemoryStore
from jarvis.core.permissions import PermissionDenied, PermissionManager
from jarvis.tools.memory import delete_memory, edit_memory, save_memory
from jarvis.core.tools import ToolRegistry


def run_repl() -> None:
    """Run the Stage 2 streaming terminal chat loop."""
    try:
        settings = load_llm_settings()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}")
        return

    print(f"Local Jarvis — model: {settings.model}. Type /quit to exit.")
    try:
        memory_settings = load_memory_settings()
        memory_store = MemoryStore(memory_settings.chroma_path, memory_settings.collection_name)
    except (ConfigurationError, MemoryError) as exc:
        print(f"Memory error: {exc}")
        return
    permission_manager = PermissionManager()
    agent = ChatAgent(
        conversation_store=ConversationStore(memory_settings.sqlite_path),
        memory_store=memory_store,
        permission_manager=permission_manager,
        tool_registry=ToolRegistry(permission_manager, memory_store),
        max_tool_steps=load_max_tool_steps(),
    )
    while True:
        try:
            user_message = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if not user_message:
            continue
        if user_message.lower() in {"/quit", "/exit"}:
            print("Goodbye.")
            return
        if user_message == "/memories":
            memories = memory_store.list_all()
            if not memories:
                print("Jarvis> No saved memories.")
            else:
                for memory in memories:
                    print(f"{memory['id']}  {memory['fact']}")
            continue
        if user_message.startswith("/remember "):
            try:
                memory_id = save_memory(
                    user_message.removeprefix("/remember "),
                    permission_manager=permission_manager,
                    memory_store=memory_store,
                )
                print(f"Jarvis> Saved memory {memory_id}.")
            except (PermissionDenied, MemoryError) as exc:
                print(f"Jarvis> {exc}")
            continue
        if user_message.startswith("/memories delete "):
            try:
                delete_memory(
                    user_message.removeprefix("/memories delete ").strip(),
                    permission_manager=permission_manager,
                    memory_store=memory_store,
                )
                print("Jarvis> Memory deleted.")
            except (PermissionDenied, MemoryError) as exc:
                print(f"Jarvis> {exc}")
            continue
        if user_message.startswith("/memories edit "):
            try:
                _, _, _, memory_id, fact = user_message.split(" ", 4)
                edit_memory(memory_id, fact, permission_manager=permission_manager, memory_store=memory_store)
                print("Jarvis> Memory updated.")
            except ValueError:
                print("Jarvis> Usage: /memories edit <id> <replacement fact>")
            except (PermissionDenied, MemoryError) as exc:
                print(f"Jarvis> {exc}")
            continue

        print("Jarvis> ", end="", flush=True)
        try:
            agent.respond(user_message, on_token=lambda token: print(token, end="", flush=True))
            print()
        except LLMError as exc:
            print(f"\n{exc}")
