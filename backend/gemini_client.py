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

genai.configure(api_key=API_KEY)


def call_gemini(prompt, max_output_tokens=2500, temperature=0.0):
    """Generic Gemini call with fallback"""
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
        if not hasattr(response, "text") or not response.text:
            return "{}"
        return response.text
    except Exception as e:
        print("Gemini API Error:", e)
        return "{}"


def safe_call_gemini(prompt, max_output_tokens=2500, temperature=0.0):
    """Always returns a dict, never None"""
    try:
        resp_text = call_gemini(prompt, max_output_tokens=max_output_tokens, temperature=temperature)
        try:
            return json.loads(resp_text)
        except Exception:
            return {"error": "Failed to parse Gemini response", "raw_text": resp_text}
    except Exception as e:
        return {"error": f"Gemini API call failed: {str(e)}", "raw_text": ""}


def call_gemini_for_clause(clause_text, max_output_tokens=2500, temperature=0.0):
    """Returns a dict with clause analysis"""
    prompt = f"""
Analyze the following contract clause for potential risk. 
Return JSON exactly in this format:
{{
    "clause_text": "...",
    "risk_label": "High/Medium/Low/Other",
    "risk_reason": "Explain why this clause is risky or safe"
}}

Clause: "{clause_text}"
"""
    parsed = safe_call_gemini(prompt, max_output_tokens=max_output_tokens, temperature=temperature)
    if not isinstance(parsed, dict):
        parsed = {
            "clause_text": clause_text,
            "risk_label": "unknown",
            "risk_reason": "Gemini response invalid"
        }
    # Ensure all keys exist
    parsed.setdefault("clause_text", clause_text)
    parsed.setdefault("risk_label", "unknown")
    parsed.setdefault("risk_reason", "unknown")
    return parsed


def split_into_clauses(document_text):
    return [clause.strip() for clause in document_text.split("\n") if clause.strip()]
