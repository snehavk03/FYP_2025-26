# backend/agents/clause_extractor.py
import re
import json
import pathlib
from typing import List, Dict
from backend.gemini_client import call_gemini

PROMPT_PATH = pathlib.Path("prompts/clause_extraction.txt")
PROMPT = PROMPT_PATH.read_text() if PROMPT_PATH.exists() else "Split input into clauses. Input: <<>>"

def _extract_json(raw: str):
    if not isinstance(raw, str):
        raw = str(raw)

    start = raw.find("[")
    if start == -1:
        start = raw.find("{")
    if start == -1:
        return None

    try:
        return json.loads(raw[start:])
    except:
        try:
            return json.loads(raw)
        except:
            return None


# -----------------------------------------------------------------
# **ROBUST LOCAL PARAGRAPH + HEADING EXTRACTOR (NO GEMINI REQUIRED)**
# -----------------------------------------------------------------
def _local_clause_extractor(text: str) -> List[Dict]:
    if not text or len(text.strip()) == 0:
        return []

    text = text.replace("\r", "\n")

    # Split paragraphs robustly
    raw_paras = re.split(r"\n\s*\n", text)
    clauses = []
    cid = 1

    for p in raw_paras:
        clean = p.strip()

        if len(clean) < 40:
            continue

        # Flexible heading match
        heading_match = re.match(
            r"^\s*(\d+\.|\d+\)|[A-Za-z][A-Za-z ]{2,40}:?)", clean
        )

        heading = ""
        body = clean

        if heading_match:
            heading = heading_match.group(0).strip()
            body = clean[len(heading):].strip()

        clauses.append({
            "clause_id": cid,
            "heading": heading,
            "text": body
        })
        cid += 1

    return clauses



# -----------------------------------------------------------------
# Main function: try Gemini → fallback to strong local extractor
# -----------------------------------------------------------------
def extract_clauses_from_text(text: str) -> List[Dict]:
    if not text:
        return []

    # --------------------------
    # 1. Try Gemini extraction
    # --------------------------
    try:
        prompt = PROMPT.replace("<<>>", text[:15000])
        raw = call_gemini(prompt, temperature=0.0, max_output_tokens=1500)
        parsed = _extract_json(raw)

        if isinstance(parsed, list) and len(parsed) > 0:
            out = []
            cid = 1
            for item in parsed:
                try:
                    heading = item.get("heading", "")
                    body = item.get("text", "")
                except:
                    heading = ""
                    body = str(item)

                out.append({
                    "clause_id": cid,
                    "heading": heading.strip(),
                    "text": body.strip()
                })
                cid += 1

            # If Gemini returned empty values → fallback
            if len(out) > 0 and any(cl["text"] for cl in out):
                return out

    except Exception:
        pass  # Gemini failed → fallback

    # --------------------------
    # 2. Fallback: Local extractor
    # --------------------------
    return _local_clause_extractor(text)
