import json
import os
from datetime import datetime

import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-sonnet-4-6"

CARE_TOOLS = [
    {
        "name": "get_pet_info",
        "description": "Get full details about the pet including all tasks and their status.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_overdue_tasks",
        "description": "Get all tasks that are overdue or have never been done.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_incomplete_tasks",
        "description": "Get all tasks that have not yet been completed today.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "mark_task_done",
        "description": "Mark a specific task as completed right now.",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_title": {
                    "type": "string",
                    "description": "The exact title of the task to mark as done.",
                }
            },
            "required": ["task_title"],
        },
    },
]


def _serialize_task(task) -> dict:
    return {
        "title": task.title,
        "priority": task.priority.value,
        "duration_minutes": task.duration_minutes,
        "recurrence": task.recurrence.value,
        "required": task.required,
        "last_done": task.last_done.isoformat() if task.last_done else None,
        "is_overdue": task.is_overdue(),
    }


def _serialize_pet(pet) -> dict:
    return {
        "name": pet.name,
        "species": pet.species or "unknown",
        "tasks": [_serialize_task(t) for t in pet.tasks],
    }


class CareAgent:
    """AI care assistant: RAG-grounded chat + agentic care planning."""

    def __init__(self, rag_system, guardrails):
        self.rag = rag_system
        self.guardrails = guardrails
        self.client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    def _build_system_prompt(self, pet, rag_context: str) -> str:
        pet_summary = (
            f"Pet: {pet.name} ({pet.species or 'unknown species'}), "
            f"{len(pet.tasks)} tasks registered."
        )
        return (
            f"You are PawPal+, a knowledgeable and caring pet care assistant.\n"
            f"{pet_summary}\n\n"
            f"{rag_context}\n"
            f"Use the knowledge above to give specific, practical advice. "
            f"Be concise but thorough. If the question involves medical concerns, "
            f"remind the owner to consult their veterinarian."
        )

    def chat(self, pet, user_message: str) -> str:
        """Single-turn RAG-grounded chat about a pet."""
        rag_context = self.rag.format_context(user_message)
        system = self._build_system_prompt(pet, rag_context)

        response = self.client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": user_message}],
        )
        raw_text = response.content[0].text
        final_text, injected = self.guardrails.inject_disclaimer(raw_text, user_message)
        self.guardrails.log_ai_call(
            prompt=user_message,
            response=raw_text,
            model=MODEL,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            call_type="chat",
            disclaimer_injected=injected,
            rag_chunks_used=len(self.rag.retrieve(user_message)),
        )
        return final_text

    def run_care_plan(self, pet, owner=None) -> dict:
        """
        Agentic loop: Claude calls tools to inspect the pet, proposes a care plan,
        then self-verifies it against the knowledge base.
        Returns dict with keys: plan, reasoning_steps, verified, verification_note.
        """
        pet_json = json.dumps(_serialize_pet(pet), indent=2)
        rag_context = self.rag.format_context("pet care schedule overdue tasks priority")
        system = (
            f"You are an expert pet care planner agent.\n{rag_context}\n"
            f"Use tools to inspect the pet's tasks, identify what is overdue, "
            f"and produce a clear, prioritized care action plan."
        )
        initial_message = (
            f"Analyze the care needs for {pet.name} and create a prioritized action plan. "
            f"Start by checking the pet's info and overdue tasks, then recommend what the "
            f"owner should do today and this week. Be specific and practical."
        )

        messages = [{"role": "user", "content": initial_message}]
        reasoning_steps = []
        final_plan = ""

        # Agentic tool loop
        while True:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=2048,
                system=system,
                tools=CARE_TOOLS,
                messages=messages,
            )

            # Collect assistant turn
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                for block in response.content:
                    if hasattr(block, "text"):
                        final_plan = block.text
                break

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    tool_name = block.name
                    tool_input = block.input

                    result_text = self._execute_tool(tool_name, tool_input, pet)
                    reasoning_steps.append(f"**Tool:** `{tool_name}` → {result_text[:120]}...")
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_text,
                    })

                messages.append({"role": "user", "content": tool_results})

        # Self-verification step
        verified_plan, verified, verification_note = self._self_verify(pet, final_plan)

        total_tokens = sum(
            m.get("usage", {}).get("input_tokens", 0) + m.get("usage", {}).get("output_tokens", 0)
            for m in []  # tokens tracked per-call above
        )
        self.guardrails.log_ai_call(
            prompt=initial_message,
            response=final_plan,
            model=MODEL,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            call_type="agent",
            rag_chunks_used=3,
        )

        return {
            "plan": verified_plan,
            "reasoning_steps": reasoning_steps,
            "verified": verified,
            "verification_note": verification_note,
        }

    def _execute_tool(self, tool_name: str, tool_input: dict, pet) -> str:
        if tool_name == "get_pet_info":
            return json.dumps(_serialize_pet(pet), indent=2)

        if tool_name == "get_overdue_tasks":
            overdue = [t for t in pet.tasks if t.is_overdue()]
            if not overdue:
                return "No overdue tasks found."
            return json.dumps([_serialize_task(t) for t in overdue], indent=2)

        if tool_name == "get_incomplete_tasks":
            incomplete = pet.get_incomplete_tasks() if hasattr(pet, "get_incomplete_tasks") else []
            if not incomplete:
                return "All tasks are completed."
            return json.dumps([_serialize_task(t) for t in incomplete], indent=2)

        if tool_name == "mark_task_done":
            title = tool_input.get("task_title", "")
            success = pet.mark_task_complete(title) if hasattr(pet, "mark_task_complete") else False
            if success:
                return f"Marked '{title}' as done."
            return f"Could not find task '{title}'."

        return f"Unknown tool: {tool_name}"

    def _self_verify(self, pet, plan: str) -> tuple[str, bool, str]:
        """Ask Claude to review the plan against pet care best practices."""
        rag_context = self.rag.format_context("pet care best practices schedule safety")
        verify_prompt = (
            f"Review this care plan for {pet.name}:\n\n{plan}\n\n"
            f"Compare it against these guidelines:\n{rag_context}\n\n"
            f"Start your reply with YES if the plan is sound, or NO if it needs revision. "
            f"Then briefly explain and provide an improved version if needed."
        )
        response = self.client.messages.create(
            model=MODEL,
            max_tokens=1024,
            messages=[{"role": "user", "content": verify_prompt}],
        )
        verify_text = response.content[0].text
        verified = verify_text.strip().upper().startswith("YES")

        self.guardrails.log_ai_call(
            prompt=verify_prompt[:200],
            response=verify_text,
            model=MODEL,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            call_type="verify",
            rag_chunks_used=3,
        )

        refined = plan
        if not verified:
            lines = verify_text.split("\n")
            if len(lines) > 2:
                refined = "\n".join(lines[2:]).strip() or plan

        note = verify_text[:300]
        return refined, verified, note
