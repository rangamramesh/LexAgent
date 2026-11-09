"""Streamlit demo UI: `streamlit run app/streamlit_app.py`."""
import streamlit as st

from lexagent.agent import build_graph, run

st.set_page_config(page_title="LexAgent", page_icon="⚖️", layout="wide")
st.title("⚖️ LexAgent")
st.caption("Self-correcting agentic RAG for the EU AI Act, GDPR & DSA. Research support, not legal advice.")


@st.cache_resource(show_spinner="Loading index and models ...")
def graph():
    return build_graph()


EXAMPLES = [
    "We are building a CV-screening tool. What obligations do we have under the AI Act and GDPR?",
    "Which AI practices are prohibited, and from when?",
    "When do I need a data protection impact assessment?",
]
cols = st.columns(len(EXAMPLES))
for c, ex in zip(cols, EXAMPLES):
    if c.button(ex, use_container_width=True):
        st.session_state.q = ex

q = st.chat_input("Ask about EU AI Act, GDPR or DSA obligations ...") or st.session_state.pop("q", None)
if q:
    st.chat_message("user").write(q)
    with st.chat_message("assistant"):
        with st.status("Agent working ...", expanded=False) as status:
            res = run(q, graph())
            for t in res["trace"]:
                info = {k: v for k, v in t.items() if k not in ("step", "ms")}
                st.write(f"**{t['step']}** · {t['ms']} ms")
                if info:
                    st.json(info, expanded=False)
            status.update(label=f"Done in {len(res['trace'])} steps", state="complete")
        st.markdown(res["answer"])
        if res.get("sources"):
            st.subheader("Sources")
            for s in res["sources"]:
                with st.expander(f"[{s['n']}] {s['citation']}: {s.get('title', '')}"):
                    st.write(s["text"])
                    if s.get("url"):
                        st.markdown(f"[Open on EUR-Lex]({s['url']})")
