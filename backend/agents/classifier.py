# backend/agents/classifier.py
import json
import pathlib
from typing import Dict
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/classification.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "Task: classify clause. Return JSON. Clause: <<>>"

def _extract_json(raw: str):
    if not isinstance(raw, str):
        raw = str(raw)
    # find first brace
    start = raw.find("{")
    if start == -1:
        return None
    try:
        return json.loads(raw[start:])
    except Exception:
        # try entire string
        try:
            return json.loads(raw)
        except Exception:
            return None

def classify_clause(text: str) -> Dict:
    prompt = PROMPT.replace("<<>>", text)
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=300)
    parsed = _extract_json(raw)
    if parsed and isinstance(parsed, dict):
        # Ensure fields exist
        return {
            "label": parsed.get("label", "others"),
            "confidence": float(parsed.get("confidence", 0.0) or 0.0),
            "reason": parsed.get("reason", "") or ""
        }
    # fallback: return low-confidence others
    return {"label": "others", "confidence": 0.2, "reason": "fallback - model output not parsed"}
