"""Streamlit UI only. Reads inputs, calls logic.py, shows results. No business rules here."""
import streamlit as st

st.set_page_config(page_title="Prototype", layout="wide")
st.title("Prototype")
st.write("Workspace check: Streamlit is running.")
