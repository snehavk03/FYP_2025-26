import pathlib
import json
from backend.gemini_client import call_gemini

RISK_PROMPT = pathlib.Path("prompts/risk.txt").read_text()

def quick_risk(clause_text):
    prompt = RISK_PROMPT.replace("<<<CLAUSE_TEXT>>>", clause_text)
    raw = call_gemini(prompt)
    try:
        return json.loads(raw)["risk"]
    except:
        return "Medium"
