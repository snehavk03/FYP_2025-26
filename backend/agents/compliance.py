# backend/agents/compliance.py
import json
import pathlib
from typing import Dict, Any
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/compliance.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "Analyze compliance: Clause: <<>> Cases: <<>>"

def _extract_json(raw: str):
    if not isinstance(raw, str):
        raw = str(raw)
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

def analyze_compliance(clause_text: str, cases: list = None) -> Dict[str, Any]:
    cases_json = json.dumps(cases or [], ensure_ascii=False)
    prompt = PROMPT.replace("<<>>", clause_text) if "<<" in PROMPT and PROMPT.count("<<") == 1 else PROMPT
    # The prompt file uses two placeholders in your repo; safe replace:
    prompt = prompt.replace("<<>>", clause_text, 1)
    prompt = prompt.replace("<<>>", cases_json, 1)
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=500)
    parsed = _extract_json(raw)
    if isinstance(parsed, dict):
        # ensure keys exist
        return {
            "risk_level": parsed.get("risk_level", "Medium"),
            "provisions": parsed.get("provisions", []) or [],
            "explanation": parsed.get("explanation", []) or [],
            "suggested_fix": parsed.get("suggested_fix", "") or "",
            "certainty": float(parsed.get("certainty", 0.0) or 0.0),
            "citation_needed": bool(parsed.get("citation_needed", True))
        }
    # fallback minimal structure
    return {"risk_level": "Medium", "provisions": [], "explanation": ["No automated compliance output"], "suggested_fix": "", "certainty": 0.3, "citation_needed": True}
