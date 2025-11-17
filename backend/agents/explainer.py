# backend/agents/explainer.py

import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/explainability.txt").read_text()

def explain_clause(clause_text, compliance_or_label):
    """
    compliance_or_label:
        - dict (compliance analysis JSON)
        - string (label from classifier)

    Returns safe parsed JSON or fallback explanation.
    """

    # Normalize second argument into JSON text
    if isinstance(compliance_or_label, dict):
        comp_str = json.dumps(compliance_or_label, ensure_ascii=False)
    else:
        comp_str = json.dumps({"label": str(compliance_or_label)}, ensure_ascii=False)

    # Build prompt
    prompt = (
        PROMPT
        .replace("<<<CLAUSE_TEXT>>>", clause_text)
        .replace("<<<COMPLIANCE_JSON>>>", comp_str)
    )

    # Call Gemini
    resp = call_gemini(prompt, max_output_tokens=400, temperature=0.0)

    # Extract model text safely
    raw_text = resp.get("text", "") if isinstance(resp, dict) else str(resp)

    # Try parsing JSON
    try:
        start = raw_text.index("{")  # safer than find(), throws exception on failure
        json_str = raw_text[start:]
        return json.loads(json_str)

    except Exception as e:
        print("⚠️ explainer.py JSON parsing error:", e)
        print("Raw model output:", raw_text)

        # Safe fallback
        return {
            "headline": "Explanation not available",
            "bullets": [],
            "one_line_summary": ""
        }
