# backend/utils.py
import io

def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """
    Prefer pdfplumber if installed; otherwise fall back to utf-8 decode.
    """
    try:
        import pdfplumber
    except Exception:
        try:
            return pdf_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""
    try:
        with io.BytesIO(pdf_bytes) as bio:
            text_parts = []
            with pdfplumber.open(bio) as pdf:
                for p in pdf.pages:
                    t = p.extract_text()
                    if t:
                        text_parts.append(t)
            return "\n\n".join(text_parts)
    except Exception:
        try:
            return pdf_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""
