"""Streamlit UI: ask a question, watch the agent work, read the answer with its sources.

    streamlit run src/aiact/ui/app.py        # API_URL defaults to http://localhost:8080

A thin client of the API's /ask/stream endpoint: the steps appear as the agent finishes
them, the answer token by token, then the sources, tool results and timings.
"""

import json
import os
import re
import time

import httpx
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8080")

EXAMPLES = [
    "What counts as an AI system under the AI Act?",
    "We are building a CV screening tool that ranks job applicants and plan to launch it in "
    "March 2027. What applies to us, by when, and what is the maximum fine if we ignore it? "
    "Our annual worldwide turnover is 2 billion euros.",
    "Can we use an AI system that detects the emotions of our call centre staff?",
    "Were the high-risk rules of the AI Act postponed?",
    "Is it GDPR compliant to keep customer emails for five years?",
]

TOOL_NAMES = {
    "rag_search": "Search the Act",
    "classify_risk": "Classify the risk",
    "get_deadline": "Look up application dates",
    "calculate_fine": "Calculate the maximum fine",
}


# --- describing the agent's steps in plain words ---


def describe_step(e: dict) -> str:
    node, seconds = e["node"], e.get("ms", 0) / 1000
    if node == "analyze":
        route = {
            "out_of_scope": "not about the AI Act",
            "simple": "simple question: one search",
            "complex": "complex question: plan the steps",
        }.get(e.get("intent", ""), e.get("intent", ""))
        text = f"**Triage:** {route} ({e.get('language', '')})"
    elif node == "plan":
        steps = " → ".join(TOOL_NAMES.get(s["tool"], s["tool"]) for s in e.get("plan", []))
        text = f"**Plan:** {steps}"
    elif node == "execute":
        tool = e.get("tool", "")
        found = ", ".join(e.get("evidence", [])) or "nothing"
        if tool == "rag_search":
            queries = [s["query"] for s in e.get("steps", []) if s.get("step") == "query"]
            retried = f" (rewritten: *{queries[-1]}*)" if len(queries) > 1 else ""
            text = f"**Search:** *{e['args'].get('query', '')}*{retried} → {found}"
        else:
            args = ", ".join(f"{k}={v}" for k, v in e.get("args", {}).items() if v is not None)
            text = f"**{TOOL_NAMES.get(tool, tool)}** ({args}) → sources: {found}"
        if e.get("error"):
            text += f" — error: {e['error']}"
    elif node == "synthesize":
        first = e.get("first_token_ms")
        text = f"**Answer written:** {e.get('completion_tokens', 0)} tokens" + (
            f", first word after {first / 1000:.1f} s" if first else ""
        )
    elif node == "verify":
        text = (
            "**Checks passed:** citations, provisions and amounts are grounded"
            if e.get("ok")
            else "**Checks failed, rewriting:** " + "; ".join(e.get("problems", []))[:300]
        )
    else:
        text = f"**{node}**"
    return f"{text} · {seconds:.1f} s"


def render_passage_text(text: str) -> str:
    """Show the matched part of an article as a quote, the rest as plain text."""
    text = re.sub(
        r"\[MATCHED\]\n(.*?)\n\[/MATCHED\]",
        lambda m: "\n" + "\n".join(f"> {line}" for line in m.group(1).splitlines()) + "\n",
        text,
        flags=re.S,
    )
    return text.replace("\n", "  \n")


def render_details(final: dict) -> None:
    """Sources, tool results and timings below an answer."""
    evidence = final.get("evidence", [])
    with st.expander(f"Sources ({len(evidence)})"):
        for p in evidence:
            badges = [
                "from a tool" if p["source"] == "tool" else "from search",
                *(["amended by Regulation (EU) 2026/1744"] if p["amended"] else []),
                *(["excerpt"] if not p.get("complete", True) else []),
            ]
            st.markdown(f"**{p['ref']} — {p['title']}**  \n:gray[{' · '.join(badges)}]")
            if p["matched"]:
                st.caption(
                    "Quoted: the part of the article that matched the search ("
                    + ", ".join(p["matched"])
                    + "); the rest is shown for context."
                )
            st.markdown(render_passage_text(p["text"]))
            st.divider()
    if final.get("tools"):
        with st.expander("Tool results"):
            for t in final["tools"]:
                st.markdown(f"**{TOOL_NAMES.get(t['tool'], t['tool'])}**")
                st.code(t["error"] or t["summary"], language=None)
    with st.expander("Steps and timings"):
        rows = [
            {"step": e["node"], "seconds": round(e.get("ms", 0) / 1000, 2)}
            for e in final.get("trace", [])
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(f"Total {final.get('total_ms', 0) / 1000:.1f} s")


# --- running a question ---


def ask(question: str) -> dict | None:
    """Stream the agent's work into the page; return the final result."""
    start = time.perf_counter()
    status = st.status("Working on it…", expanded=True)
    answer_box = st.empty()
    answer, final = "", None
    try:
        with httpx.stream(
            "POST", f"{API_URL}/ask/stream", json={"question": question}, timeout=300
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                event = json.loads(line)
                kind = event["type"]
                if kind == "step":
                    status.markdown(describe_step(event))
                elif kind == "answer_start":
                    answer = ""  # a rewrite starts the answer again
                    if event.get("attempt", 1) > 1:
                        answer_box.caption("Rewriting the answer after the checks…")
                elif kind == "token":
                    answer += event["text"]
                    answer_box.markdown(answer + " ▌")
                elif kind == "final":
                    final = event
                elif kind == "error":
                    status.update(label="Something went wrong", state="error")
                    st.error(event["error"])
                    return None
    except httpx.HTTPError as error:
        status.update(label="The API is not reachable", state="error")
        st.error(f"{API_URL}: {error}")
        return None
    status.update(
        label=f"Done in {time.perf_counter() - start:.1f} s", state="complete", expanded=False
    )
    answer_box.markdown(final["answer"])
    render_details(final)
    return final


# --- page ---

st.set_page_config(page_title="EU AI Act assistant", page_icon="⚖️", layout="wide")

with st.sidebar:
    st.header("EU AI Act assistant")
    st.write(
        "Answers questions about Regulation (EU) 2024/1689, as amended by Regulation (EU) "
        "2026/1744, with citations to the articles it relies on."
    )
    st.subheader("Try")
    for example in EXAMPLES:
        if st.button(example[:70] + ("…" if len(example) > 70 else ""), width="stretch"):
            st.session_state.pending = example
    st.divider()
    try:
        health = httpx.get(f"{API_URL}/health", timeout=3).json()
        st.caption(f"API ready · {health.get('chunks', '?')} chunks indexed")
    except (httpx.HTTPError, ValueError):
        st.caption(f":red[API not reachable at {API_URL}]")
    st.caption(
        "Not legal advice. Based on the consolidated text of 27 July 2026, which is "
        "documentation only."
    )

st.session_state.setdefault("history", [])
for message in st.session_state.history:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.markdown(message["content"])
        else:
            st.markdown(message["final"]["answer"])
            render_details(message["final"])

question = st.chat_input("Ask about the AI Act…") or st.session_state.pop("pending", None)
if question:
    st.session_state.history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        result = ask(question)
    if result:
        st.session_state.history.append({"role": "assistant", "final": result})
