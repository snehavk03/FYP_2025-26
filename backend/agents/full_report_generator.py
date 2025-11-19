from backend.gemini_client import call_gemini_for_clause

def generate_full_report(clauses):
    """
    Takes a list of clauses (dicts with 'text') and returns completed analyses
    with heading, clause text, and risk reason.
    """
    completed_analyses = []

    for c in clauses:
        clause_text = c.get("text", "")
        try:
            parsed = call_gemini_for_clause(clause_text)

            completed_analyses.append({
                "heading": parsed.get("risk_label", "unknown"),
                "clause": parsed.get("clause_text", clause_text),
                "reason": parsed.get("risk_reason", "")
            })

        except Exception as e:
            completed_analyses.append({
                "heading": "unknown",
                "clause": clause_text,
                "reason": f"Gemini API call failed: {str(e)}"
            })

    return completed_analyses
