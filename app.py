
# app.py — Spotify Generative BI Demo (MCP + Llama-3.1 + DuckDB)
import streamlit as st
import httpx
import json
import pandas as pd
import plotly.express as px


# === PAGE CONFIG ===
st.set_page_config(
    page_title="Ask Your Spotify Data",
    page_icon="🎵",
    layout="wide"
)

st.title("🎵 Ask Your Spotify Data")
st.caption("Powered by **llama-3.3-70b-versatile** + **Model Context Protocol (MCP)** + **DuckDB**")
st.markdown("114,000+ tracks • 125 genres • Full audio features (danceability, energy, valence, etc.)")

# === CONFIG ===
GROQ_API_KEY = st.secrets.get("GROQ_API_KEY") or st.text_input("Groq API Key", type="password", help="Get free at console.groq.com")
MCP_SERVER_URL = st.text_input("MCP Server URL", value="http://localhost:8000", help="Usually http://localhost:8000 when running locally")

if not GROQ_API_KEY:
    st.warning("Enter your Groq API key to start jamming")
    st.stop()

# === CHAT HISTORY ===
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sql"):
            st.code(msg["sql"], language="sql")
        if msg.get("chart"):
            st.plotly_chart(msg["chart"], use_container_width=True)
        if msg.get("data"):
            st.dataframe(msg["data"], use_container_width=True)

# === USER INPUT ===
if prompt := st.chat_input("Ask anything — e.g. 'Top 10 happiest pop songs', 'Most danceable Drake tracks', 'Average tempo of metal vs jazz'"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Generating SQL and fetching results..."):
            try:
                # Call Groq with tool calling
                response = httpx.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    timeout=60.0,
                    json={
                        "model": "llama-3.3-70b-versatile",
                        "messages": [{"role": "user", "content": prompt}],
                        "tools": [{
                            "type": "function",
                            "function": {
                                "name": "run_sql_query",
                                "description": "Run SQL on Spotify tracks dataset",
                                "parameters": {
                                    "type": "object",
                                    "properties": {"query": {"type": "string"}},
                                    "required": ["query"]
                                }
                            }
                        }],
                        "tool_choice": "auto",
                        "temperature": 0.1,
                        "max_tokens": 1024
                    }
                ).json()

                # Handle Groq errors
                if "error" in response:
                    st.error(f"Groq error: {response['error']['message']}")
                    st.stop()

                message = response["choices"][0]["message"]
                tool_calls = message.get("tool_calls")

                if tool_calls:
                    sql_query = json.loads(tool_calls[0]["function"]["arguments"])["query"]
                    st.info(f"Generated SQL:\n```sql\n{sql_query}\n```")

                    # Call your MCP server
                    mcp_resp = httpx.post(
                        f"{MCP_SERVER_URL}/run_sql_query",
                        json={"query": sql_query},
                        timeout=30.0
                    )

                    if mcp_resp.status_code == 200:
                        data = mcp_resp.json()
                        df = pd.read_json(data["result"])

                        if df.empty:
                            answer = "No results found."
                        else:
                            # Auto-chart logic
                            fig = None
                            if len(df.columns) >= 2:
                                numeric_cols = df.select_dtypes(include="number").columns
                                if len(numeric_cols) > 0:
                                    y_col = numeric_cols[0]
                                    x_col = df.columns[0]
                                    fig = px.bar(
                                        df.head(15),
                                        x=x_col,
                                        y=y_col,
                                        title=f"Top results by {y_col}",
                                        color=y_col,
                                        color_continuous_scale="Viridis"
                                    )
                                    st.plotly_chart(fig, use_container_width=True)

                            st.dataframe(df, use_container_width=True)
                            answer = f"Found **{len(df):,}** tracks"

                        # Save to session
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer,
                            "sql": sql_query,
                            "chart": fig if 'fig' in locals() else None,
                            "data": df
                        })
                    else:
                        st.error(f"MCP server error: {mcp_resp.text}")
                else:
                    # No tool call — just text response
                    answer = message.get("content", "No response")
                    st.markdown(answer)
                    st.session_state.messages.append({"role": "assistant", "content": answer})

            except Exception as e:
                st.error(f"Unexpected error: {str(e)}")
                st.write("Check that your MCP server is running on port 8000")

# === FOOTER ===
st.markdown("---")
st.markdown("Built by **James Hopper** • [github.com/jameshopper/ask-your-spotify](https://github.com/jameshopper/ask-your-spotify) • Deployed with Streamlit")