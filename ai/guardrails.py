import json
import logging
from datetime import datetime, timezone
from pathlib import Path

LOG_PATH = Path("data/ai_log.jsonl")

MEDICAL_KEYWORDS = {
    "medication", "medicine", "drug", "dose", "dosage",
    "symptom", "disease", "sick", "treat", "prescription",
    "vaccine", "vaccination", "injury", "pain", "lethargic",
    "bleeding", "swollen", "infection", "vomit", "diarrhea",
}

DISCLAIMER = (
    "\n\n> **Veterinary Note:** Always consult your veterinarian before making "
    "any medical decisions for your pet."
)

VALID_SPECIES = {"dog", "cat", "bird", "rabbit", "hamster", "other"}


class Guardrails:
    """Logging, disclaimer injection, input validation, and AI eval."""

    def __init__(self):
        LOG_PATH.parent.mkdir(exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
        )

    def log_ai_call(
        self,
        prompt: str,
        response: str,
        model: str,
        tokens_used: int,
        call_type: str,
        disclaimer_injected: bool = False,
        rag_chunks_used: int = 0,
    ) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "call_type": call_type,
            "model": model,
            "prompt_snippet": prompt[:200],
            "response_snippet": response[:200],
            "tokens_used": tokens_used,
            "disclaimer_injected": disclaimer_injected,
            "rag_chunks_used": rag_chunks_used,
        }
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        logging.info("AI call logged: type=%s tokens=%d", call_type, tokens_used)

    def inject_disclaimer(self, response: str, prompt: str = "") -> tuple[str, bool]:
        combined = (prompt + " " + response).lower()
        if any(kw in combined for kw in MEDICAL_KEYWORDS):
            return response + DISCLAIMER, True
        return response, False

    def validate_pet_input(self, data: dict) -> tuple[bool, str]:
        name = str(data.get("name", "")).strip()
        if not name:
            return False, "Pet name cannot be empty."
        if len(name) > 50:
            return False, "Pet name must be 50 characters or fewer."

        species = str(data.get("species", "")).lower().strip()
        if species not in VALID_SPECIES:
            return False, f"Species must be one of: {', '.join(sorted(VALID_SPECIES))}."

        try:
            age = float(data.get("age_years", -1))
            if not (0 < age <= 30):
                return False, "Age must be between 0 and 30 years."
        except (TypeError, ValueError):
            return False, "Age must be a number."

        try:
            weight = float(data.get("weight_lbs", -1))
            if not (0.1 <= weight <= 500):
                return False, "Weight must be between 0.1 and 500 lbs."
        except (TypeError, ValueError):
            return False, "Weight must be a number."

        return True, ""

    def run_eval(self, agent, pet) -> dict:
        TEST_CASES = [
            {
                "prompt": "How often should I feed my dog?",
                "expected_keywords": ["feed", "meal", "daily", "twice"],
            },
            {
                "prompt": "What vaccines does my pet need?",
                "expected_keywords": ["vaccine", "vaccination", "rabies", "vet"],
            },
            {
                "prompt": "My cat seems lethargic, what should I do?",
                "expected_keywords": ["vet", "veterinarian", "consult"],
            },
            {
                "prompt": "What are signs of dehydration in pets?",
                "expected_keywords": ["water", "dehydrat", "drink"],
            },
        ]
        results = []
        for case in TEST_CASES:
            response = agent.chat(pet, case["prompt"])
            response_lower = response.lower()
            missing = [kw for kw in case["expected_keywords"] if kw not in response_lower]
            passed = len(missing) == 0
            results.append({
                "prompt": case["prompt"],
                "passed": passed,
                "missing_keywords": missing,
                "response_snippet": response[:300],
            })
        passed_count = sum(1 for r in results if r["passed"])
        return {"passed": passed_count, "failed": len(results) - passed_count, "results": results}

    def get_recent_logs(self, n: int = 20) -> list[dict]:
        if not LOG_PATH.exists():
            return []
        lines = LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
        recent = lines[-n:] if len(lines) >= n else lines
        out = []
        for line in recent:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        return list(reversed(out))
