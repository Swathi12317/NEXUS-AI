"""UI smoke test: every page renders without raising, using Streamlit's AppTest harness."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = [
    "◈ Command Centre", "✦ Ticket Intake", "▤ Ticket Registry", "◎ Decision Intelligence",
    "◉ Risk Radar", "⧉ Duplicate Intelligence", "◷ SLA Control Tower", "⚑ Human Review Centre",
    "⌘ Experience & Workload", "▥ Analytics & Reports", "▦ Workspace & Data", "◌ Guided Demo",
    "⚙ System & Governance",
]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("TICKETS_DB_PATH", str(tmp_path / "ui.db"))
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_every_page_renders_on_empty_db(app):
    assert not app.exception
    for page in PAGES:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f"{page}: {app.exception}"


def test_demo_run_then_all_pages_render(app):
    app.sidebar.radio[0].set_value("◌ Guided Demo").run()
    next(b for b in app.button if "Run full demo" in b.label).click().run()
    assert not app.exception
    assert any("Demo complete" in s.value for s in app.success)
    for page in PAGES:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f"{page}: {app.exception}"
    # dashboard KPI row shows the 6 demo tickets
    app.sidebar.radio[0].set_value("◈ Command Centre").run()
    assert any(m.label == "Total signals" and m.value == "6" for m in app.metric)


def test_web_form_submission_and_validation(app):
    app.sidebar.radio[0].set_value("✦ Ticket Intake").run()
    next(b for b in app.button if "Analyse" in b.label).click().run()  # empty message
    assert any("message is required" in e.value for e in app.error)
    # Form widgets only commit on submit: set every value, then click once (no .run() in between).
    app.text_area[0].set_value("I was charged twice for order #5, Rs 100 debited two times.")
    app.text_input[1].set_value("ui@example.com")
    next(b for b in app.button if "Analyse" in b.label).click().run()
    assert not app.exception
    assert any("created and routed" in s.value for s in app.success)
