"""The day's hiring post, in one format for Telegram, Threads and LinkedIn (user, 2026-12-08):

    🚨 Hiring for <category> - <subcategory>:

    1. <title>
    <location> · <work mode>
    <company>
    <apply link>

    2. ...

    Need more <subcategory> jobs? <Apify Actor>
    Join the channel so you never miss daily jobs: <Telegram>
    Follow here for interview prep: <Instagram>

All jobs of a post share one category and subcategory (daily_jobs.py picks them that way); no "yesterday" labels.
`post()` is one message (Telegram, LinkedIn); `thread()` splits it into posts that each fit Threads' 500 characters.
"""

from __future__ import annotations

import html as _html
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))
MODES = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site", "on-site": "On-site"}


def place(j: dict) -> tuple[str, str]:
    """(location, work mode). "Remote (India)" -> ("India", "Remote"); "Remote" (worldwide) -> ("Anywhere", "Remote")."""
    where = (j.get("where") or "").strip()
    mode = MODES.get(str(j.get("work_mode") or "").lower(), "")
    if where.lower().startswith("remote"):
        inside = where[where.find("(") + 1:where.rfind(")")].strip() if "(" in where else ""
        return inside or "Anywhere", "Remote"
    return where, mode


def subject(jobs: list[dict]) -> tuple[str, str]:
    j = jobs[0] if jobs else {}
    cat, sub = (j.get("category") or "").strip(), (j.get("subcategory") or "").strip()
    if sub.lower() == cat.lower():
        sub = ""
    return cat or "Freshers", sub


def heading(jobs: list[dict]) -> str:
    cat, sub = subject(jobs)
    h = CFG["text"]["heading"].format(category=cat, subcategory=sub)
    return h if sub else h.replace(" - :", ":")


def job_block(n: int, j: dict, html: bool = False) -> str:
    e = _html.escape if html else (lambda s, quote=False: s)
    title = j["title"] if len(j["title"]) <= 90 else j["title"][:89].rsplit(" ", 1)[0].rstrip(" -,(/|") + "…"
    loc, mode = place(j)
    rows = [f"{n}. {e(title)}", " · ".join(x for x in (e(loc), mode) if x), e(j["company"])]
    if j.get("apply_url"):
        rows.append(e(j["apply_url"]))
    return "\n".join(r for r in rows if r)


def footer(jobs: list[dict], html: bool = False) -> list[str]:
    e = _html.escape if html else (lambda s: s)
    _, sub = subject(jobs)
    t, links = CFG["text"], CFG["links"]
    out = [t["more"].format(subcategory=sub or "fresher", **links)] if links.get("apify_url") else []
    return [e(x) for x in out + [t["channel"].format(**links), t["prep"].format(**links)]]


def post(jobs: list[dict], html: bool = False, limit: int = 0, tail: str = "") -> str:
    """One message. Jobs are dropped from the end, never cut, until it fits `limit` (0 = no limit)."""
    for k in range(len(jobs), 0, -1):
        head = _html.escape(heading(jobs), quote=False) if html else heading(jobs)  # Telegram's HTML refuses a bare "&"
        parts = [head] + [job_block(i, j, html) for i, j in enumerate(jobs[:k], 1)] + ["\n".join(footer(jobs, html))]
        text = "\n\n".join(parts + ([tail] if tail else []))
        if not limit or len(text) <= limit:
            return text
    return text[:limit]


def thread(jobs: list[dict], limit: int = 500, tag: str = "") -> list[str]:
    """The post as a Threads thread: the heading and as many whole jobs as fit, the next jobs in replies, the footer
    (and the topic tag, when it fits) in the last one. Every piece is <= `limit`."""
    pieces, cur = [], heading(jobs)
    for i, j in enumerate(jobs, 1):
        block = job_block(i, j)[:limit]
        if len(cur) + 2 + len(block) <= limit:
            cur += "\n\n" + block
        else:
            pieces.append(cur)
            cur = block
    end = "\n".join(footer(jobs))
    if len(cur) + 2 + len(end) <= limit:
        cur += "\n\n" + end
    else:
        pieces.append(cur)
        cur = end[:limit]
    if tag and len(cur) + 2 + len(tag) <= limit:
        cur += "\n\n" + tag
    return pieces + [cur]
