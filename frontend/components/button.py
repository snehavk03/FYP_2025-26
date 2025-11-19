import time
import streamlit as st

def cooldown_button(key: str, label: str, cooldown=60):
    ts_key = key + "_ts"

    if ts_key not in st.session_state:
        st.session_state[ts_key] = 0

    elapsed = time.time() - st.session_state[ts_key]
    remaining = cooldown - elapsed
    disabled = remaining > 0

    btn = st.button(label, disabled=disabled)

    if btn:
        st.session_state[ts_key] = time.time()

    if disabled:
        st.info(f"Please wait {int(remaining)} seconds before analyzing the next clause.")

    return btn
