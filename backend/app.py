import os
import uuid
import shutil
import traceback

from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

from backend.utils import extract_text_from_pdf, extract_text_from_docx, save_json, load_json
from backend.agents.clause_extractor import extract_clauses_from_text
from backend.agents.classifier import classify_clause
from backend.agents.retriever import retrieve_cases_for_clause
from backend.agents.compliance import analyze_compliance
from backend.agents.explainer import explain_clause
from backend.agents.report_generator import generate_report_html

app = FastAPI()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ST = "backend/storage"
os.makedirs(ST, exist_ok=True)


# ----------------------------------------------------
@app.get("/")
async def root():
    return {"status": "Backend running successfully"}
# ----------------------------------------------------


# ----------------------------------------------------
# PROCESS DOCUMENT
# ----------------------------------------------------
@app.post("/process_document")
async def process_document(file: UploadFile = File(...)):
    fid = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[1].lower()
    path = f"{ST}/{fid}{ext}"

    # Save uploaded file
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Extract text
    if ext == ".pdf":
        text = extract_text_from_pdf(path)
    elif ext == ".docx":
        text = extract_text_from_docx(path)
    else:
        return {"error": "Unsupported file type"}

    # Extract clauses
    clauses = extract_clauses_from_text(text)

    save_json({"clauses": clauses}, f"{ST}/{fid}.json")

    return {"file_id": fid, "clauses": clauses}
# ----------------------------------------------------


# ----------------------------------------------------
# ANALYZE DOCUMENT (SAFE, ERROR-PROOF)
# ----------------------------------------------------
@app.post("/analyze_document/{fid}")
async def analyze_document(fid: str):
    js = f"{ST}/{fid}.json"

    if not os.path.exists(js):
        return {"error": "file_id not found"}

    data = load_json(js)
    clauses = data.get("clauses", [])

    analyses = []
    errors = []  # collect all errors safely

    for c in clauses:
        clause_text = c.get("text", "")
        cid = c.get("clause_id", "unknown")

        try:
            # -----------------------------
            # 1) CLASSIFICATION
            # -----------------------------
            try:
                classification = classify_clause(clause_text)
            except Exception as e:
                classification = {"label": "error", "confidence": 0}
                errors.append({"clause_id": cid, "stage": "classification", "error": str(e)})

            # -----------------------------
            # 2) CASE RETRIEVAL
            # -----------------------------
            try:
                cases = retrieve_cases_for_clause(clause_text)
            except Exception as e:
                cases = []
                errors.append({"clause_id": cid, "stage": "retriever", "error": str(e)})

            # -----------------------------
            # 3) COMPLIANCE
            # -----------------------------
            try:
                compliance = analyze_compliance(clause_text, cases)
            except Exception as e:
                compliance = {
                    "risk_level": "Medium",
                    "provisions": [],
                    "explanation": [],
                    "certainty": 0.2
                }
                errors.append({"clause_id": cid, "stage": "compliance", "error": str(e)})

            # -----------------------------
            # 4) EXPLAINABILITY
            # -----------------------------
            try:
                label = classification.get("label", "")
                explanation = explain_clause(clause_text, label)
            except Exception as e:
                explanation = {"headline": "Error", "bullets": [], "one_line_summary": ""}
                errors.append({"clause_id": cid, "stage": "explainability", "error": str(e)})

            # Append consistent result
            analyses.append({
                "clause": c,
                "classification": classification,
                "cases": cases,
                "compliance": compliance,
                "explainability": explanation
            })

        except Exception as e:
            # Total failure fallback for an individual clause
            errors.append({
                "clause_id": cid,
                "stage": "analysis_loop",
                "error": str(e),
                "traceback": traceback.format_exc()
            })
            analyses.append({
                "clause": c,
                "classification": {"label": "error"},
                "cases": [],
                "compliance": {"risk_level": "Medium"},
                "explainability": {"headline": "Error"}
            })

    save_json({"analyses": analyses, "errors": errors}, f"{ST}/{fid}_analysis.json")

    return {"analyses": analyses, "errors": errors}
# ----------------------------------------------------


# ----------------------------------------------------
# REPORT GENERATION
# ----------------------------------------------------
@app.get("/generate_report/{fid}")
async def generate_report(fid: str):
    analysis_path = f"{ST}/{fid}_analysis.json"

    if not os.path.exists(analysis_path):
        return {"error": "analysis not found"}

    data = load_json(analysis_path)
    html = generate_report_html(data)

    html_path = f"{ST}/{fid}.html"

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return {"report": html_path}
# ----------------------------------------------------
