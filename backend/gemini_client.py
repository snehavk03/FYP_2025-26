import os
import google.generativeai as genai
from dotenv import load_dotenv

# Load .env variables
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

if not API_KEY:
    raise RuntimeError("Missing GEMINI_API_KEY in .env")

# Configure client
genai.configure(api_key=API_KEY)

def call_gemini(prompt, max_output_tokens=800, temperature=0.0):
    """
    Calls Gemini LLM and returns clean text output.
    """
    model = genai.GenerativeModel(model_name=MODEL_NAME)

    response = model.generate_content(
        prompt,
        generation_config={
            "temperature": temperature,
            "max_output_tokens": max_output_tokens
        }
    )

    # Safely extract text
    try:
        return response.text
    except:
        return ""
