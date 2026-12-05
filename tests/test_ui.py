"""The Streamlit UI, run headless with Streamlit's AppTest against a fake API.

The API is replaced by a recorded event stream (tests/fixtures/stream_complex.ndjson: a real
POST /ask/stream for the CV-screening question), so the tests need no GPU, database or
running server. They check what the user sees: the steps, the streamed answer, the details
below it, and what happens on a rewrite, an error or when the API is down.

Re-record the fixture with the stack running:
    curl -sN -X POST localhost:8080/ask/stream -H 'content-type: application/json' \
        -d '{"question": "..."}' > tests/fixtures/stream_complex.ndjson
"""

import json
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parents[1] / "src/aiact/ui/app.py")
RECORDED = [
    json.loads(line)
    for line in (Path(__file__).parent / "fixtures/stream_complex.ndjson").read_text().splitlines()
]
FINAL = RECORDED[-1]


class FakeAPI:
    """Stands in for httpx.get (/health) and httpx.stream (/ask/stream)."""

    def __init__(self, events=RECORDED, up=True):
        self.events, self.up, self.questions = events, up, []

    def get(self, url, **_):
        if not self.up:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json={"status": "ok", "chunks": 738})

    @contextmanager
    def stream(self, method, url, json=None, **_):
        if not self.up:
            raise httpx.ConnectError("connection refused")
        self.questions.append(json["question"])
        lines = [_json_line(e) for e in self.events]
        response = httpx.Response(200, request=httpx.Request(method, url))
        response.iter_lines = lambda: iter(lines)
        yield response


def _json_line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False)


@pytest.fixture
def run_app(monkeypatch):
    def run(api: FakeAPI, question: str | None = None) -> AppTest:
        monkeypatch.setattr(httpx, "get", api.get)
        monkeypatch.setattr(httpx, "stream", api.stream)
        at = AppTest.from_file(APP, default_timeout=30).run()
        if question:
            at.chat_input[0].set_value(question).run()
        assert not at.exception, at.exception
        return at

    return run


def _texts(elements) -> str:
    return "\n".join(e.value for e in elements)


def test_sidebar_shows_api_status(run_app):
    at = run_app(FakeAPI())
    assert "API ready · 738 chunks indexed" in _texts(at.sidebar.caption)
    at = run_app(FakeAPI(up=False))
    assert "API not reachable" in _texts(at.sidebar.caption)


def test_complex_question_shows_steps_answer_and_details(run_app):
    api = FakeAPI()
    at = run_app(api, "CV screening question")
    assert api.questions == ["CV screening question"]
    status = at.status[0]
    assert status.label.startswith("Done in") and status.state == "complete"
    steps = _texts(status.markdown)
    for expected in ("**Triage:**", "**Plan:**", "**Search:**", "**Classify the risk**",
                     "**Answer written:**", "**Checks passed:**"):  # fmt: skip
        assert expected in steps
    # the streamed answer is replaced by the final one, without the cursor
    answers = [m.value for m in at.chat_message[1].markdown]
    assert FINAL["answer"] in answers
    assert not any(a.endswith("▌") for a in answers)
    labels = [e.label for e in at.expander]
    assert f"Sources ({len(FINAL['evidence'])})" in labels
    assert {"Tool results", "Steps and timings"} <= set(labels)


def test_rewrite_discards_the_first_draft(run_app):
    rewrite = [
        {"type": "answer_start", "attempt": 1},
        {"type": "token", "text": "FIRST DRAFT"},
        {"type": "step", "node": "verify", "ms": 5, "ok": False, "problems": ["no citations"]},
        {"type": "answer_start", "attempt": 2},
        *[e for e in RECORDED if e["type"] in ("token", "final")],
    ]
    at = run_app(FakeAPI(rewrite), "question")
    shown = [m.value for m in at.chat_message[1].markdown]
    assert FINAL["answer"] in shown
    assert not any("FIRST DRAFT" in m for m in shown)
    assert "**Checks failed, rewriting:** no citations" in _texts(at.status[0].markdown)


def test_error_event_is_shown_and_not_kept_in_history(run_app):
    events = [RECORDED[0], {"type": "error", "error": "RuntimeError('vLLM timed out')"}]
    at = run_app(FakeAPI(events), "question")
    assert at.status[0].label == "Something went wrong" and at.status[0].state == "error"
    assert "vLLM timed out" in at.error[0].value
    assert [m["role"] for m in at.session_state.history] == ["user"]


def test_api_down_shows_an_error_instead_of_hanging(run_app):
    at = run_app(FakeAPI(up=False), "question")
    assert at.status[0].label == "The API is not reachable"
    assert "connection refused" in at.error[0].value


def test_example_button_asks_the_question(run_app):
    api = FakeAPI()
    at = run_app(api)
    at.sidebar.button[0].click().run()
    assert api.questions == ["What counts as an AI system under the AI Act?"]


def test_history_keeps_earlier_answers(run_app):
    at = run_app(FakeAPI(), "first question")
    at.chat_input[0].set_value("second question").run()
    assert [m["role"] for m in at.session_state.history] == [
        "user", "assistant", "user", "assistant",
    ]  # fmt: skip
    assert len(at.chat_message) == 4
    first_answer = [m.value for m in at.chat_message[1].markdown]
    assert FINAL["answer"] in first_answer
