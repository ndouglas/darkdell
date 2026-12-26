#!/usr/bin/env python3
"""The days section: a calendar and a few charts, built from a public record.

`python days.py` refreshes content/days/record.json from what bottomuplabs.ai
already publishes (its timeline and learning record). `build.py` reads that
file; it never touches the network. Nothing here writes a word for anyone: it
shows labels and numbers, plus whatever he puts in content/days/YYYY/MM/DD.md.
"""

import calendar
import json
import math
import re
import sys
import urllib.request
from datetime import date, timedelta
from html import escape
from pathlib import Path

import markdown

TIMELINE_URL = "https://bottomuplabs.ai/timeline.json"
DAYS_URL = "https://blog.bottomuplabs.ai/days.json"
NOTEBOOK_ORDER = ["started", "completed"]
SUBJECTS = {"dsa": "DSA", "ml": "ML"}


# ---------------------------------------------------------------------------
# The record: what the public files say about him, nothing else
# ---------------------------------------------------------------------------

def _plain(title: str) -> str:
    return re.sub(r"[`*]", "", title)


def normalize(timeline: dict, daily: list) -> dict:
    """Reduce the two public files to the small record the section needs.

    Kept: his learning entries' kind, title and dates, and each day's Math
    Academy work, cards per subject, notebooks, question and system-design
    counts and reading. Dropped: every description (the agents' prose), links,
    posts (they are posts on his own blog) and rowing (not study).
    """
    spans = []
    for e in timeline["entries"]:
        if "learning" not in e.get("tags", []):
            continue

        def fmt(d):
            return "-".join(f"{d[k]:02d}" if k != "year" else str(d[k])
                            for k in ("year", "month", "day") if k in d)
        end = e.get("end")
        spans.append({
            "kind": e["kind"], "title": _plain(e["title"]), "start": fmt(e["date"]),
            "end": fmt(end) if end else None,
            "approx": bool(e["date"].get("approx") or (end or {}).get("approx")),
        })

    days: dict[str, dict] = {}
    for d in daily:
        ma = d.get("mathacademy") or {}
        item = {
            "xp": int(ma.get("xp", 0)),
            "tasks": [[str(t["type"]), _plain(t["name"]), int(t["xp"])] for t in ma.get("tasks", [])],
            "cards": {str(k): int(v) for k, v in (d.get("cards") or {}).items()},
            "notebooks": [[_plain(n["title"]), str(n["event"])] for n in d.get("notebooks", [])],
            "questions": int(d.get("questions", 0)),
            "system_design": int(d.get("system_design", 0)),
            "reading": [_plain(r["title"]) for r in d.get("reading", [])],
        }
        if any(item.values()):
            days[d["date"]] = item
    return {"through": max(days, default=date.today().isoformat()), "days": days, "spans": spans}


