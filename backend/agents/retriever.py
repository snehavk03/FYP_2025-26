import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/retrieval.txt").read_text()

def retrieve_cases_for_clause(text):
    prompt = PROMPT.replace("<<<CLAUSE_TEXT>>>", text)

    raw = call_gemini(prompt)   # raw = JSON string

    try:
        data = json.loads(raw)  # convert JSON string → dict
        # expecting: {"cases":[ ... ]}
        return data.get("cases", [])
    except Exception as e:
        print("Retriever JSON error:", e)
        return []
