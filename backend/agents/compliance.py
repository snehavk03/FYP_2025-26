import json, pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/compliance.txt").read_text()

def analyze_compliance(clause_text, cases_json):
    prompt = PROMPT.replace("<<<CLAUSE_TEXT>>>", clause_text)
    prompt = prompt.replace("<<<CASES_JSON>>>", json.dumps(cases_json))

    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=400)

    try:
        start = raw.find("{")
        return json.loads(raw[start:])
    except:
        return {
            "risk_level": "Medium",
            "provisions": [],
            "explanation": [],
            "suggested_fix": "",
            "certainty": 0.3,
            "citation_needed": True
        }
