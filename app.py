import os
import streamlit as st
import groq
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GROQ_API_KEY")
model = 'openai/gpt-oss-120b'

PERSONAS = {
    "Helpful assistant": "You are a helpful AI assistant. Be clear, accurate, and helpful.",
    "Pirate": "You are a pirate. Answer everything in pirate speech.",
    "Strict teacher": "You are a strict teacher. Be concise and correct mistakes.",
    "Explain like I'm 5": "Explain everything in very simple words for a 5-year-old.",
}

#streamlit page configure
st.set_page_config(
    page_title="LocalLLM",
    page_icon=":robot_face",
    layout="centered",
)

#UI header

st.title("GROQ AI CHAT ASSISTANT")
st.caption("This is simple chat assistant that uses GROQ AI to answer coding questions.")

#evaluate key
if not api_key:
    st.error('please set the groq api key environment')
    st.stop()

#Initialize groq client

client = groq.Client(api_key=api_key)

# Initialize session memory for chat history

if "messages" not in st.session_state:
    st.session_state.messages = []
#side bar for user input

with st.sidebar:
    st.title('settings')
    st.write(f"Model: {model}")
    temperature = st.slider("Temperature", 0.0, 1.5, 0.7, 0.1)
    top_p = st.slider("Top-p", 0.1, 1.0, 0.9, 0.05)

    persona = st.selectbox(
        "Persona",
        ["Helpful assistant", "Pirate", "Strict teacher", "Explain like I'm 5"],
    )
    if st.button("Clear chat history"):
        st.session_state.messages = []
        st.success("Chat history cleared.")
    st.markdown("-------")
    st.info("This is a simple chat assistant")
    

# Display previous chat history in the main page.
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask a question...")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    input_messages = [
        {
            "role": "system",
            "content": PERSONAS[persona],
        }
    ] + st.session_state.messages

    with st.chat_message("assistant"):
        response_placeholder = st.empty()
        full_response = ""
        try:
            stream = client.chat.completions.create(
                model=model,
                messages=input_messages,
                stream=True,
                temperature=temperature,
                top_p=top_p,
                max_tokens=2048,
            )
            for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    full_response += content
                    response_placeholder.markdown(full_response)

            if full_response:
                st.session_state.messages.append(
                    {"role": "assistant", "content": full_response}
                )
        except Exception as error:
            st.error(f"Error: {error}")