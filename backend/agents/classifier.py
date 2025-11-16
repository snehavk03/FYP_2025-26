import json, pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/classification.txt").read_text()

def classify_clause(text):
    prompt = PROMPT.replace("<<<CLAUSE_TEXT>>>", text)
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=300)

    try:
        start = raw.find("{")
        parsed = json.loads(raw[start:])
        return {
            "label": parsed.get("label", "others"),
            "confidence": float(parsed.get("confidence", 0.0)),
            "reason": parsed.get("reason", "")
        }
    except Exception:
        return {
            "label": "others",
            "confidence": 0.3,
            "reason": "fallback"
        }
