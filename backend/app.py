# backend/app.py

# --- Load environment + debug print -------------------------
from dotenv import load_dotenv
load_dotenv()

import os
print("DEBUG GEMINI KEY:", os.environ.get("GEMINI_API_KEY"))
# ------------------------------------------------------------

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Any
import uvicorn

from backend.utils import extract_text_from_pdf_bytes
from backend.agents.clause_extractor import extract_clauses_from_text
from backend.agents.classifier import classify_clause
from backend.agents.retriever import retrieve_cases_for_clause
from backend.agents.compliance import analyze_compliance
from backend.agents.explainer import explain_clause
from backend.agents.report_generator import generate_report_html

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def risk_scoring(clause: Dict) -> float:
    cls = classify_clause(clause.get("text", "") + " " + clause.get("heading", ""))
    base = cls.get("confidence", 0.0)
    bonus = 0.0
    txt = (clause.get("text", "") + " " + clause.get("heading", "")).lower()

    if "indemnif" in txt or "liabilit" in txt:
        bonus += 0.15
    if "terminate" in txt or "breach" in txt or "penalty" in txt:
        bonus += 0.12
    if "confidential" in txt or "privacy" in txt:
        bonus += 0.08

    return min(1.0, float(round(base + bonus, 3)))

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/analyze_pdf_pipeline")
async def analyze_pdf_pipeline(file: UploadFile = File(...)):
    if not file:
        raise HTTPException(status_code=400, detail="file required")

    data = await file.read()

    try:
        text = extract_text_from_pdf_bytes(data)
    except Exception:
        try:
            text = data.decode("utf-8", errors="ignore")
        except Exception:
            text = ""

    clauses = extract_clauses_from_text(text)

    for c in clauses:
        c["risk_score"] = risk_scoring(c)

    clauses_sorted = sorted(clauses, key=lambda x: x["risk_score"], reverse=True)
    top3 = clauses_sorted[:3]

    analyses = []
    for c in top3:
        cls = classify_clause(c.get("text", "") + " " + c.get("heading", ""))
        cases = retrieve_cases_for_clause(c.get("text", ""))
        comp = analyze_compliance(c.get("text", ""), cases)
        expl = explain_clause(c.get("text", ""), {"classification": cls, "compliance": comp})

        analyses.append({
            "clause": c,
            "classification": cls,
            "cases": cases,
            "compliance": comp,
            "explain": expl
        })

    return {
        "clauses": clauses_sorted,
        "top3_analyses": analyses,
        "doc_text_len": len(text)
    }

@app.post("/analyze_clause")
async def analyze_clause(clause: Dict[str, Any]):
    if not clause or "text" not in clause:
        raise HTTPException(status_code=400, detail="clause with 'text' required")

    cls = classify_clause(clause.get("text", "") + " " + clause.get("heading", ""))
    cases = retrieve_cases_for_clause(clause.get("text", ""))
    comp = analyze_compliance(clause.get("text", ""), cases)
    expl = explain_clause(clause.get("text", ""), {"classification": cls, "compliance": comp})

    return {
        "clause": clause,
        "classification": cls,
        "cases": cases,
        "compliance": comp,
        "explain": expl
    }

@app.post("/generate_report")
async def generate_report(payload: Dict):
    try:
        doc_name = payload.get("doc_name", "document")
        clauses = payload.get("clauses", [])
        top3 = payload.get("top3_analyses", [])
        extra = payload.get("extra_notes", "")

        analysis_payload = {
            "doc_name": doc_name,
            "clauses": clauses,
            "top3_analyses": top3,
            "extra_notes": extra
        }

        html = generate_report_html(analysis_payload)
        return {"report": html}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run("backend.app:app", host="0.0.0.0", port=8000, reload=True)
