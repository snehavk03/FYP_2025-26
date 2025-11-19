# backend/agents/clause_extractor.py
import re
import json
import pathlib
from backend.gemini_client import call_gemini

PROMPT = pathlib.Path("prompts/clause_extraction.txt").read_text()

COMMON_HEADINGS = {
    "termination","confidentiality","payment terms","payment","liability",
    "data protection","indemnity","governing law and jurisdiction",
    "governing law","jurisdiction","notice","arbitration","scope",
    "termination clause","payment terms"
}

HEADING_LINE_RE = re.compile(r'^\s*([A-Za-z][A-Za-z0-9 &,-]{1,60})\s*$')


def detect_headings_and_split(text):
    lines = text.splitlines()
    parts = []
    current_heading = ""
    buffer_lines = []

    for i, line in enumerate(lines):
        s = line.strip()
        m = HEADING_LINE_RE.match(line)
        next_line = lines[i+1].strip() if i+1 < len(lines) else ""

        is_common = s.lower() in COMMON_HEADINGS
        looks_like_heading = bool(m) and (
            is_common
            or (next_line and next_line[0].isupper())
            or s.istitle()
        )

        if looks_like_heading and buffer_lines:
            parts.append((current_heading, "\n".join(buffer_lines).strip()))
            buffer_lines = []
            current_heading = s

        elif looks_like_heading:
            current_heading = s

        else:
            buffer_lines.append(line)

    if buffer_lines:
        parts.append((current_heading, "\n".join(buffer_lines).strip()))

    return [(h.strip(), p.strip()) for h, p in parts if p.strip()]


def quick_split(text):
    parts = detect_headings_and_split(text)
    if len(parts) > 1:
        return parts

    # fallback: numbered splits
    numbered = re.split(r'\n(?=\d+\.\s+)', text)
    cleaned = [p.strip() for p in numbered if p.strip()]
    if len(cleaned) > 1:
        out = []
        for p in cleaned:
            first = p.splitlines()[0]
            m = re.match(r'^\d+\.\s*(.*)', first)
            if m:
                head = m.group(1).strip()
                rest = "\n".join(p.splitlines()[1:]).strip()
                out.append((head, rest if rest else p))
            else:
                out.append(("", p))
        return out

    return []


def extract_clauses_from_text(text: str):
    # 1) Try local quick split
    parts = quick_split(text)

    if parts:
        # Ask Gemini to clean ALL clauses in one go:
        clauses_payload = [
            {"heading": h, "text": p}
            for (h, p) in parts
        ]

        batch_prompt = (
            "System: Clean the following clauses. "
            "Return EXACT JSON list format:\n"
            "[{\"heading\":\"...\",\"text\":\"...\"}, ...]\n\n"
            f"CLAUSES_JSON:\n{json.dumps(clauses_payload)}"
        )

        try:
            raw = call_gemini(batch_prompt, max_output_tokens=1600, temperature=0.0)
            start = raw.find("[")
            parsed = json.loads(raw[start:]) if start != -1 else json.loads(raw)
        except Exception:
            # fallback: no cleaning; just pass raw parts
            parsed = [{"heading": h, "text": p} for (h, p) in parts]

        # Add clause_id
        out = []
        for i, c in enumerate(parsed, start=1):
            out.append({
                "clause_id": i,
                "heading": c.get("heading", "").strip(),
                "text": c.get("text", "").strip()[:2000]
            })

        return out

    # 2) fallback: full-document LLM split
    prompt = PROMPT.replace("<<<INPUT_TEXT>>>", text)
    raw = call_gemini(prompt, max_output_tokens=1600, temperature=0.0)

    try:
        start = raw.find("[")
        parsed = json.loads(raw[start:]) if start != -1 else json.loads(raw)
        return parsed
    except:
        # final fallback
        paras = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 40]
        return [{"clause_id": i+1, "heading": "", "text": p[:2000]} for i, p in enumerate(paras)]
