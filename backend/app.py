import os
import uuid
import shutil
import traceback
import json

from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

from backend.utils import extract_text_from_pdf, extract_text_from_docx, save_json, load_json
from backend.agents.clause_extractor import extract_clauses_from_text
from backend.agents.classifier import classify_clause
from backend.agents.retriever import retrieve_cases_for_clause
from backend.agents.compliance import analyze_compliance
from backend.agents.explainer import explain_clause
from backend.agents.report_generator import generate_report_html
from backend.agents.risk_scanner import quick_risk_batch

# NEW IMPORTS
from backend.gemini_client import call_gemini_for_clause, safe_call_gemini
from backend.agents.full_report_generator import generate_full_report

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

RISK_SCORE = {"High": 3, "Medium": 2, "Low": 1}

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
    errors = []

    # 1) QUICK RISK SCAN FOR ALL CLAUSES
    try:
        batch_risks = quick_risk_batch(clauses)
    except Exception as e:
        batch_risks = {}
        errors.append({"stage": "quick_risk_batch", "error": str(e)})

    # Attach risk to each clause
    risk_summary = []
    for c in clauses:
        cid = c.get("clause_id")
        risk = batch_risks.get(str(cid), "Medium")
        risk_summary.append({
            "clause_id": cid,
            "text": c.get("text", ""),
            "risk": risk
        })

    # 2) SORT CLAUSES BY RISK (High -> Medium -> Low)
    sorted_risks = sorted(
        risk_summary,
        key=lambda x: RISK_SCORE.get(x["risk"], 1),
        reverse=True
    )

    # 3) SELECT TOP 3 (OR ALL HIGH-RISK CLAUSES)
    high_risk_only = [c for c in sorted_risks if c["risk"] == "High"]

    if len(high_risk_only) == 0:
        result = {
            "status": "no_risky_clauses",
            "message": "No risky clauses found in the document.",
            "risk_summary": sorted_risks,
            "selected_for_full_analysis": [],
            "full_analyses": [],
            "errors": errors
        }
        save_json(result, f"{ST}/{fid}_analysis.json")
        return result

    if len(high_risk_only) >= 3:
        selected = high_risk_only
    else:
        selected = sorted_risks[:3]

    clause_map = {c["clause_id"]: c for c in clauses}
    full_analyses = []

    # 4) FULL ANALYSIS ONLY FOR SELECTED CLAUSES
    for item in selected:
        cid = item["clause_id"]
        clause_obj = clause_map.get(cid, {})
        clause_text = clause_obj.get("text", "")

        try:
            # 1) CLASSIFICATION
            try:
                classification = classify_clause(clause_text)
            except Exception as e:
                classification = {"label": "error", "confidence": 0}
                errors.append({"clause_id": cid, "stage": "classification", "error": str(e)})

            # 2) CASE RETRIEVAL
            try:
                cases = retrieve_cases_for_clause(clause_text)
            except Exception as e:
                cases = []
                errors.append({"clause_id": cid, "stage": "retriever", "error": str(e)})

            # 3) COMPLIANCE ANALYSIS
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

            # 4) EXPLAINABILITY (SAFE)
            try:
                explanation = explain_clause(clause_text, classification)
            except Exception as e:
                explanation = {"headline": "Error", "bullets": [], "one_line_summary": ""}
                errors.append({"clause_id": cid, "stage": "explainability", "error": str(e)})

            full_analyses.append({
                "clause_id": cid,
                "clause": clause_obj,
                "risk": item["risk"],
                "classification": classification,
                "cases": cases,
                "compliance": compliance,
                "explainability": explanation
            })

        except Exception as e:
            errors.append({"clause_id": cid, "stage": "analysis_loop", "error": str(e)})

    result = {
        "risk_summary": sorted_risks,
        "selected_for_full_analysis": [c["clause_id"] for c in selected],
        "full_analyses": full_analyses,
        "errors": errors
    }

    save_json(result, f"{ST}/{fid}_analysis.json")
    return result
# ----------------------------------------------------


# ----------------------------------------------------
# ANALYZE SINGLE CLAUSE
# ----------------------------------------------------
@app.post("/analyze_single_clause/{fid}/{clause_id}")
async def analyze_single_clause(fid: str, clause_id: int):
    js = f"{ST}/{fid}.json"
    if not os.path.exists(js):
        return {"error": "file_id not found"}

    data = load_json(js)
    clauses = data.get("clauses", [])

    target_clause = None
    for c in clauses:
        if str(c.get("clause_id")) == str(clause_id):
            target_clause = c
            break

    if not target_clause:
        return {"error": f"Clause ID {clause_id} not found"}

    clause_text = target_clause.get("text", "")
    errors = {}

    # CLASSIFICATION
    try:
        classification = classify_clause(clause_text)
    except Exception as e:
        classification = {"label": "error", "confidence": 0}
        errors["classification"] = str(e)

    # CASE RETRIEVAL
    try:
        cases = retrieve_cases_for_clause(clause_text)
    except Exception as e:
        cases = []
        errors["retriever"] = str(e)

    # COMPLIANCE
    try:
        compliance = analyze_compliance(clause_text, cases)
    except Exception as e:
        compliance = {"risk_level": "Medium", "provisions": [], "explanation": [], "suggested_fix": "", "certainty": 0.3, "citation_needed": True}
        errors["compliance"] = str(e)

    # EXPLAINABILITY
    try:
        explanation = explain_clause(clause_text, classification.get("label", ""))
    except Exception as e:
        explanation = {"headline": "Error", "bullets": [], "one_line_summary": ""}
        errors["explainability"] = str(e)

    result = {
        "clause": target_clause,
        "classification": classification,
        "cases": cases,
        "compliance": compliance,
        "explainability": explanation,
        "errors": errors
    }

    return {"analysis": result}
# ----------------------------------------------------


# ----------------------------------------------------
# EXISTING REPORT GENERATION
# ----------------------------------------------------
@app.get("/generate_report/{fid}")
async def generate_report(fid: str):
    analysis_path = f"{ST}/{fid}_analysis.json"

    if not os.path.exists(analysis_path):
        return {"error": "analysis not found"}

    data = load_json(analysis_path)

    # Ensure full_analyses exists to avoid failures
    if "full_analyses" not in data:
        data["full_analyses"] = []

    html = generate_report_html(data)
    html_path = f"{ST}/{fid}.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return {"report": html_path}
# ----------------------------------------------------


# ----------------------------------------------------
# NEW FULL GEMINI-BASED REPORT GENERATION
# ----------------------------------------------------
@app.get("/generate_full_report/{fid}")
async def generate_full_report_endpoint(fid: str):
    """
    Generates a full report using Gemini API for all clauses.
    Includes dynamic headings, risk reasons, and HTML + JSON output.
    """
    json_path = f"{ST}/{fid}.json"
    if not os.path.exists(json_path):
        return {"error": "file_id not found"}

    data = load_json(json_path)
    clauses = data.get("clauses", [])

    # Safe full report generation
    try:
        completed_analyses = generate_full_report(clauses)
    except Exception as e:
        completed_analyses = [{"heading": "unknown", "clause": c.get("text", ""), "reason": str(e)} for c in clauses]

    # Generate HTML
    try:
        html = generate_report_html({
            "completed_analyses": completed_analyses,
            "original_clauses": clauses
        })
    except Exception as e:
        return {"error": f"HTML generation failed: {str(e)}"}

    html_path = f"{ST}/{fid}_full_report.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return {"completed_analyses": completed_analyses, "report_path": html_path}
# ----------------------------------------------------
