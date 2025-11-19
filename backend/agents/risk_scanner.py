import json, pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/risk.txt").read_text()

def quick_risk_batch(clauses, batch_size=30):
    """
    clauses: list of {clause_id, text}
    returns: dict {clause_id: risk}
    """

    results = {}

    # Process in batches (30-safe for Gemini context)
    for i in range(0, len(clauses), batch_size):
        batch = clauses[i:i + batch_size]

        prompt_clauses = json.dumps(batch, indent=2)
        prompt = PROMPT.replace("<<<CLAUSE_LIST>>>", prompt_clauses)

        raw = call_gemini(prompt, temperature=0.0, max_output_tokens=600)

        try:
            start = raw.find("[")
            parsed = json.loads(raw[start:])
        except:
            parsed = []

        for item in parsed:
            cid = item.get("clause_id")
            risk = item.get("risk", "Medium")
            results[str(cid)] = risk

    return results
