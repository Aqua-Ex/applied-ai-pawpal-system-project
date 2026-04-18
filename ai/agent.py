import json
import os
import time

from google import genai
from google.genai import types
from google.genai.errors import ServerError
from dotenv import load_dotenv

load_dotenv()

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

_client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))


def _generate_with_retry(model, contents, config=None, max_retries=3):
    """Call generate_content with exponential backoff on 503 overload errors."""
    for attempt in range(max_retries):
        try:
            if config:
                return _client.models.generate_content(
                    model=model, contents=contents, config=config
                )
            return _client.models.generate_content(model=model, contents=contents)
        except ServerError as e:
            if e.code == 503 and attempt < max_retries - 1:
                wait = 2 ** attempt  # 1s, 2s, 4s
                time.sleep(wait)
                continue
            raise

TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="get_pet_info",
        description="Get full details about the pet including all tasks and their status.",
        parameters={"type": "object", "properties": {}},
    ),
    types.FunctionDeclaration(
        name="get_overdue_tasks",
        description="Get all tasks that are overdue or have never been done.",
        parameters={"type": "object", "properties": {}},
    ),
    types.FunctionDeclaration(
        name="get_incomplete_tasks",
        description="Get all tasks that have not yet been completed.",
        parameters={"type": "object", "properties": {}},
    ),
    types.FunctionDeclaration(
        name="mark_task_done",
        description="Mark a specific task as completed right now.",
        parameters={
            "type": "object",
            "properties": {
                "task_title": {
                    "type": "string",
                    "description": "The exact title of the task to mark as done.",
                }
            },
            "required": ["task_title"],
        },
    ),
]

CARE_TOOL = types.Tool(function_declarations=TOOL_DECLARATIONS)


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
    """AI care assistant: RAG-grounded chat + agentic care planning via Gemini."""

    def __init__(self, rag_system, guardrails):
        self.rag = rag_system
        self.guardrails = guardrails

    def _build_system(self, pet, rag_context: str) -> str:
        return (
            f"You are PawPal+, a knowledgeable and caring pet care assistant.\n"
            f"Pet: {pet.name} ({pet.species or 'unknown species'}), "
            f"{len(pet.tasks)} tasks registered.\n\n"
            f"{rag_context}\n"
            f"Use the knowledge above to give specific, practical advice. "
            f"Be concise but thorough. If the question involves medical concerns, "
            f"remind the owner to consult their veterinarian."
        )

    def chat(self, pet, user_message: str) -> str:
        """Single-turn RAG-grounded chat about a pet."""
        rag_context = self.rag.format_context(user_message)
        system = self._build_system(pet, rag_context)

        response = _generate_with_retry(
            MODEL,
            user_message,
            config=types.GenerateContentConfig(system_instruction=system),
        )
        raw_text = response.text

        final_text, injected = self.guardrails.inject_disclaimer(raw_text, user_message)
        tokens = getattr(getattr(response, "usage_metadata", None), "total_token_count", 0)
        self.guardrails.log_ai_call(
            prompt=user_message,
            response=raw_text,
            model=MODEL,
            tokens_used=tokens,
            call_type="chat",
            disclaimer_injected=injected,
            rag_chunks_used=len(self.rag.retrieve(user_message)),
        )
        return final_text

    def run_care_plan(self, pet, owner=None) -> dict:
        """
        Agentic loop: Gemini calls tools to inspect the pet, proposes a care plan,
        then self-verifies it against the knowledge base.
        """
        rag_context = self.rag.format_context("pet care schedule overdue tasks priority")
        system = (
            f"You are an expert pet care planner agent.\n{rag_context}\n"
            f"Use tools to inspect {pet.name}'s tasks, identify what is overdue, "
            f"and produce a clear, prioritized care action plan."
        )
        initial_message = (
            f"Analyze the care needs for {pet.name} and create a prioritized action plan. "
            f"Start by checking the pet's info and overdue tasks, then recommend what the "
            f"owner should do today and this week. Be specific and practical."
        )

        contents = [
            types.Content(role="user", parts=[types.Part(text=initial_message)])
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[CARE_TOOL],
        )

        reasoning_steps = []
        final_plan = ""
        last_tokens = 0

        # Agentic tool loop
        while True:
            response = _generate_with_retry(MODEL, contents, config=config)

            # Add assistant turn to history
            contents.append(response.candidates[0].content)

            has_function_call = False
            tool_response_parts = []

            for part in response.candidates[0].content.parts:
                fc = getattr(part, "function_call", None)
                if fc and fc.name:
                    has_function_call = True
                    tool_input = dict(fc.args) if fc.args else {}
                    result_text = self._execute_tool(fc.name, tool_input, pet)
                    reasoning_steps.append(
                        f"**Tool:** `{fc.name}` → {result_text[:120]}..."
                    )
                    tool_response_parts.append(
                        types.Part(
                            function_response=types.FunctionResponse(
                                name=fc.name,
                                response={"result": result_text},
                            )
                        )
                    )

            if has_function_call:
                contents.append(
                    types.Content(role="user", parts=tool_response_parts)
                )
            else:
                final_plan = response.text or ""
                last_tokens = getattr(
                    getattr(response, "usage_metadata", None), "total_token_count", 0
                )
                break

        verified_plan, verified, verification_note = self._self_verify(pet, final_plan)

        self.guardrails.log_ai_call(
            prompt=initial_message,
            response=final_plan,
            model=MODEL,
            tokens_used=last_tokens,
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
            incomplete = (
                pet.get_incomplete_tasks()
                if hasattr(pet, "get_incomplete_tasks")
                else []
            )
            if not incomplete:
                return "All tasks are completed."
            return json.dumps([_serialize_task(t) for t in incomplete], indent=2)

        if tool_name == "mark_task_done":
            title = tool_input.get("task_title", "")
            success = (
                pet.mark_task_complete(title)
                if hasattr(pet, "mark_task_complete")
                else False
            )
            return f"Marked '{title}' as done." if success else f"Task '{title}' not found."

        return f"Unknown tool: {tool_name}"

    def _self_verify(self, pet, plan: str) -> tuple[str, bool, str]:
        """Ask Gemini to review the plan against pet care best practices."""
        rag_context = self.rag.format_context("pet care best practices schedule safety")
        verify_prompt = (
            f"Review this care plan for {pet.name}:\n\n{plan}\n\n"
            f"Compare it against these guidelines:\n{rag_context}\n\n"
            f"Start your reply with YES if the plan is sound, or NO if it needs revision. "
            f"Then briefly explain and provide an improved version if needed."
        )
        try:
            response = _generate_with_retry(MODEL, verify_prompt)
            verify_text = response.text or ""
            tokens = getattr(
                getattr(response, "usage_metadata", None), "total_token_count", 0
            )
            self.guardrails.log_ai_call(
                prompt=verify_prompt[:200],
                response=verify_text,
                model=MODEL,
                tokens_used=tokens,
                call_type="verify",
                rag_chunks_used=3,
            )
        except ServerError:
            # Verification unavailable due to server overload — skip gracefully
            return plan, False, "Verification skipped: Gemini is temporarily overloaded. The plan above was generated successfully."

        verified = verify_text.strip().upper().startswith("YES")
        refined = plan
        if not verified:
            lines = verify_text.split("\n")
            if len(lines) > 2:
                refined = "\n".join(lines[2:]).strip() or plan

        return refined, verified, verify_text[:300]
