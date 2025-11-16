import streamlit as st
import requests
import json

API = "http://127.0.0.1:8000"

st.title("Legal Compliance Assistant (Gemini)")

# --- File Upload Block ---
f = st.file_uploader("Upload PDF/DOCX", type=['pdf', 'docx'])

if f and st.button("Extract"):
    st.write("DEBUG: File selected. Sending to backend...")

    try:
        r = requests.post(
            f"{API}/process_document",
            files={"file": (f.name, f.getvalue(), f.type)}
        )
    except Exception as e:
        st.error(f"ERROR: Could not reach backend → {str(e)}")
        st.stop()

    st.write("DEBUG: Backend raw response:")
    st.code(r.text)   # Show EXACT response from backend

    # Try JSON decode safely
    try:
        data = r.json()
    except Exception as e:
        st.error("❌ ERROR: Backend did NOT return JSON")
        st.error(str(e))
        st.stop()

    # Check expected keys
    if "file_id" not in data:
        st.error("❌ ERROR: Backend JSON missing 'file_id'")
        st.write("Returned JSON:")
        st.code(data)
        st.stop()

    if "clauses" not in data:
        st.error("❌ ERROR: Backend JSON missing 'clauses'")
        st.write("Returned JSON:")
        st.code(data)
        st.stop()

    st.session_state['fid'] = data['file_id']
    st.session_state['clauses'] = data['clauses']

    st.success("Extracted successfully!")


# --- Display Clauses ---
if 'clauses' in st.session_state:
    st.subheader("Extracted Clauses")
    for c in st.session_state['clauses']:
        st.write(c)

    if st.button("Analyze"):
        st.write("DEBUG: Sending analysis request...")

        try:
            r = requests.post(
                f"{API}/analyze_document/{st.session_state['fid']}"
            )
        except Exception as e:
            st.error(f"ERROR: Could not reach backend → {str(e)}")
            st.stop()

        st.write("DEBUG: Backend raw response:")
        st.code(r.text)

        try:
            data = r.json()
        except Exception as e:
            st.error("❌ ERROR: Backend did NOT return JSON during analysis")
            st.error(str(e))
            st.stop()

        if "analyses" not in data:
            st.error("❌ ERROR: Backend JSON missing 'analyses'")
            st.code(data)
            st.stop()

        st.session_state['analyses'] = data['analyses']
        st.success("Analysis completed!")


# --- Display Results ---
if 'analyses' in st.session_state:
    st.subheader("Clause Analyses")
    st.write(st.session_state['analyses'])
