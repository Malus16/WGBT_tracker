import streamlit as st
import requests_cache

def setup_page(title):
    st.set_page_config(layout="centered", page_title=title)
    requests_cache.install_cache('open_meteo_cache', backend='sqlite', expire_after=-1)
    
    st.markdown("""
    <style>
        .block-container {
            max-width: 1100px;
            padding-top: 2rem;
            padding-bottom: 2rem;
        }
    </style>
    """, unsafe_allow_html=True)
