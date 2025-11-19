# backend/agents/explainer.py
import json
import pathlib
from typing import Dict
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/explainability.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "<<>>"

def _extract_json(raw: str):
    if not isinstance(raw, str):
        raw = str(raw)
    # prefer object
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

def explain_clause(clause_text: str, context: dict = None) -> Dict:
    # Your prompt file was simple 'Explain simply. <<>> <<>>'
    context_str = json.dumps(context or {}, ensure_ascii=False)
    prompt = PROMPT.replace("<<>>", clause_text, 1).replace("<<>>", context_str, 1) if PROMPT.count("<<>>")>=2 else PROMPT.replace("<<>>", clause_text)
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=400)
    parsed = _extract_json(raw)
    if isinstance(parsed, dict):
        return parsed
    # fallback simple explanation object
    return {"one_line_summary": clause_text[:200], "bullets": [], "advice": []}
