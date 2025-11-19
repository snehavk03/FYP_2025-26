# backend/agents/retriever.py
import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/retrieval.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "Retrieve relevant cases for: <<>>"

def _extract_json(raw: str):
    if not isinstance(raw, str):
        raw = str(raw)
    start = raw.find("[")
    if start == -1:
        start = raw.find("{")
    if start == -1:
        return None
    try:
        return json.loads(raw[start:])
    except Exception:
        try:
            return json.loads(raw)
        except Exception:
            return None

def retrieve_cases_for_clause(text: str):
    prompt = PROMPT.replace("<<>>", text[:8000])
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=500)
    parsed = _extract_json(raw)
    if isinstance(parsed, dict):
        # if returned an object with "cases"
        return parsed.get("cases", [])
    if isinstance(parsed, list):
        return parsed
    # fallback small heuristic (empty list)
    return []
