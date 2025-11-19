# backend/agents/report_generator.py
import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/report_generation.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "Write full HTML report. <<>>"

def generate_report_html(analysis_payload: dict) -> str:
    payload = json.dumps(analysis_payload, ensure_ascii=False)
    prompt = PROMPT.replace("<<>>", payload)
    raw = call_gemini(prompt, temperature=0.0, max_output_tokens=1500)
    # we expect HTML string; return raw (but strip minor wrappers)
    return raw
