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
from docx import Document
from docx.shared import Pt
import json

@app.get("/generate_report/{fid}")
async def generate_report(fid: str):
    """
    Build DOCX using only:
    - st.session_state["clauses"]
    - st.session_state["detailed"]
    - st.session_state["detailed_analyses"]
    """

    analysis_path = f"{ST}/{fid}_analysis.json"
    if not os.path.exists(analysis_path):
        return {"error": "analysis not found"}

    data = load_json(analysis_path)

    # Pull data exactly as frontend saved it
    risky = data.get("risky", [])
    clauses = data.get("clauses", [])
    detailed = data.get("detailed", [])
    detailed_analyses = data.get("detailed_analyses", [])

    total_clauses = len(clauses)
    risky_count = len(risky)  # High + Medium count

    # Create DOCX
    from docx import Document
    import json

    doc = Document()

    doc.add_heading("Legal Compliance Report", level=1)

    # Summary
    doc.add_heading("Summary", level=2)
    doc.add_paragraph(f"Total Clauses: {total_clauses}")
    doc.add_paragraph(f"High + Medium Risk : {risky_count}")
    doc.add_paragraph(f"Low Risk : {total_clauses-risky_count}")

    # # User-triggered risky analyses
    # doc.add_heading("Risky Clauses Analysis", level=2)
    # doc.add_paragraph(json.dumps(detailed, indent=2, ensure_ascii=False))

    # # Manual Detailed Analyses (search/explain)
    # doc.add_heading("User Selected Clauses Analysis", level=2)
    # doc.add_paragraph(json.dumps(detailed_analyses, indent=2, ensure_ascii=False))

    # ------------------------------------------------------------
    # Add Detailed Clause Analyses Section
    # ------------------------------------------------------------
    doc.add_heading("Risky Clause Analysis", level=2)

    detailed = data.get("detailed", [])

    for analysis in detailed:

        item = analysis.get("analysis", {}) 
        clause = item.get("clause", {})
        compliance = item.get("compliance", {})
        explainability = item.get("explainability", {})

        cid = clause.get("clause_id", "N/A")
        text = clause.get("text", "")

        explanation_list = compliance.get("explanation", [])
        suggested_fix = compliance.get("suggested_fix", "")
        summary = explainability.get("one_line_summary", "")

        doc.add_heading(f"Clause {cid}", level=3)
        doc.add_paragraph(f"Clause Text:\n{text}")

        # Explanation list
        doc.add_paragraph("Explanation:")
        if isinstance(explanation_list, list):
            for exp in explanation_list:
                doc.add_paragraph(f"{exp}", style="List Bullet")
        else:
            doc.add_paragraph("No explanation available.")

        # Suggested fix
        doc.add_paragraph(f"Suggested Fix:\n{suggested_fix}")

        # One-line summary
        doc.add_paragraph(f"One-line Summary:\n{summary}")
        doc.add_paragraph("\n")

    doc.add_heading("User Selected Clause Analysis", level=2)

    detailed_analyses = data.get("detailed_analyses", [])

    for item in detailed_analyses:

        clause = item.get("clause", {})
        compliance = item.get("compliance", {})
        explainability = item.get("explainability", {})

        cid = clause.get("clause_id", "N/A")
        text = clause.get("text", "")

        explanation_list = compliance.get("explanation", [])
        suggested_fix = compliance.get("suggested_fix", "")
        summary = explainability.get("one_line_summary", "")

        doc.add_heading(f"Clause {cid}", level=3)
        doc.add_paragraph(f"Clause Text:\n{text}")

        # Explanation list
        doc.add_paragraph("Explanation:")
        if isinstance(explanation_list, list):
            for exp in explanation_list:
                doc.add_paragraph(f"{exp}", style="List Bullet")
        else:
            doc.add_paragraph("No explanation available.")

        # Suggested fix
        doc.add_paragraph(f"Suggested Fix:\n{suggested_fix}")

        # One-line summary
        doc.add_paragraph(f"One-line Summary:\n{summary}")
        doc.add_paragraph("\n")


    # Save DOCX
    output_path = f"{ST}/{fid}.docx"
    doc.save(output_path)

    return {"report": output_path}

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

@app.post("/save_user_analyses/{fid}")
async def save_user_analyses(fid: str, payload: dict):

    path = f"{ST}/{fid}_analysis.json"

    canonical = {
        "risky": payload.get("risky", []),
        "clauses": payload.get("clauses", []),
        "detailed": payload.get("detailed", []),
        "detailed_analyses": payload.get("detailed_analyses", [])
    }

    try:
        save_json(canonical, path)
    except Exception as e:
        return {"error": f"Failed to save: {e}"}

    return {"status": "saved", "file": path}
