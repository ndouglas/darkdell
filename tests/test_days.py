import json
from datetime import date
from pathlib import Path

import pytest

import days

ROOT = Path(__file__).resolve().parent.parent

TIMELINE = {"entries": [
    {"id": "a", "kind": "book", "title": "A Book", "date": {"year": 2026, "month": 3, "day": 4},
     "end": {"year": 2026, "month": 3, "day": 9}, "tags": ["learning"],
     "description": "AGENT WORDS", "author": "X"},
    {"id": "b", "kind": "course", "title": "A Month Course", "date": {"year": 2025, "month": 6},
     "tags": ["learning"], "description": "AGENT WORDS"},
    {"id": "c", "kind": "tool", "title": "Not His Learning", "date": {"year": 2026, "month": 12, "day": 22},
     "tags": ["infra"]},
]}
DAILY = [
    {"date": "2026-12-01", "mathacademy": {"xp": 30, "tasks": [{"type": "Lesson", "name": "A `Topic`", "xp": 30}]},
     "cards": {"ml": 4, "tensors": 2}, "rowing": {"km": 2, "minutes": 10}, "posts": [{"title": "P", "href": "https://x"}]},
    {"date": "2026-12-02", "notebooks": [{"id": "n/1", "title": "Notebook `One`", "event": "completed"},
                                          {"id": "n/1", "title": "Notebook `One`", "event": "started"}],
     "questions": 5, "reading": [{"kind": "read", "title": "A Paper", "href": "https://y"}]},
    {"date": "2026-12-03", "rowing": {"km": 2, "minutes": 10}},
]


@pytest.fixture
def record():
    return days.normalize(TIMELINE, DAILY)


def test_normalize_keeps_labels_and_numbers_only(record):
    assert [s["title"] for s in record["spans"]] == ["A Book", "A Month Course"]
    text = json.dumps(record)
    for left_out in ("AGENT WORDS", "Not His", "https://", "rowing", "km"):
        assert left_out not in text
    assert "2026-12-03" not in record["days"]  # rowing alone is not study
    assert record["days"]["2026-12-01"]["tasks"] == [["Lesson", "A Topic", 30]]
    assert record["days"]["2026-12-02"]["notebooks"][0] == ["Notebook One", "completed"]
    assert record["through"] == "2026-12-02"


def test_only_dated_days_are_marked(record):
    marks = days.collect_days(record, {})
    assert set(marks) == {"2026-03-04", "2026-03-09", "2026-12-01", "2026-12-02"}
    assert marks["2026-03-04"]["began"] == ["A Book"]
    assert marks["2026-03-09"]["ended"] == ["A Book"]


def make_site(tmp_path, record):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "base.html").write_text("<body>${content}</body>")
    (tmp_path / "content" / "pages").mkdir(parents=True)
    (tmp_path / "content" / "pages" / "index.md").write_text("# Home")
    d = tmp_path / "content" / "days"
    d.mkdir(parents=True)
    (d / "record.json").write_text(json.dumps(record))
    return d


def build(tmp_path):
    from build import build_site
    build_site(tmp_path)
    return tmp_path / "public" / "days"


def test_month_page_marks_held_days_and_leaves_quiet_days_plain(tmp_path, record):
    record["days"]["2026-08-20"] = dict(record["days"]["2026-12-01"])  # the daily record begins in August
    record["through"] = "2026-12-05"
    make_site(tmp_path, record)
    page = (build(tmp_path) / "2026" / "12" / "index.html").read_text()
    assert '<td class="on"><a href="/days/2026/12/01/"' in page
    assert "<td>3</td>" in page
    quiet = (build(tmp_path) / "2026" / "10" / "index.html").read_text()  # a quiet month inside the record has its page
    assert 'class="on"' not in quiet and "<td>15</td>" in quiet


def test_before_the_record_only_months_that_hold_something_and_no_scoring_words(tmp_path, record):
    make_site(tmp_path, record)
    out = build(tmp_path)
    assert (out / "2026" / "03" / "04" / "index.html").exists() and (out / "2026" / "03" / "index.html").exists()
    assert not (out / "2025" / "07").exists() and not (out / "2026" / "05").exists()  # nothing there, and no record yet
    for f in out.rglob("index.html"):
        text = f.read_text().lower()
        for word in ("streak", "score", "target", "goal", "missed", "<script", "red"):
            assert word not in text.replace("reviewed", "").replace("cards reviewed", ""), (f, word)


