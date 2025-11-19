# frontend/app.py
import streamlit as st
import requests
import json

API_URL = "http://localhost:8000"


st.set_page_config(page_title="Contract Risk Analyzer", layout="wide")
st.title("Contract Risk Analyzer (Gemini-enabled)")

uploaded = st.file_uploader("Upload PDF / DOCX / TXT", type=["pdf","docx","txt"])
if uploaded:
    if st.button("Run Pipeline"):
        with st.spinner("Uploading and analyzing..."):
            files = {"file": (uploaded.name, uploaded.getvalue(), uploaded.type)}
            try:
                resp = requests.post(f"{API_URL}/analyze_pdf_pipeline", files=files, timeout=180)
            except Exception as e:
                st.error(f"Backend request failed: {e}")
                st.stop()
            if resp.status_code != 200:
                st.error(f"Server error: {resp.status_code} - {resp.text}")
                st.stop()
            data = resp.json()
        clauses = data.get("clauses", [])
        top3 = data.get("top3_analyses", [])
        st.success(f"Extraction complete — found {len(clauses)} clauses.")
        col1, col2 = st.columns([2,1])
        with col1:
            st.subheader("Most risky clauses (sorted)")
            for c in clauses[:50]:
                st.markdown(f"**#{c.get('clause_id')} - {c.get('heading','')}**  — risk_score: {c.get('risk_score',0):.3f}")
                st.write(c.get('text')[:500] + ("..." if len(c.get('text',''))>500 else ""))
                if st.button(f"Explain clause {c['clause_id']}", key=f"explain_{c['clause_id']}"):
                    aresp = requests.post(f"{API_URL}/analyze_clause", json=c, timeout=120)
                    if aresp.status_code == 200:
                        ad = aresp.json()
                        st.json(ad)
                    else:
                        st.error(f"Failed to analyze clause: {aresp.status_code} - {aresp.text}")
        with col2:
            st.subheader("Detailed analyses (Top 3)")
            for a in top3:
                c = a.get("clause", {})
                st.markdown(f"### Clause #{c.get('clause_id')} - {c.get('heading')}")
                st.markdown(f"- **Risk score:** {c.get('risk_score'):.3f}")
                st.markdown(f"- **Classification:** {a.get('classification',{}).get('label')} (confidence {a.get('classification',{}).get('confidence')})")
                st.write(a.get("explain", {}).get("one_line_summary",""))
                st.write("**Advice:**")
                for adv in a.get("explain", {}).get("advice", []):
                    st.write(f"- {adv}")
                st.write("**Cases (retrieved):**")
                cases = a.get("cases", [])
                if cases:
                    for cs in cases:
                        st.write(f"- {cs.get('title')} — {cs.get('summary')}")
                else:
                    st.write("- None found")
        if st.button("Generate final report"):
            payload = {"doc_name": uploaded.name, "clauses": clauses, "top3_analyses": top3, "extra_notes": ""}
            r = requests.post(f"{API_URL}/generate_report", json=payload, timeout=180)
            if r.status_code == 200:
                report = r.json().get("report", "")
                st.download_button("Download report (HTML)", report, file_name="contract_report.html")
            else:
                st.error("Failed to generate report.")
