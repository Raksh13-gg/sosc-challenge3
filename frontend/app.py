import streamlit as st
import requests
from config import BACKEND_URL

st.set_page_config(
    page_title="HR Policy Chatbot",
    page_icon="🤖",
    layout="wide",
)

st.markdown(
    "<h1 style='text-align:center; color:#1f77b4;'>HR Policy Chatbot 🤖</h1>",
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

def send_query(question: str) -> dict:
    try:
        resp = requests.post(
            f"{BACKEND_URL}/query",
            json={"question": question},
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        return {
            "answer": f"Error connecting to backend: {e}",
            "from_cache": False,
            "error": True,
            "results": [],
        }

if prompt := st.chat_input("Ask about HR policies..."):
    # user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.chat_message("user").markdown(prompt)

    with st.spinner("Searching HR policies..."):
        response = send_query(prompt)

    answer = response.get("answer", "No answer")
    from_cache = response.get("from_cache", False)

    with st.chat_message("assistant"):
        st.markdown(answer)
        if from_cache:
            st.caption("✅ Response served from cache")

        # Optional: show retrieved chunks for debugging
        with st.expander("View retrieved context"):
            for r in response.get("results", []):
                st.markdown(f"**Section:** {r['document'].get('header_2') or r['document'].get('header_1')}")
                st.write(r["document"]["text"])

    st.session_state.messages.append({"role": "assistant", "content": answer})
