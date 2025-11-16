# backend/agents/clause_extractor.py
import re
import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/clause_extraction.txt").read_text()

# Common heading candidates (lowercase) — extend as needed
COMMON_HEADINGS = {
    "termination","confidentiality","payment terms","payment","liability",
    "data protection","indemnity","governing law and jurisdiction",
    "governing law","jurisdiction","notice","arbitration","scope",
    "termination clause","payment terms"
}

HEADING_LINE_RE = re.compile(r'^\s*([A-Za-z][A-Za-z0-9 &,-]{1,60})\s*$')

def detect_headings_and_split(text):
    """
    Split text by lines that look like standalone headings.
    Returns list of (heading, chunk_text).
    """
    lines = text.splitlines()
    parts = []
    current_heading = ""
    buffer_lines = []

    for i, line in enumerate(lines):
        s = line.strip()
        m = HEADING_LINE_RE.match(line)
        # Consider it a heading if line matches regex AND:
        # - next line exists and is not empty (i.e., heading followed by body)
        # - OR the line text is in COMMON_HEADINGS
        next_line = lines[i+1].strip() if i+1 < len(lines) else ""
        is_common = s.lower() in COMMON_HEADINGS
        looks_like_heading = bool(m) and (is_common or (next_line and next_line[0].isupper()) or (s.istitle()))
        if looks_like_heading and buffer_lines:
            # flush buffer as previous clause
            parts.append((current_heading, "\n".join(buffer_lines).strip()))
            buffer_lines = []
            current_heading = s
        elif looks_like_heading and not buffer_lines:
            # start new heading
            current_heading = s
        else:
            buffer_lines.append(line)
    # flush last
    if buffer_lines:
        parts.append((current_heading, "\n".join(buffer_lines).strip()))
    # Remove any empty parts
    out = [(h.strip(), p.strip()) for h, p in parts if p and p.strip()]
    return out

def quick_split(text):
    """
    Try a quick heading-based split. If it returns more than 1 part, use it.
    """
    parts = detect_headings_and_split(text)
    if len(parts) > 1:
        return parts
    # Try numbered-section split as a fallback
    numbered = re.split(r'\n(?=\d+\.\s+)', text)
    cleaned = [p.strip() for p in numbered if p.strip()]
    if len(cleaned) > 1:
        # Try to extract heading from leading lines
        out = []
        for p in cleaned:
            first_line = p.splitlines()[0].strip()
            if re.match(r'^\d+\.\s*(.*)', first_line):
                head = re.sub(r'^\d+\.\s*', '', first_line).strip()
                # remove that first line from text if it was heading
                rest = "\n".join(p.splitlines()[1:]).strip()
                out.append((head, rest if rest else p))
            else:
                out.append(("", p))
        return out
    return []

def extract_clauses_from_text(text: str):
    # 1) try quick split
    parts = quick_split(text)
    if parts and len(parts) > 0:
        clauses = []
        cid = 1
        # For each detected chunk, optionally call Gemini to "clean" short text if desired
        for heading, chunk in parts:
            # prepare small cleaning prompt (optional): trim whitespace, remove repeated newlines
            small_prompt = (
                "System: Clean the following clause text. Return JSON: {\"heading\":\"\",\"text\":\"\"} only.\n\n"
                f"InputChunk:\n{chunk}"
            )
            try:
                resp = call_gemini(small_prompt, max_output_tokens=400, temperature=0.0)
                raw = resp if isinstance(resp, str) else str(resp)
                # try to parse JSON from response
                parsed = None
                try:
                    start = raw.find('{')
                    if start != -1:
                        parsed = json.loads(raw[start:])
                except Exception:
                    parsed = None
                if parsed and isinstance(parsed, dict) and parsed.get("text"):
                    text_clean = parsed.get("text").strip()
                    heading_final = parsed.get("heading", heading).strip() or heading
                else:
                    text_clean = re.sub(r'\n{2,}', '\n\n', chunk).strip()
                    heading_final = heading.strip()
            except Exception:
                # LLM call failed for some reason — fallback to raw chunk
                text_clean = re.sub(r'\n{2,}', '\n\n', chunk).strip()
                heading_final = heading.strip()

            clauses.append({"clause_id": cid, "heading": heading_final, "text": text_clean[:2000]})
            cid += 1
        return clauses

    # 2) fallback to full-document LLM split (use prompt)
    prompt = PROMPT.replace("<<<INPUT_TEXT>>>", text)
    raw = call_gemini(prompt, max_output_tokens=1600, temperature=0.0)
    try:
        start = raw.find('[')
        parsed = json.loads(raw[start:]) if start != -1 else json.loads(raw)
        return parsed
    except Exception:
        # final fallback: naive paragraph split
        paras = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 40]
        return [{"clause_id": i+1, "heading": "", "text": p[:2000]} for i, p in enumerate(paras)]
