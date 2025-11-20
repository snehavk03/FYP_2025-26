import streamlit as st
import requests
import json
from components.button import cooldown_button

API = "http://127.0.0.1:8000"

st.title("Legal Compliance Assistant (Gemini)")

# --------------------------
# 1. Upload Section
# --------------------------
f = st.file_uploader("Upload PDF/DOCX", type=['pdf', 'docx'])

if f and st.button("Extract Clauses"):
    with st.spinner("Extracting clauses..."):
        try:
            r = requests.post(
                f"{API}/process_document",
                files={"file": (f.name, f.getvalue(), f.type)}
            )
        except Exception as e:
            st.error(f"Backend not reachable: {e}")
            st.stop()

    try:
        data = r.json()
    except:
        st.error("Backend returned invalid JSON.")
        st.stop()

    st.session_state["fid"] = data.get("file_id")
    st.session_state["clauses"] = data.get("clauses", [])

    st.success("Clauses extracted successfully!")


# --------------------------------------------------
# 2. Display Extracted Clauses
# --------------------------------------------------
if "clauses" in st.session_state:
    st.subheader("Extracted Clauses")
    for idx, c in enumerate(st.session_state["clauses"]):
        st.markdown(f"### Clause {idx+1}")
        st.write(c)

    if st.button("Scan Risky Clauses"):
        with st.spinner("Scanning for risky clauses..."):
            r = requests.post(f"{API}/scan_risky/{st.session_state['fid']}")

        result = r.json()
        risky_clauses = result.get("risky_clauses", [])
        st.session_state["risky"] = risky_clauses

        if risky_clauses:
            st.success("Risky clauses found!")
        else:
            st.info("No risky clauses found.")


# --------------------------------------------------
# 3. Analysis Output (Safe Handling)
# --------------------------------------------------
if "risky" in st.session_state:
    risky = st.session_state["risky"]
    st.subheader("Risky Clauses")

    for rc in risky:
        st.write(f"### Clause {rc['clause_id']} — Risk: {rc['risk']}")
        st.write(rc["text"])
        st.markdown("---")

    # Select next clause
    ids = [c["clause_id"] for c in risky]
    selected = st.selectbox("Select clause to analyze:", ids)

    # Cooldown-required button
    if cooldown_button("analyze_one", f"Analyze Clause {selected}", cooldown=60):
        with st.spinner("Analyzing clause..."):
            res = requests.post(
                f"{API}/analyze_single_clause/{st.session_state['fid']}/{selected}"
            )

        out = res.json()
        st.session_state.setdefault("detailed", [])
        st.session_state["detailed"].append(out)

        st.success("Analysis complete!")

# Show already analyzed clauses
if "detailed" in st.session_state:
    st.subheader("Completed Analyses")
    for entry in st.session_state["detailed"]:
        st.json(entry)
        st.write("---")

# --------------------------------------------------
# 4. USER CAN PICK ANY CLAUSE FOR FULL EXPLANATION
# --------------------------------------------------
if "clauses" in st.session_state:
    st.subheader("Explain Any Clause in Detail")

    clauses = st.session_state["clauses"]

    dropdown_labels = [
        f"Clause {i+1}: {clause['text'][:40]}..." if len(clause["text"]) > 40 
        else f"Clause {i+1}: {clause['text']}"
        for i, clause in enumerate(clauses)
    ]

    selected_label = st.selectbox(
        "Select a clause for detailed analysis:",
        dropdown_labels,
        key="clause_picker"
    )

    selected_index = dropdown_labels.index(selected_label)
    selected_clause = clauses[selected_index]["text"]
    selected_clause_id = clauses[selected_index].get("clause_id", selected_index + 1)

    if st.button("Analyze Selected Clause"):
        with st.spinner("Analyzing clause..."):
            r = requests.post(
                f"{API}/analyze_single_clause/{st.session_state['fid']}/{selected_clause_id}"
            )

        try:
            result = r.json()
        except:
            st.error("Bad backend response")
            st.stop()

        if "analysis" not in result:
            st.error("Backend did not return analysis")
        else:
            st.session_state.setdefault("detailed_analyses", [])
            st.session_state["detailed_analyses"].append(result["analysis"])

            st.success("Clause analyzed!")

            st.write("### 🔍 Detailed Result")
            st.json(result["analysis"])

    if "detailed_analyses" in st.session_state:
        st.subheader("📌 Completed Analyses")
        for entry in st.session_state["detailed_analyses"]:
            st.write("---")
            st.json(entry)


    # --------------------------------------------------
    # 5. Generate Final Report
    # --------------------------------------------------
    if st.button("Generate Final Report (DOCX)"):

        fid = st.session_state.get("fid")
        if not fid:
            st.error("No file ID found. Upload a document first.")
            st.stop()

        # ---- 1. Prepare JSON to send ----
        payload = {
            "risky": st.session_state.get("risky", []),
            "clauses": st.session_state.get("clauses", []),
            "detailed": st.session_state.get("detailed", []),
            "detailed_analyses": st.session_state.get("detailed_analyses", []),
        }

        # ---- 2. Send to backend ----
        save_res = requests.post(
            f"{API}/save_user_analyses/{fid}",
            json=payload
        )

        try:
            save_data = save_res.json()
        except:
            st.error("Backend returned invalid JSON while saving.")
            st.stop()

        if "error" in save_data:
            st.error("Failed to save analysis: " + save_data["error"])
            st.stop()

        # ---- 3. Now generate report ----
        with st.spinner("Generating report..."):
            r = requests.get(f"{API}/generate_report/{fid}")

        try:
            data = r.json()
        except:
            st.error("Report generation failed (invalid backend JSON).")
            st.stop()

        if "report" not in data:
            st.error("Report not found in backend response.")
            st.stop()

        filepath = data["report"]

        st.success("Report generated successfully!")

        # ---- 4. Download Button ----
        try:
            with open(filepath, "rb") as f:
                st.download_button(
                    label="⬇️ Download DOCX Report",
                    data=f.read(),
                    file_name="legal_report.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
        except FileNotFoundError:
            st.error("The generated DOCX file was not found on the server.")
