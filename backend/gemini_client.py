import os
import google.generativeai as genai
from dotenv import load_dotenv

# Load .env variables
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

# Default to a stable model if user has not set one
MODEL_NAME = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash-lite")

if not API_KEY:
    raise RuntimeError("Missing GEMINI_API_KEY in .env")

# Configure client
genai.configure(api_key=API_KEY)


def call_gemini(prompt, max_output_tokens=2500, temperature=0.0):
    """
    Calls Gemini model and returns STRICT JSON using JSON mode.
    Ensures no broken output like: {"label":"others",
    """

    model = genai.GenerativeModel(
        model_name=MODEL_NAME
    )

    try:
        response = model.generate_content(
            prompt,
            generation_config={
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "response_mime_type": "application/json"  
            }
        )

        # response.text ALWAYS returns pure JSON now
        return response.text

    except Exception as e:
        print("Gemini API Error:", e)
        return "{}"   # safe fallback