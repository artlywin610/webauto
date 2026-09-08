"""Core conversation state; interfaces should depend on this, not on Ollama directly."""

from __future__ import annotations

from jarvis.core.llm import TokenHandler, query_llm_turn
from jarvis.core.conversation import ConversationStore
from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionManager
from jarvis.tools.memory import recall_memory
from jarvis.core.tools import ToolRegistry


SYSTEM_PROMPT = (
    "You are a helpful local personal assistant. Be concise, honest about uncertainty, "
    "and do not claim to have performed actions you have not performed."
)


class ChatAgent:
    """In-memory chat coordinator for Stage 2; persistence arrives in Stage 5."""

    def __init__(
        self,
        conversation_store: ConversationStore | None = None,
        memory_store: MemoryStore | None = None,
        permission_manager: PermissionManager | None = None,
        session_id: str = "default",
        tool_registry: ToolRegistry | None = None,
        max_tool_steps: int = 7,
    ) -> None:
        self._history: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.conversation_store = conversation_store
        self.memory_store = memory_store
        self.permission_manager = permission_manager
        self.session_id = session_id
        self.tool_registry = tool_registry
        self.max_tool_steps = max_tool_steps

    def respond(self, user_message: str, on_token: TokenHandler | None = None) -> str:
        """Get one streamed assistant response and retain it in the session history."""
        if self.conversation_store:
            self.conversation_store.append("user", user_message, self.session_id)
        context = list(self._history)
        if self.memory_store and self.permission_manager:
            facts = recall_memory(
                user_message, permission_manager=self.permission_manager, memory_store=self.memory_store
            )
            if facts:
                rendered_facts = "\n".join(f"- {fact['fact']}" for fact in facts)
                context.append({"role": "system", "content": f"Relevant saved memories:\n{rendered_facts}"})
        if self.tool_registry:
            reply = self._respond_with_tools(user_message, context, on_token)
        else:
            reply = query_llm_turn(user_message, context=context, tools=[], on_token=on_token).content
        self._history.extend(
            [
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": reply},
            ]
        )
        if self.conversation_store:
            self.conversation_store.append("assistant", reply, self.session_id)
        return reply

    def _respond_with_tools(
        self, user_message: str, context: list[dict[str, str]], on_token: TokenHandler | None
    ) -> str:
        """Run native Ollama tool calls until it answers or reaches a safe limit."""
        messages: list[dict[str, object]] = list(context)
        for _ in range(self.max_tool_steps):
            turn = query_llm_turn(user_message, context=messages, tools=self.tool_registry.schemas(), on_token=on_token)
            if not turn.tool_calls:
                return turn.content
            messages.append({"role": "assistant", "content": turn.content, "tool_calls": turn.tool_calls})
            for call in turn.tool_calls:
                function = call["function"]
                output = self.tool_registry.execute(function["name"], function.get("arguments", {}))
                messages.append({"role": "tool", "tool_name": function["name"], "content": output})
            user_message = "Continue using the tool results above. Answer the user when you have enough information."
        return "I stopped after reaching the configured tool-step limit to keep this request safe."