def fetch(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def refresh(path: Path) -> None:
    record = normalize(fetch(TIMELINE_URL), fetch(DAYS_URL))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")


# ---------------------------------------------------------------------------
# Marks: which days held something, and what
# ---------------------------------------------------------------------------

def _parts(s: str) -> list[int]:
    return [int(x) for x in s.split("-")]


def collect_days(record: dict, notes: dict[str, str]) -> dict[str, dict]:
    """Map ISO day -> what it held (see `day()`), only for days that held something."""
    out: dict[str, dict] = {}

    def day(iso):
        return out.setdefault(iso, {"xp": 0, "tasks": [], "cards": {}, "notebooks": [], "questions": 0,
                                  "system_design": 0, "reading": [], "began": [], "ended": [], "note": ""})

    for iso, d in record["days"].items():
        day(iso).update(d)
    for s in record["spans"]:
        if len(_parts(s["start"])) == 3 and not s["approx"]:
            day(s["start"])["began"].append(s["title"])
        if s["end"] and len(_parts(s["end"])) == 3 and not s["approx"]:
            day(s["end"])["ended"].append(s["title"])
    for iso, html in notes.items():
        day(iso)["note"] = html
    return out


def load_notes(content_dir: Path) -> dict[str, str]:
    """His own files, content/days/YYYY/MM/DD.md, as rendered HTML (may be empty)."""
    notes = {}
    for f in sorted(content_dir.glob("*/*/*.md")):
        y, m, d = f.parent.parent.name, f.parent.name, f.stem
        iso = date(int(y), int(m), int(d)).isoformat()  # a bad name fails loudly
        notes[iso] = markdown.markdown(f.read_text(), extensions=["fenced_code", "tables", "footnotes"])
    return notes


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def _month_name(y, m):
    return f"{calendar.month_name[m]} {y}"


def _months(first: date, last: date):
    y, m = first.year, first.month
    while (y, m) <= (last.year, last.month):
        yield y, m
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def _first_day(record: dict, marks: dict) -> date:
    firsts = [date(*(_parts(s["start"]) + [1, 1])[:3]) for s in record["spans"]]
    firsts += [date.fromisoformat(i) for i in marks]
    return min(firsts, default=date.fromisoformat(record["through"]))


def render_month(y: int, m: int, marks: dict, prev, nxt, last: date | None = None) -> str:
    html = f'<h1>{_month_name(y, m)}</h1>\n<table class="cal">\n<thead><tr>'
    html += "".join(f"<th scope=\"col\">{n}</th>" for n in calendar.day_abbr)
    html += "</tr></thead>\n<tbody>\n"
    for week in calendar.Calendar().monthdayscalendar(y, m):
        html += "<tr>"
        for d in week:
            if not d:
                html += "<td></td>"
                continue
            iso = date(y, m, d).isoformat()
            if iso in marks:
                label = f"{d} {calendar.month_name[m]}, something held"
                html += f'<td class="on"><a href="/days/{y}/{m:02d}/{d:02d}/" aria-label="{label}">{d}</a></td>'
            elif last and date(y, m, d) > last:
                html += f'<td class="ahead">{d}</td>'  # not a quiet day: one the record hasn't reached
            else:
                html += f"<td>{d}</td>"
        html += "</tr>\n"
    html += "</tbody>\n</table>\n"
    links = []
    if prev:
        links.append(f'<a href="/days/{prev[0]}/{prev[1]:02d}/">&larr; {_month_name(*prev)}</a>')
    links.append('<a href="/days/">All months</a>')
    if nxt:
        links.append(f'<a href="/days/{nxt[0]}/{nxt[1]:02d}/">{_month_name(*nxt)} &rarr;</a>')
    return html + '<p class="cal-nav">' + " ".join(links) + "</p>"


def render_day(iso: str, held: dict, prev, nxt) -> str:
    d = date.fromisoformat(iso)
    html = f"<h1>{d.day} {calendar.month_name[d.month]} {d.year}</h1>\n"
    html += f'<p class="day-weekday">{calendar.day_name[d.weekday()]}</p>\n<ul class="day-facts">\n'
    if held["xp"] or held["tasks"]:
        html += f"  <li>Math Academy: {held['xp']} XP\n    <ul>\n"
        for kind, name, xp in held["tasks"]:
            html += f"      <li>{escape(kind)}: {escape(name)} ({xp} XP)</li>\n"
        html += "    </ul></li>\n"
    if held["cards"]:
        cards = ", ".join(f"{escape(SUBJECTS.get(k, k.title()))} {n}" for k, n in held["cards"].items())
        html += f"  <li>Cards reviewed: {cards}</li>\n"
    for title, what in sorted(held["notebooks"], key=lambda n: NOTEBOOK_ORDER.index(n[1]) if n[1] in NOTEBOOK_ORDER else 9):
        html += f"  <li>Notebook: {escape(title)} ({escape(what)})</li>\n"
    if held["questions"]:
        html += f"  <li>Questions: {held['questions']}</li>\n"
    if held["system_design"]:
        html += f"  <li>System design: {held['system_design']}</li>\n"
    for title in held["reading"]:
        html += f"  <li>Read: {escape(title)}</li>\n"
    for title in held["began"]:
        html += f"  <li>Began: {escape(title)}</li>\n"
    for title in held["ended"]:
        html += f"  <li>Ended: {escape(title)}</li>\n"
    html += "</ul>\n"
    if held["note"]:
        html += f'<div class="day-note">{held["note"]}</div>\n'
    links = []
    if prev:
        links.append(f'<a href="{_day_url(prev)}">&larr; {prev}</a>')
    links.append(f'<a href="/days/{d.year}/{d.month:02d}/">{_month_name(d.year, d.month)}</a>')
    if nxt:
        links.append(f'<a href="{_day_url(nxt)}">{nxt} &rarr;</a>')
    return html + '<p class="cal-nav">' + " ".join(links) + "</p>"


def _day_url(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"/days/{y}/{m}/{d}/"


# ---------------------------------------------------------------------------
# Charts: plain SVG, no script; colours come from the theme's variables
# ---------------------------------------------------------------------------

W = 360  # the drawing's width; the page caps it so type stays readable


def _svg(title: str, desc: str, height: int, body: str) -> str:
    return (
        f'<svg class="chart" viewBox="0 0 {W} {height}" role="img" aria-label="{escape(title)}. {escape(desc)}">'
        f"<title>{escape(title)}</title>{body}</svg>"
    )


def _fig(title: str, svg: str, note: str = "") -> str:
    return f'<figure><figcaption>{escape(title)}</figcaption>\n{svg}\n{note}</figure>\n'


def _t(s: str, end: bool = False) -> float:
    """Fractional year for a date string of year, month or day precision."""
    p = _parts(s)
    if len(p) == 1:
        return p[0] + (1 if end else 0)
    if len(p) == 2:
        return p[0] + (p[1] - 1 + (1 if end else 0)) / 12
    return p[0] + (date(*p).timetuple().tm_yday - 1 + (1 if end else 0)) / 366


def chart_spans(record: dict) -> str:
    """Things he took up, by kind, across the years: one bar per entry."""
    spans = record["spans"]
    if not spans:
        return ""
    kinds = list(dict.fromkeys(s["kind"] for s in spans))
    items = []
    for s in spans:
        a = _t(s["start"])
        b = _t(s["end"], True) if s["end"] else a
        items.append((s["kind"], a, b, s["title"]))
    y0 = int(min(i[1] for i in items))
    t0 = float(y0)
    t1 = max([i[2] for i in items] + [_t(record["through"], True)])
    left, right, pw = 66, 8, W - 66 - 8
    px = lambda t: left + (t - t0) / (t1 - t0) * pw
    body, y = "", 6
    for k in kinds:
        rows: list[float] = []  # end x of each row
        placed = []
        for kind, a, b, title in sorted(i for i in items if i[0] == k):
            xa = px(a); xb = max(px(b), xa + 3)
            r = next((i for i, e in enumerate(rows) if e + 2 <= xa), None)
            if r is None:
                rows.append(0); r = len(rows) - 1
            rows[r] = xb
            placed.append((xa, xb, r, title))
        h = len(rows) * 9 + 12
        body += f'<text class="ink" x="0" y="{y + 12}" font-size="10">{escape(k)}</text>'
        body += f'<line class="grid" x1="{left}" x2="{W - right}" y1="{y + h}" y2="{y + h}"/>'
        for xa, xb, r, title in placed:
            body += (f'<rect class="mark" x="{xa:.1f}" y="{y + 5 + r * 9}" width="{xb - xa:.1f}" '
                     f'height="6" rx="3"><title>{escape(title)}</title></rect>')
        y += h
    ticks = ""
    for yr in range(y0, math.ceil(t1)):
        x = px(float(yr))
        ticks += f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{y}"/>'
        ticks += f'<text class="ink" x="{x:.1f}" y="{y + 12}" font-size="9" text-anchor="middle">{yr}</text>'
    desc = f"{len(items)} entries in {len(kinds)} kinds, {y0} to {math.ceil(t1) - 1}."
    return _fig("Timeline entries, by kind", _svg("Learning entries by kind over the years", desc, y + 16, ticks + body))


def _bars(per: list, label, title: str, desc: str, every: int) -> str:
    """Bars for [(key, value)]; value labels when there are few of them."""
    top = max(v for _, v in per)
    left, right, h, base = 34, 8, 100, 112
    slot = (W - left - right) / len(per)
    bw = max(2.0, slot - 4)
    body = (f'<line class="grid" x1="{left}" x2="{W - right}" y1="{base}" y2="{base}"/>'
            f'<text class="ink" x="{left - 4}" y="{base - h + 6}" font-size="9" text-anchor="end">{top}</text>'
            f'<text class="ink" x="{left - 4}" y="{base}" font-size="9" text-anchor="end">0</text>')
    for i, (key, v) in enumerate(per):
        x = left + i * slot + (slot - bw) / 2
        if v:
            hh = max(v / top * h, 2)
            r = min(4.0, bw / 2, hh)
            body += (f'<path class="mark" d="M{x:.1f},{base} V{base - hh + r:.1f} q0,-{r} {r},-{r} h{bw - 2 * r:.1f} '
                     f'q{r},0 {r},{r} V{base} Z"><title>{escape(label(key))}: {v}</title></path>')
            if len(per) <= 12:
                body += f'<text class="ink" x="{x + bw / 2:.1f}" y="{base - hh - 3:.1f}" font-size="9" text-anchor="middle">{v}</text>'
        if i % every == 0:
            body += (f'<text class="ink" x="{x + bw / 2:.1f}" y="{base + 12}" font-size="9" '
                     f'text-anchor="middle">{escape(label(key, True))}</text>')
    return _fig(title, _svg(title, desc, base + 18, body))


def chart_months(record: dict) -> str:
    """Math Academy XP in each month, first month to last, quiet months included."""
    per: dict[tuple, int] = {}
    for iso, d in record["days"].items():
        y, m, _ = _parts(iso)
        per[(y, m)] = per.get((y, m), 0) + d["xp"]
    if not any(per.values()):
        return ""
    months = list(_months(date(*min(per), 1), date(*max(per), 1)))
    rows = [(k, per.get(k, 0)) for k in months]
    label = lambda k, short=False: (f"{calendar.month_abbr[k[1]]} {k[0] % 100:02d}" if short
                                    else _month_name(*k))
    every = -(-len(rows) // 8)
    desc = f"Math Academy XP a month, {label(months[0])} to {label(months[-1])}."
    return _bars(rows, label, "Math Academy XP, by month", desc, every)


def chart_weeks(record: dict) -> str:
    """Cards reviewed in each week, from the first week with cards."""
    per: dict[date, int] = {}
    for iso, d in record["days"].items():
        n = sum(d["cards"].values())
        if n:
            day = date.fromisoformat(iso)
            wk = day - timedelta(day.weekday())
            per[wk] = per.get(wk, 0) + n
    if not per:
        return ""
    w0, w1 = min(per), max(per)
    weeks = [w0 + timedelta(7 * i) for i in range((w1 - w0).days // 7 + 1)]
    label = lambda w, short=False: f"{w.day} {calendar.month_abbr[w.month]}" if short else f"Week of {_short(w)}"
    desc = f"Cards reviewed each week, {len(weeks)} weeks from {_short(w0)}."
    return _bars([(w, per.get(w, 0)) for w in weeks], label, "Cards reviewed, by week", desc, -(-len(weeks) // 8))


def _short(d: date) -> str:
    return f"{d.day} {calendar.month_abbr[d.month]} {d.year}"


# ---------------------------------------------------------------------------
# The section
# ---------------------------------------------------------------------------

CSS_LINK = '<link rel="stylesheet" href="/themes/days.css">\n'


def build_days_section(site_dir: Path, public: Path, render) -> None:
    """Write /days/. `render(title, html)` wraps a page in the site template."""
    content = site_dir / "content" / "days"
    record_file = content / "record.json"
    if not record_file.exists():
        return
    record = json.loads(record_file.read_text())
    marks = collect_days(record, load_notes(content))
    first = _first_day(record, marks)
    last = max([date.fromisoformat(record["through"])] + [date.fromisoformat(i) for i in marks])
    held = sorted(marks)
    # Every month since the daily record began, quiet ones too; before it, only months that hold something.
    began = min(record["days"], default="9999")[:7]
    months = [(y, m) for y, m in _months(first, last)
              if f"{y}-{m:02d}" >= began or any(i.startswith(f"{y}-{m:02d}") for i in held)] or [(last.year, last.month)]

    def write(rel: str, title: str, html: str):
        out = public / "days" / rel
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(render(title, CSS_LINK + html))

    for i, (y, m) in enumerate(months):
        write(f"{y}/{m:02d}", _month_name(y, m),
              render_month(y, m, marks, months[i - 1] if i else None,
                           months[i + 1] if i + 1 < len(months) else None, last))
    for i, iso in enumerate(held):
        write(iso.replace("-", "/"), iso,
              render_day(iso, marks[iso], held[i - 1] if i else None,
                         held[i + 1] if i + 1 < len(held) else None))

    ly, lm = months[-1]
    html = render_month(ly, lm, marks, None, None, last).split('<p class="cal-nav">')[0]
    html = html.replace("<h1>", "<h1>Days: ", 1)
    html += ('<p class="cal-source">The daily record begins %s; before it the calendar holds only dated milestones.</p>\n'
             % _short(date.fromisoformat(min(record["days"])))) if record["days"] else ""
    html += chart_spans(record) + chart_months(record) + chart_weeks(record)
    html += '<p class="cal-source">Source: the timeline and learning record at bottomuplabs.ai.</p>\n'
    html += "<h2>Months</h2>\n"
    for y in sorted({y for y, _ in months}, reverse=True):
        links = " ".join(
            f'<a href="/days/{y}/{m:02d}/">{calendar.month_abbr[m]}</a>'
            for yy, m in months if yy == y)
        html += f'<p class="cal-months"><b>{y}</b> {links}</p>\n'
    write("", "Days", html)


if __name__ == "__main__":
    refresh(Path(sys.argv[1] if len(sys.argv) > 1 else "content/days/record.json"))
    print("Record refreshed.")
