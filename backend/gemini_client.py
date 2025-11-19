import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

# Load .env variables
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash-lite")

if not API_KEY:
    raise RuntimeError("Missing GEMINI_API_KEY in .env")

# Configure Gemini client
genai.configure(api_key=API_KEY)


# ---------------- GEMINI CALL ----------------
def call_gemini(prompt, max_output_tokens=2500, temperature=0.0):
    """
    Calls Gemini model and returns response.text (JSON string).
    """
    model = genai.GenerativeModel(model_name=MODEL_NAME)

    try:
        response = model.generate_content(
            prompt,
            generation_config={
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "response_mime_type": "application/json"
            }
        )
        return response.text

    except Exception as e:
        print("Gemini API Error:", e)
        return "{}"  # safe fallback


# ---------------- CLAUSE ANALYSIS ----------------
def call_gemini_for_clause(clause_text, max_output_tokens=2500, temperature=0.0):
    """
    Analyze a single clause for risk and return structured JSON.
    Output format:
    {
        "clause_text": "...",
        "risk_label": "...",
        "risk_reason": "..."
    }
    """
    prompt = f"""
    Analyze the following contract clause for potential risk. 
    Return JSON **exactly** in this format:
    {{
        "clause_text": "...",
        "risk_label": "...",
        "risk_reason": "..."
    }}

    Clause: "{clause_text}"
    """
    return call_gemini(prompt, max_output_tokens=max_output_tokens, temperature=temperature)


# ---------------- AGREEMENT CHUNKING ----------------
def split_into_clauses(document_text):
    """
    Splits text into clauses for individual analysis.
    Adjust splitting logic depending on numbering format in your contracts.
    """
    # Simple split by newlines or numbered clauses
    clauses = [clause.strip() for clause in document_text.split("\n") if clause.strip()]
    return clauses


# ---------------- ANALYZE FULL AGREEMENT ----------------
def analyze_agreement(document_text):
    """
    Analyze all clauses in the agreement and return a list of results:
    [
        {"clause_text": "...", "risk_label": "...", "risk_reason": "..."},
        ...
    ]
    """
    results = []

    for clause in split_into_clauses(document_text):
        response_text = call_gemini_for_clause(clause)
        try:
            parsed = json.loads(response_text)
            results.append(parsed)
        except Exception as e:
            print("Error parsing Gemini response:", e)
            results.append({
                "clause_text": clause,
                "risk_label": "unknown",
                "risk_reason": "Failed to parse response"
            })

    return results
