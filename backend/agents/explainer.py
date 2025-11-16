# backend/agents/explainer.py
import json, pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/explainability.txt").read_text()

def explain_clause(clause_text, compliance_or_label):
    """
    compliance_or_label: either a dict (compliance JSON) or a string label.
    Returns parsed JSON explainability or fallback.
    """
    # Normalize the second argument into a JSON string for the prompt
    if isinstance(compliance_or_label, dict):
        comp_str = json.dumps(compliance_or_label)
    else:
        comp_str = json.dumps({"label": str(compliance_or_label)})

    prompt = PROMPT.replace("<<<CLAUSE_TEXT>>>", clause_text).replace("<<<COMPLIANCE_JSON>>>", comp_str)
    raw = call_gemini(prompt, max_output_tokens=400, temperature=0.0)

    try:
        start = raw.find('{')
        parsed = json.loads(raw[start:]) if start != -1 else json.loads(raw)
        return parsed
    except Exception:
        return {"headline": "Explanation not available", "bullets": [], "one_line_summary": ""}