def test_day_page_shows_what_it_held(tmp_path, record):
    make_site(tmp_path, record)
    page = (build(tmp_path) / "2026" / "12" / "02" / "index.html").read_text()
    assert "Notebook: Notebook One (started)" in page and "Questions: 5" in page
    assert "Read: A Paper" in page and "https://" not in page
    one = (build(tmp_path) / "2026" / "12" / "01" / "index.html").read_text()
    assert "Math Academy: 30 XP" in one and "Lesson: A Topic (30 XP)" in one and "ML 4, Tensors 2" in one
    assert "day-note" not in page


def test_his_file_marks_a_day_and_shows_verbatim(tmp_path, record):
    d = make_site(tmp_path, record)
    (d / "2026" / "12").mkdir(parents=True)
    (d / "2026" / "12" / "15.md").write_text("Worked *late*.")
    (d / "2026" / "12" / "16.md").write_text("")  # an empty file still marks the day
    out = build(tmp_path)
    assert "Worked <em>late</em>." in (out / "2026" / "12" / "15" / "index.html").read_text()
    assert (out / "2026" / "12" / "16" / "index.html").exists()


def test_bad_note_name_fails(tmp_path, record):
    d = make_site(tmp_path, record)
    (d / "2026" / "13").mkdir(parents=True)
    (d / "2026" / "13" / "01.md").write_text("x")
    with pytest.raises(ValueError):
        build(tmp_path)


def test_index_has_three_charts_and_no_script(tmp_path, record):
    make_site(tmp_path, record)
    page = (build(tmp_path) / "index.html").read_text()
    assert page.count('<svg class="chart"') == 3 and "begins 1 Dec 2026" in page
    assert "<script" not in page


def test_no_record_means_no_section(tmp_path):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "base.html").write_text("${content}")
    from build import build_site
    build_site(tmp_path)
    assert not (tmp_path / "public" / "days").exists()


def test_every_theme_defines_the_day_colours_and_nav_links_to_days():
    for theme in ("consumed", "garish", "clean"):
        css = (ROOT / "themes" / theme / "style.css").read_text()
        for var in ("--days-mark:", "--days-mark-ink:", "--days-soft:", "--days-ink:", "--days-line:"):
            assert var in css, (theme, var)
    assert 'href="/days/"' in (ROOT / "templates" / "base.html").read_text()


def test_numbers_are_coerced_so_remote_text_cannot_become_markup():
    bad = [{"date": "2026-12-01", "mathacademy": {"xp": "30", "tasks": [{"type": "L", "name": "n", "xp": "5"}]},
            "questions": "2"}]
    r = days.normalize({"entries": []}, bad)
    assert r["days"]["2026-12-01"]["tasks"] == [["L", "n", 5]] and r["days"]["2026-12-01"]["questions"] == 2
    with pytest.raises(ValueError):
        days.normalize({"entries": []}, [{"date": "2026-12-01", "questions": "<b>q</b>"}])


def test_titles_and_unknown_events_are_escaped_and_do_not_break_the_build(tmp_path, record):
    held = days.collect_days(record, {})["2026-12-02"]
    held["notebooks"] = [["<i>x</i>", "updated"], ["B", "started"]]
    html = days.render_day("2026-12-02", held, None, None)
    assert "&lt;i&gt;x&lt;/i&gt; (updated)" in html and "<i>x" not in html


def test_empty_record_still_builds(tmp_path):
    make_site(tmp_path, {"through": "2026-12-02", "days": {}, "spans": []})
    assert (build(tmp_path) / "index.html").exists()


def test_approximate_dates_mark_no_day():
    t = {"entries": [{"id": "z", "kind": "cards", "title": "Z", "date": {"year": 2026, "month": 5, "day": 2, "approx": True},
                      "tags": ["learning"]}]}
    r = days.normalize(t, [{"date": "2026-06-01", "questions": 1}])
    assert set(days.collect_days(r, {})) == {"2026-06-01"}


def test_chart_year_range_is_inclusive_of_last_year_only(record):
    assert "2025 to 2026" in days.chart_spans(record)


def test_stylesheet_has_fallbacks_for_no_script():
    css = (ROOT / "themes" / "days.css").read_text()
    assert "var(--days-mark)" not in css and "var(--days-mark, " in css


def test_days_after_the_record_ends_are_not_shown_as_quiet(tmp_path, record):
    html = days.render_month(2026, 12, {}, None, None, date(2026, 12, 25))
    assert '<td>25</td>' in html and '<td class="ahead">26</td>' in html
