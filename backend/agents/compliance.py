import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/compliance.txt").read_text()

def analyze_compliance(clause_text, cases_json):
    prompt = PROMPT \
        .replace("<<<CLAUSE_TEXT>>>", clause_text) \
        .replace("<<<CASES_JSON>>>", json.dumps(cases_json, ensure_ascii=False))

    # Gemini response object
    resp = call_gemini(prompt, temperature=0.0, max_output_tokens=600)

    # Extract text safely
    raw_text = resp.get("text", "") if isinstance(resp, dict) else str(resp)

    # Try to locate JSON in the output
    try:
        start = raw_text.index("{")
        json_str = raw_text[start:]
        return json.loads(json_str)

    except Exception as e:
        print("⚠️ compliance.py JSON parse error:", e)
        print("Raw Gemini output:", raw_text)

        # Default fallback structure
        return {
            "risk_level": "Medium",
            "provisions": [],
            "explanation": [],
            "suggested_fix": "",
            "certainty": 0.3,
            "citation_needed": True
        }
