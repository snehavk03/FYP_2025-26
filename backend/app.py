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
from backend.agents.risk_scanner import quick_risk_batch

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
RISK_SCORE = {"High": 3, "Medium": 2, "Low": 1}

@app.post("/analyze_document/{fid}")
async def analyze_document(fid: str):
    js = f"{ST}/{fid}.json"

    if not os.path.exists(js):
        return {"error": "file_id not found"}

    data = load_json(js)
    clauses = data.get("clauses", [])
    errors = []

    # ------------------------------------------------------------
    # 1) QUICK RISK SCAN FOR ALL CLAUSES
    # ------------------------------------------------------------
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

    # ------------------------------------------------------------
    # 2) SORT CLAUSES BY RISK (High -> Medium -> Low)
    # ------------------------------------------------------------
    sorted_risks = sorted(
        risk_summary,
        key=lambda x: RISK_SCORE.get(x["risk"], 1),
        reverse=True
    )

    # ------------------------------------------------------------
    # 3) SELECT TOP CLAUSES FOR FULL ANALYSIS
    # ------------------------------------------------------------
    high_risk_only = [c for c in sorted_risks if c["risk"] == "High"]

    # Handle no high-risk clauses gracefully
    if len(high_risk_only) == 0:
        # No High risk clauses → still select top 3 for analysis
        if len(sorted_risks) == 0:
            selected = []
        elif len(sorted_risks) >= 3:
            selected = sorted_risks[:3]
        else:
            selected = sorted_risks
    else:
        selected = high_risk_only

    # Convert to dict for clause lookup
    clause_map = {c["clause_id"]: c for c in clauses}

    full_analyses = []

    # ------------------------------------------------------------
    # 4) FULL ANALYSIS ONLY FOR SELECTED CLAUSES
    # ------------------------------------------------------------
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

            # 4) EXPLAINABILITY
            try:
                explanation = explain_clause(clause_text, classification)
            except Exception as e:
                explanation = {"headline": "Error", "bullets": [], "one_line_summary": ""}
                errors.append({"clause_id": cid, "stage": "explainability", "error": str(e)})

            # APPEND FINAL ANALYSIS OBJECT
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
            errors.append({
                "clause_id": cid,
                "stage": "analysis_loop",
                "error": str(e)
            })

    # ------------------------------------------------------------
    # SAVE OUTPUT
    # ------------------------------------------------------------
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
# ANALYZE A SINGLE CLAUSE
# ----------------------------------------------------
@app.post("/analyze_single_clause/{fid}/{clause_id}")
async def analyze_single_clause(fid: str, clause_id: int):
    js = f"{ST}/{fid}.json"

    if not os.path.exists(js):
        return {"error": "file_id not found"}

    data = load_json(js)
    clauses = data.get("clauses", [])

    # --- Find the clause ---
    target_clause = None
    for c in clauses:
        if str(c.get("clause_id")) == str(clause_id):
            target_clause = c
            break

    if target_clause is None:
        return {"error": f"Clause ID {clause_id} not found"}

    clause_text = target_clause.get("text", "")

    # ----------------------------------------------------
    # SAFE WRAPPED ANALYSIS (same flow as multi-clause)
    # ----------------------------------------------------
    errors = {}

    # 1) CLASSIFICATION
    try:
        classification = classify_clause(clause_text)
    except Exception as e:
        errors["classification"] = str(e)
        classification = {"label": "error", "confidence": 0}

    # 2) CASE RETRIEVAL
    try:
        cases = retrieve_cases_for_clause(clause_text)
    except Exception as e:
        errors["retriever"] = str(e)
        cases = []

    # 3) COMPLIANCE
    try:
        compliance = analyze_compliance(clause_text, cases)
    except Exception as e:
        errors["compliance"] = str(e)
        compliance = {
            "risk_level": "Medium",
            "provisions": [],
            "explanation": [],
            "suggested_fix": "",
            "certainty": 0.3,
            "citation_needed": True
        }

    # 4) EXPLAINABILITY
    try:
        explanation = explain_clause(clause_text, classification.get("label", ""))
    except Exception as e:
        errors["explainability"] = str(e)
        explanation = {"headline": "Error", "bullets": [], "one_line_summary": ""}

    # ----------------------------------------------------
    # PACKAGE RESULT
    # ----------------------------------------------------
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

@app.post("/scan_risky/{fid}")
async def scan_risky(fid: str):
    js = f"{ST}/{fid}.json"

    if not os.path.exists(js):
        return {"error": "file_id not found"}

    data = load_json(js)
    clauses = data.get("clauses", [])

    try:
        batch_risks = quick_risk_batch(clauses)
    except Exception as e:
        return {"error": f"quick_risk_batch failed: {e}"}

    risky = []
    for c in clauses:
        cid = c["clause_id"]
        risk = batch_risks.get(str(cid), "Medium")
        if risk in ["High", "Medium"]:      # store risky clauses
            risky.append({
                "clause_id": cid,
                "text": c["text"],
                "risk": risk
            })

    return {
        "status": "ok",
        "risky_clauses": risky
    }
