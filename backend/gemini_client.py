# backend/gemini_client.py
import os
import time
import google.generativeai as genai

# ===========================================================
# Load API Key
# ===========================================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError("Missing GEMINI_API_KEY or GOOGLE_API_KEY environment variable.")

genai.configure(api_key=GEMINI_API_KEY)

DEFAULT_MODEL = "gemini-2.5-flash"   # SAFE, supported model


# ===========================================================
# Extract text from Gemini response safely
# ===========================================================
def _extract_text_from_response(resp):
    """
    Safely extract text from Gemini responses.
    Avoids .text quick accessor because it crashes when no text parts exist.
    """
    if not resp:
        return ""

    # New SDK: resp.candidates[0].content.parts
    try:
        if hasattr(resp, "candidates") and resp.candidates:
            parts = resp.candidates[0].content.parts
            text = ""
            for p in parts:
                if hasattr(p, "text"):
                    text += p.text
            return text.strip()
    except Exception:
        pass

    # Fallback for older SDKs
    try:
        return str(resp)
    except:
        return ""


# ===========================================================
# Call Gemini with retries + safe fallback
# ===========================================================
def call_gemini(prompt, temperature=0.2, max_output_tokens=1000,
                model_name=DEFAULT_MODEL, retries=3):

    for attempt in range(1, retries + 1):
        try:
            model = genai.GenerativeModel(model_name)

            resp = model.generate_content(
                prompt,
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_output_tokens,
                },
            )

            text = _extract_text_from_response(resp)

            if text:
                return text

            print(f"⚠ Gemini returned empty text (attempt {attempt}).")
            # sleep to avoid rate issues
            time.sleep(1)

        except Exception as e:
            print(f"Gemini call failed on attempt {attempt}: {e}")
            time.sleep(1)

    # Final fallback → empty output → clause extractor will use local logic
    print("❌ Gemini call failed completely. Returning empty string.")
    return ""
