"""The top of the daily report email (user, 2026-11-27: "too boring, I don't see anything, the numbers never make
sense; I want to see what's suspicious, what you changed and why").

Second pass the same day (user: "less text, simple words, only what matters"). 2026-11-30 (read on a phone first
thing in the morning): no icons at all, one section to a row, no "changed lately". The mail is now only:
  subject      the verdict in a few words
  Tonight      a table: each thing that goes up, posted / skipped / not eligible / failed, with tonight's link
  Fix          problems only, one short line each (voice, posting, tomorrow's episode, tokens, numbers we could
               not fetch)
  Every platform - date  newest post views, views of the week's posts, followers and their change, per platform;
               when every newest post still has 0 views (the nightly run, minutes after posting), the numbers
               without tonight's posts, dated the day before; then the people who came to us
  This week    Instagram rates, each with last week's; no goals (user, 2026-11-29)
  Charts       PNG (Gmail drops SVG and scripts): views on day 1 per reel, saves+shares per 1k views, followers
  Drop-off     one line of arrows per path
Every table of the old report moves to the attached file.

2026-12-01 (user: links of everything in a table; "insta ke results double baar likhe hain"; "what can show us we are
getting closer to what we need"):
  Tonight's posts  a table: post, status, the link itself (the story links to the account's stories, the reel to the run)
  Goals            last 7 days, the week before, and the goal, for the numbers that grow the account (shares, saves,
                   comments, follows per 1,000 views; watch time; YouTube views and % watched). The goals come from
                   [dashboard.targets]; a goal is a column to read against, never a warning in Fix.
  Each reel        the last 7 reels at ~24 h, with their format (from the series title)
  By format        the same numbers per format over 14 days (roasts vs tips vs skits)
  Followers        per platform, followers and their change, views of the week's posts (no "newest post" column, and
                   no "people who came" table: those numbers were said twice)
The two day-1 bar charts went too: the "Each reel" table has the same numbers.

2026-12-06 (user: "16h old, day 1 in the next report" hid yesterday's shares/saves/watch; "goal last 7 days" and "each
reel - day 1" meant nothing; every platform's posts wanted, and watch % / swiped-away graphs per platform):
  Each post, last 7 per platform  Instagram reels, YouTube Shorts, Facebook reels, Threads posts, LinkedIn posts, each
                   post's numbers as they are now (no day-1 wait); posts under 2 h old are in Tonight's posts instead
  Last reel        % watched and % swiped away at the start, one bar per platform in its followers-chart color, and
                   YouTube's retention curve (Instagram's skip rate is reels_skip_rate; YouTube's "swiped" is the
                   views that were not engaged views; Facebook has no swipe number; Threads / LinkedIn are text)
  This week vs last week  the old "Goals", in plain words; still day-1 numbers, so new and old reels compare fairly

Like with like: a reel is judged by its views at ~24 h (snapshot nearest 24 h, 18-32 h after posting), never by
totals of reels of different ages. Raw numbers, rates and interpretation are kept apart.
"""

from __future__ import annotations

import html
import io
import re
import statistics
import subprocess
import tomllib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# dataviz reference palette (light surface; the email is read on white)
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, BLUE_DARK = "#257de0", "#1757ac"
GOOD, WARN, BAD = "#0aac23", "#fbb315", "#dc3c3d"
# text colors for a level (no icons, user 2026-11-30): problems are told apart by color and words only
LEVEL_TEXT = {"bad": "#b42323", "warn": "#8a5a00", "good": "#006c10", "ok": INK, "info": INK2}
UP_GOOD, DOWN_BAD = "#0a8a1f", "#c62828"
RANK = {"ok": 0, "good": 0, "info": 0, "warn": 1, "bad": 2}

DEFAULTS = {
    "reels_in_chart": 14,
    "changes_days": 3,      # changes.toml entries and commits this many days back
}
# No goals, no thresholds (user, 2026-11-29: "why is there any threshold; a warning or an error only when something
# failed or did not go as planned"). Numbers are shown as they are, with last week's for comparison; a warning or an
# error is kept for a post that did not go up, a wrong voice, a missing episode, an expiring token, or numbers we
# could not fetch.


# ---------- reels at 24 h ----------

def short_title(caption: str | None, n: int = 30) -> str:
    first = (caption or "").splitlines()[0] if caption else ""
    t = first.split(" | ")[0].strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def reels(ig: dict, history: list[dict], now: datetime) -> list[dict]:
    """Instagram reels of the window, oldest first, with views / saves+shares at ~24 h: the live numbers when the reel
    is 18-32 h old now, else the snapshot whose age is nearest 24 h in 18-32 h; None when no snapshot fits."""
    snaps = [(datetime.fromisoformat(s["at"]), (s.get("ig") or {}).get("posts") or {}) for s in history]
    out = []
    for m in ig.get("posts") or []:
        if m.get("media_product_type") not in (None, "REELS"):
            continue
        ts = m["ts"]
        age = (now - ts).total_seconds() / 3600
        v24 = ss24 = None
        if 18 <= age <= 32:
            v24, ss24 = m.get("views"), _ss(m.get("saved"), m.get("shares"))
        else:
            # (age h, views, saves+shares) seen for this reel; snapshots are ~1 a day at ~02:00 UTC, so a reel posted
            # in the afternoon is seen at ~12 h and ~36 h (2026-11-28: the 23 Nov and 25 Nov specials were missing)
            pts = sorted(((at - ts).total_seconds() / 3600, p["views"], _ss(p.get("saves"), p.get("shares")))
                         for at, posts in snaps if (p := posts.get(m["id"])) and p.get("views") is not None)
            if age > 32 and m.get("views") is not None:
                pts.append((age, m["views"], _ss(m.get("saved"), m.get("shares"))))
            near = [x for x in pts if 18 <= x[0] <= 32]
            lo = [x for x in pts if 6 <= x[0] < 24]
            hi = [x for x in pts if 24 <= x[0] <= 48]
            if near:
                _, v24, ss24 = min(near, key=lambda x: abs(x[0] - 24))
            elif lo and hi:  # straight line between the last look before 24 h and the first after
                (h1, v1, s1), (h2, v2, s2) = lo[-1], hi[0]
                f = (24 - h1) / (h2 - h1)
                v24 = round(v1 + f * (v2 - v1))
                ss24 = None if s1 is None or s2 is None else round(s1 + f * (s2 - s1))
        watch = m.get("ig_reels_avg_watch_time")
        out.append({"id": m["id"], "ts": ts, "age_h": age, "title": short_title(m.get("caption")), "views": m.get("views"),
                    "v24": v24, "ss24": ss24, "watch_s": watch / 1000 if watch else None, "permalink": m.get("permalink", ""),
                    **counts_at_24h(m, snaps, now)})
    return sorted(out, key=lambda r: r["ts"])


LIVE_KEYS = {"views": "views", "likes": "like_count", "comments": "comments_count", "saves": "saved", "shares": "shares"}


def counts_at_24h(m: dict, snaps: list, now: datetime) -> dict:
    """{"c24": {views, likes, comments, saves, shares} at ~24 h} the same way as v24 (the live numbers at 18-32 h, else
    the snapshot nearest 24 h, else a straight line across 24 h); a count nobody saw at that age is left out."""
    ts = m["ts"]
    age = (now - ts).total_seconds() / 3600
    pts = []
    for at, posts in snaps:
        p = posts.get(m["id"])
        if p and p.get("views") is not None:
            pts.append(((at - ts).total_seconds() / 3600, {k: p.get(k) for k in LIVE_KEYS}))
    if m.get("views") is not None:
        pts.append((age, {k: m.get(v) for k, v in LIVE_KEYS.items()}))
    pts.sort(key=lambda x: x[0])
    near = [x for x in pts if 18 <= x[0] <= 32]
    if near:
        return {"c24": min(near, key=lambda x: abs(x[0] - 24))[1]}
    lo = [x for x in pts if 6 <= x[0] < 24]
    hi = [x for x in pts if 24 <= x[0] <= 48]
    if lo and hi:
        (h1, a), (h2, b) = lo[-1], hi[0]
        f = (24 - h1) / (h2 - h1)
        return {"c24": {k: None if a.get(k) is None or b.get(k) is None else round(a[k] + f * (b[k] - a[k])) for k in LIVE_KEYS}}
    return {"c24": {}}


def _ss(saves, shares):
    return None if saves is None and shares is None else int(saves or 0) + int(shares or 0)


def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def per_1k(part, whole):
    return part / whole * 1000 if part is not None and whole else None


# ---------- the five numbers ----------

def snapshot_near(history: list[dict], when: datetime, slack_h: float = 18) -> dict | None:
    fit = [(abs((datetime.fromisoformat(s["at"]) - when).total_seconds()) / 3600, s) for s in history]
    fit = [f for f in fit if f[0] <= slack_h]
    return min(fit, key=lambda f: f[0])[1] if fit else None


def ig_views_total(s: dict | None) -> int | None:
    posts = ((s or {}).get("ig") or {}).get("posts")
    return sum(int(p["views"]) for p in posts.values() if p.get("views") is not None) if posts else None


def followers_per_1k(history: list[dict], cur: dict, start: datetime, end: datetime) -> float | None:
    """IG followers gained per 1,000 views gained between two snapshots (views summed over the posts both know,
    a post new since then counting from 0)."""
    a = snapshot_near(history, start)
    b = cur if end >= datetime.now(timezone.utc) - timedelta(hours=1) else snapshot_near(history, end)
    if not a or not b or not a.get("ig") or not b.get("ig"):
        return None
    gained_views = sum(int(p["views"]) - int(a["ig"]["posts"].get(pid, {}).get("views") or 0)
                       for pid, p in b["ig"]["posts"].items() if p.get("views") is not None)
    df = (b["ig"].get("followers") or 0) - (a["ig"].get("followers") or 0)
    return per_1k(df, gained_views) if gained_views > 0 else None


def five_numbers(rows: list[dict], history: list[dict], cur: dict, ig: dict, dm: dict, now: datetime) -> list[dict]:
    week, prev = now - timedelta(days=7), now - timedelta(days=14)
    last = [r for r in rows if r["ts"] >= week and r["v24"] is not None]
    before = [r for r in rows if prev <= r["ts"] < week and r["v24"] is not None]

    def ss_rate(rs):
        v = sum(r["v24"] for r in rs if r["ss24"] is not None)
        s = sum(r["ss24"] for r in rs if r["ss24"] is not None)
        return per_1k(s, v)
    acct = ((ig.get("account") or {}).get("values")) or {}
    week_dm = (dm or {}).get("week") or {}
    own = None
    if week_dm or acct.get("profile_links_taps") is not None:
        own = int(week_dm.get("dms", 0)) + int(acct.get("profile_links_taps") or 0)
    out = [
        {"key": "views_24h", "name": "Views on day 1", "how": "usual reel this week",
         "now": median(r["v24"] for r in last), "prev": median(r["v24"] for r in before), "fmt": "{:,.0f}"},
        {"key": "saves_shares_per_1k", "name": "Saves + shares", "how": "per 1,000 views",
         "now": ss_rate(last), "prev": ss_rate(before), "fmt": "{:.1f}"},
        {"key": "followers_per_1k", "name": "New followers", "how": "per 1,000 views",
         "now": followers_per_1k(history, cur, week, now), "prev": followers_per_1k(history, cur, prev, week), "fmt": "{:.2f}"},
        {"key": "watch_s", "name": "Watch time", "how": "usual reel this week",
         "now": median(r["watch_s"] for r in last if r["watch_s"]), "prev": median(r["watch_s"] for r in before if r["watch_s"]),
         "fmt": "{:.1f} s"},
        {"key": "own_channel_week", "name": "Came to us", "how": "DMs + link taps, 7 days",
         "now": own, "prev": None, "fmt": "{:,.0f}"},
    ]
    return out


# ---------- goals (2026-12-01) ----------

def rate_24h(rows: list[dict], key: str) -> float | None:
    """`key` per 1,000 views over these reels, both at ~24 h (reels missing either are left out)."""
    pairs = [(r["c24"].get(key), r["c24"].get("views")) for r in rows if r.get("c24")]
    pairs = [(a, v) for a, v in pairs if a is not None and v]
    return per_1k(sum(a for a, _ in pairs), sum(v for _, v in pairs)) if pairs else None


def yt_week(yt: dict, start: datetime, end: datetime) -> list[dict]:
    """Shorts published in [start, end) and at least 20 h old by `end`, so tonight's 0 is not counted."""
    out = []
    for v in yt.get("videos") or []:
        t = _when(v.get("publishedAt") or v.get("published"))
        if t and start <= t < end and t <= end - timedelta(hours=20):
            out.append(v)
    return out


def goals(rows: list[dict], history: list[dict], cur: dict, yt: dict, now: datetime, targets: dict) -> list[dict]:
    """The numbers that grow the account: last 7 days, the 7 before, and the goal ([dashboard.targets])."""
    week, prev = now - timedelta(days=7), now - timedelta(days=14)
    last = [r for r in rows if r["ts"] >= week]
    before = [r for r in rows if prev <= r["ts"] < week]
    ytl, ytb = yt_week(yt, week, now), yt_week(yt, prev, week)

    def yt_med(vs, key):
        return median(float(v[key]) for v in vs if v.get(key) is not None)
    out = [
        ("ig_views_24h", "Instagram views per reel", "a typical reel after 24 hours", median(r["v24"] for r in last),
         median(r["v24"] for r in before), "{:,.0f}"),
        ("shares_per_1k", "Instagram shares", "for every 1,000 views", rate_24h(last, "shares"), rate_24h(before, "shares"), "{:.1f}"),
        ("saves_per_1k", "Instagram saves", "for every 1,000 views", rate_24h(last, "saves"), rate_24h(before, "saves"), "{:.1f}"),
        ("comments_per_1k", "Instagram comments", "for every 1,000 views", rate_24h(last, "comments"),
         rate_24h(before, "comments"), "{:.1f}"),
        ("followers_per_1k", "Instagram new followers", "for every 1,000 views", followers_per_1k(history, cur, week, now),
         followers_per_1k(history, cur, prev, week), "{:.2f}"),
        ("watch_s", "Instagram watch time", "a typical reel, seconds watched", median(r["watch_s"] for r in last if r["watch_s"]),
         median(r["watch_s"] for r in before if r["watch_s"]), "{:.1f} s"),
        ("yt_views", "YouTube views per Short", "a typical Short", yt_med(ytl, "viewCount"), yt_med(ytb, "viewCount"), "{:,.0f}"),
        ("yt_percent", "YouTube % watched", "a typical Short", yt_med(ytl, "avg_percent"), yt_med(ytb, "avg_percent"), "{:.0f}%"),
    ]
    return [{"key": k, "name": n, "how": h, "now": a, "prev": b, "fmt": f, "goal": (targets or {}).get(k)}
            for k, n, h, a, b, f in out]


def goal_color(m: dict) -> str:
    """Green at the goal, amber past half of it, red below; grey without a number or a goal."""
    if m["now"] is None or not m.get("goal"):
        return INK2
    share = m["now"] / m["goal"]
    return UP_GOOD if share >= 1 else "#8a5a00" if share >= 0.5 else DOWN_BAD


def reel_format(ts: datetime, series_dir: Path | None) -> str:
    """The episode's format from its series title ("Interview Roast #2 | ..." -> "Interview Roast"), by the IST date it
    went up (the nightly run posts that date's file); "Other" for a special or a day without a file."""
    sd = series_dir or (ROOT / "series")
    f = sd / f"{ts.astimezone(IST):%Y-%m-%d}.txt"
    if not f.is_file():
        return "Other"
    m = re.search(r"(?im)^title:\s*(.+)$", f.read_text(encoding="utf-8"))
    if not m:
        return "Other"
    return re.sub(r"\s*#\d+\s*$", "", m.group(1).split("|")[0].strip()) or "Other"


def yt_for(r: dict, yt: dict) -> dict | None:
    """The Short that went up the same IST day as this reel."""
    day = r["ts"].astimezone(IST).date()
    for v in yt.get("videos") or []:
        t = _when(v.get("publishedAt") or v.get("published"))
        if t and t.astimezone(IST).date() == day:
            return v
    return None


def by_format(rows: list[dict], now: datetime, series_dir: Path | None, days: int = 14) -> list[dict]:
    since = now - timedelta(days=days)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if r["ts"] >= since and r["v24"] is not None:
            groups.setdefault(reel_format(r["ts"], series_dir), []).append(r)
    out = [{"format": k, "reels": len(v), "views": median(r["v24"] for r in v), "shares": rate_24h(v, "shares"),
            "saves": rate_24h(v, "saves"), "watch": median(r["watch_s"] for r in v if r["watch_s"])} for k, v in groups.items()]
    return sorted(out, key=lambda g: -(g["shares"] or 0))


def fmt(m: dict, v) -> str:
    return "–" if v is None else m["fmt"].format(v)


def trend(m: dict) -> str:
    """'+9% vs last week' (no arrows: user, 2026-11-30)."""
    if m["now"] is None or m["prev"] is None or not m["prev"]:
        return ""
    ch = (m["now"] - m["prev"]) / abs(m["prev"])
    return f"{'+' if ch > 0 else '−' if ch < 0 else ''}{abs(ch):.0%} vs last week"


def trend_color(m: dict) -> str:
    """Green when the number went up, red when it went down: every Instagram rate here is better higher."""
    if m["now"] is None or m["prev"] is None or m["now"] == m["prev"]:
        return INK2
    return UP_GOOD if m["now"] > m["prev"] else DOWN_BAD


# ---------- watch list ----------

def watch_items(folder: Path, day: str, rows: list[dict], steps: list[tuple[str, str, str]], tokens: list[dict],
                voice_line: dict, models: dict, cur: dict, history: list[dict], ig: dict, yt: dict, now: datetime,
                settings: dict, series_dir: Path | None = None, others: dict | None = None) -> list[dict]:
    """[{level, title, detail}] - bad first. Only what failed or did not go as planned gets a line; numbers that are
    low or high are not problems (they are in "Every platform"), so there is no flop / stuck / dropped warning."""
    items, passed = [], []

    def add(level, title, detail=""):
        items.append({"level": level, "title": title, "detail": detail})

    # 1. did everything post (the old report's whole table, now one line unless something failed)
    failed = [(n, st) for n, st, _ in steps if st not in ("success", "skipped", "", "partial")]
    half = [n for n, st, _ in steps if st == "partial"]
    if failed:
        add("bad", "Not posted: " + ", ".join(n for n, _ in failed), "open the run to see why")
    if half:
        add("bad", "Half posted: " + ", ".join(half), "the first post is up, the rest was refused; open the run to see why")
    if steps and not failed and not half:
        passed.append("posted")
    # 2. the reel itself: voice check (2026-11-27), TTS fallback (quota)
    if voice_line.get("line"):
        if voice_line.get("warn"):
            line = voice_line["line"]
            if "reel FAILED" in line:
                add("bad", "Reel voice wrong, reel held back", "the voice check failed and no good take could replace it")
            elif "reel REBUILT" in line:
                add("warn", "Reel voice was fixed", "a bad take was rebuilt from the other takes: watch the reel once")
            else:
                add("warn", "A variant's voice was wrong", "that variant was not posted (YouTube got the main reel)")
        else:
            passed.append("voice ok")
    tts = (models or {}).get("voice") or {}
    skipped = [t for t in tts.get("tried", []) if not str(t.get("outcome", "")).startswith("used")]
    if skipped:
        add("warn", "Backup voice model used", f"{tts.get('model')} (Gemini free quota likely used up)")
    # 3. tomorrow's episode (2026-11-23: no file -> the AI pipeline wrote a promo reel instead)
    sd = series_dir or (ROOT / "series")
    try:
        tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        if sd.is_dir():
            if (sd / f"{tomorrow}.txt").is_file():
                passed.append("tomorrow's episode ready")
            else:
                add("warn", f"No episode for {date.fromisoformat(tomorrow):%d %b}",
                    f"series/{tomorrow}.txt missing: the AI will write tomorrow's reel")
    except ValueError:
        pass
    # 4. numbers we could not fetch tonight (a platform's API failed): the report would silently show nothing
    for key, name in (("fb", "Facebook"), ("th", "Threads"), ("tg", "Telegram"), ("li", "LinkedIn"), ("dm", "DM bot")):
        note = ((others or {}).get(key) or {}).get("note")
        if note:
            add("warn", f"{name} numbers missing tonight", str(note)[:140])
    for name, d in (("Instagram", ig), ("YouTube", yt)):
        if d.get("error") or d.get("note"):
            add("warn", f"{name} numbers missing tonight", str(d.get("error") or d.get("note"))[:140])
    # 8. tokens about to expire
    for tk in tokens:
        if tk.get("warn") and tk.get("line"):
            add("bad", "A login token needs renewing", tk["line"][:120])
    # (what recent changes said to watch is no longer listed: the "Changed lately" section is gone, user 2026-11-30)
    items.sort(key=lambda i: -RANK[i["level"]])
    return items, passed


# ---------- what changed ----------

def recent_changes(now: datetime, days: int, path: Path | None = None) -> list[dict]:
    """changes.toml entries of the last `days` days, newest first."""
    f = path or (ROOT / "changes.toml")
    if not f.is_file():
        return []
    try:
        entries = tomllib.loads(f.read_text(encoding="utf-8")).get("change", [])
    except tomllib.TOMLDecodeError:
        return []
    cutoff = (now - timedelta(days=days)).date()
    out = []
    for e in entries:
        try:
            d = e["date"] if isinstance(e["date"], date) else date.fromisoformat(str(e["date"]))
        except (KeyError, ValueError):
            continue
        if d >= cutoff:
            out.append({**e, "date": d.isoformat()})
    return sorted(out, key=lambda e: e["date"], reverse=True)


AREAS = [("tools/voice-generator", "voice"), ("tools/caption-maker", "captions"), ("tools/composer", "video render"),
         ("tools/report", "this report"), ("tools/script-writer", "AI scripts"), ("tools/visual-capture", "screenshots"),
         ("tools/instagram-dm", "DM bot"), ("cloudflare/instagram-dm", "DM bot"), ("tools/", "publishing"),
         ("series/", "episode scripts"), (".github/", "nightly workflow"), ("run.py", "pipeline"), ("tests/", "tests")]


def human_commits(since: datetime, repo: Path | None = None) -> list[dict]:
    """Commits not made by the bot (stats/history), with the parts of the pipeline they touched."""
    try:
        r = subprocess.run(["git", "-C", str(repo or ROOT), "log", f"--since={since.isoformat()}", "--no-merges",
                            "--format=@@%h|%an|%ad|%s", "--date=short", "--name-only"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    out, cur = [], None
    for line in r.stdout.splitlines():
        if line.startswith("@@"):
            h, author, d, subject = line[2:].split("|", 3)
            cur = None if author == "reel-bot" or subject.startswith(("stats:", "history:")) else {
                "hash": h, "date": d, "subject": subject, "areas": []}
            if cur:
                out.append(cur)
        elif cur and line.strip():
            area = next((name for prefix, name in AREAS if line.startswith(prefix)), None)
            if area and area not in cur["areas"]:
                cur["areas"].append(area)
    return out


# ---------- charts ----------

def _fig(w: float = 7.2, h: float = 3.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    fig.patch.set_facecolor("white")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return plt, fig, ax


def _png(plt, fig) -> bytes:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def chart_views(rows: list[dict], n: int) -> bytes | None:
    """Day-1 views per reel, every reel labelled with its number (no flop / goal colors: a low reel is not an error)."""
    rs = [r for r in rows if r["v24"] is not None][-n:]
    if len(rs) < 3:
        return None
    plt, fig, ax = _fig()
    xs = range(len(rs))
    colors = [BLUE] * (len(rs) - 1) + [BLUE_DARK]
    ax.bar(xs, [r["v24"] for r in rs], color=colors, width=0.68, edgecolor="white", linewidth=1.5)
    for i, r in enumerate(rs):
        ax.text(i, r["v24"], f"{r['v24']:,}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.set_xticks(list(xs), [r["ts"].strftime("%d %b") for r in rs], rotation=0, fontsize=7)
    ax.set_title("Instagram views on day 1, each reel   (dark = newest)", fontsize=10, color=INK, loc="left")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    return _png(plt, fig)


def chart_saves(rows: list[dict], n: int) -> bytes | None:
    rs = [r for r in rows if r["v24"] and r["ss24"] is not None][-n:]
    if len(rs) < 3:
        return None
    plt, fig, ax = _fig(h=2.6)
    vals = [per_1k(r["ss24"], r["v24"]) for r in rs]
    xs = range(len(rs))
    ax.bar(xs, vals, color=[BLUE] * (len(rs) - 1) + [BLUE_DARK], width=0.68, edgecolor="white", linewidth=1.5)
    best = max(range(len(rs)), key=lambda i: vals[i])
    for i in {best, len(rs) - 1}:
        ax.text(i, vals[i], f"{vals[i]:.0f}", ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(list(xs), [r["ts"].strftime("%d %b") for r in rs], fontsize=7)
    ax.set_title("Saves + shares per 1,000 views, each reel", fontsize=10, color=INK, loc="left")
    return _png(plt, fig)


# Each platform keeps its color in every report (color follows the platform, never its rank). The six are the
# dataviz skill's categorical slots 1-6, checked with its validator (2026-12-05): CVD and normal-vision separation
# pass; four are under 3:1 on white, so every line also carries its name and number at its end.
FOLLOWER_LINES = (("Instagram", "ig", "followers", "#257de0"), ("YouTube", "yt", "subscribers", "#f47230"),
                  ("LinkedIn", "li", "followers", "#00b894"), ("Telegram", "tg", "subscribers", "#f2a600"),
                  ("Facebook", "fb", "followers", "#ee7fac"), ("Threads", "th", "followers", "#008a17"))


def follower_series(history: list[dict], cur: dict, days: int = 30,
                    now: datetime | None = None) -> tuple[list[tuple[str, str, list]], list[str]]:
    """([(platform, color, [(time, count), ...]), ...], platforms left out because every count is 0) over `days`.
    A platform with no count at all is simply absent; one whose counts are all 0 is named, not drawn (on 5 Dec Facebook
    and Threads read 0 every night, which looks like a fetch gap, and two flat lines at 0 would hide each other)."""
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    pts = [(datetime.fromisoformat(s["at"]), s) for s in history if datetime.fromisoformat(s["at"]) >= since] + [(now, cur)]
    drawn, zero = [], []
    for name, key, field, color in FOLLOWER_LINES:
        xy = []
        for t, s in pts:
            v = (s.get(key) or {}).get(field)
            try:
                xy.append((t, int(v)))
            except (TypeError, ValueError):
                continue
        if not xy:
            continue
        if all(v == 0 for _, v in xy):
            zero.append(name)
        else:
            drawn.append((name, color, xy))
    return drawn, zero


def chart_followers(history: list[dict], cur: dict, days: int = 30, now: datetime | None = None) -> bytes | None:
    """Followers of every platform on one chart (user, 2026-12-05: "same graph pr different colors"): one line per
    platform on a single axis (the counts are all small, 0-40, so one scale reads fine), a legend on top, and the
    platform's name + latest count at the end of its line."""
    series, zero = follower_series(history, cur, days, now)
    if not series:
        return None
    import matplotlib.dates as mdates
    from matplotlib.ticker import MaxNLocator
    plt_, fig, ax = _fig(h=3.2)
    for name, color, xy in series:
        xs, ys = [p[0] for p in xy], [p[1] for p in xy]
        ax.plot(xs, ys, color=color, linewidth=2, label=name, solid_capstyle="round")
        ax.plot([xs[-1]], [ys[-1]], "o", color=color, markersize=6, markeredgecolor="white", markeredgewidth=1.5)
    top = max(max(v for _, v in xy) for _, _, xy in series)
    ax.set_ylim(0, max(top * 1.15, 5))
    x0 = min(xy[0][0] for _, _, xy in series)
    x1 = max(xy[-1][0] for _, _, xy in series)
    span = max(x1 - x0, timedelta(days=1))
    ax.set_xlim(x0 - span * 0.02, x1 + span * 0.24)  # room on the right for the end labels
    # end labels in text ink, just right of the end dot, nudged apart so close lines (say 3 and 1) don't overlap
    gap = ax.get_ylim()[1] * 0.075
    ends = sorted(((xy[-1][1], name, xy[-1][0]) for name, _, xy in series), key=lambda e: e[0])
    placed: list[float] = []
    for y, name, t in ends:
        ly = max(y, placed[-1] + gap) if placed else y
        placed.append(ly)
        ax.annotate(f"{name} {y:,}", (t, y), xytext=(t + span * 0.02, ly), textcoords="data", fontsize=7.5,
                    color=INK, va="center", ha="left", annotation_clip=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(series), frameon=False, fontsize=7.5,
              labelcolor=INK, handlelength=1.6, columnspacing=1.2, borderaxespad=0.2)
    title = f"Followers, every platform ({days} days)"
    if zero:
        title += f"   ({', '.join(zero)}: 0, not drawn)"
    ax.set_title(title, fontsize=10, color=INK, loc="left", pad=22)
    return _png(plt_, fig)


# ---------- each post, every platform (user, 2026-12-06: "jese insta ki each reel ke results h, vese hi saare
# platforms ke each post ke results chahiye of last 7 posts/reels/shorts") ----------

PLATFORM_COLOR = {name: color for name, _, _, color in FOLLOWER_LINES}


def li_time(urn: str) -> datetime | None:
    """When a LinkedIn post went up: the top bits of its share id are milliseconds since 1970 (id >> 22)."""
    digits = re.sub(r"\D", "", urn or "")
    if not digits:
        return None
    try:
        return datetime.fromtimestamp((int(digits) >> 22) / 1000, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def c_n(v) -> str:
    n = _num(v)
    return "–" if n is None else f"{int(n):,}"


def c_s(seconds) -> str:
    return "–" if seconds is None else f"{seconds:.0f} s"


def c_p(percent) -> str:
    n = _num(percent)
    return "–" if n is None else f"{n:.0f}%"


def _ts(p: dict, *keys: str) -> datetime | None:
    if isinstance(p.get("ts"), datetime):
        return p["ts"]
    for k in keys:
        t = _when(p.get(k))
        if t:
            return t
    return None


def post_tables(ig: dict, yt: dict, others: dict, now: datetime, series_dir: Path | None = None, n: int = 7,
                min_age_h: float = 2) -> list[dict]:
    """Per platform its last `n` posts, newest first, with each post's numbers as they are now:
    [{"name", "cols", "rows": [{"when", "label", "url", "cells": [str, ...]}], "note"}]. Posts younger than `min_age_h`
    are left out: tonight's, minutes old at the nightly report, are in "Tonight's posts" with their links. A platform
    without posts gets no table. Numbers a platform does not give are "–", never a guess."""
    cutoff = now - timedelta(hours=min_age_h)
    out = []

    def table(name, cols, items, note):
        items = sorted((x for x in items if x["when"] and x["when"] <= cutoff), key=lambda x: x["when"], reverse=True)[:n]
        if items:
            out.append({"name": name, "cols": cols, "rows": items, "note": note})

    rows = []
    for m in ig.get("posts") or []:
        if m.get("media_product_type") not in (None, "REELS") or not m.get("ts"):
            continue
        fmt_ = reel_format(m["ts"], series_dir)
        w = _num(m.get("ig_reels_avg_watch_time"))
        rows.append({"when": m["ts"], "label": fmt_ if fmt_ != "Other" else short_title(m.get("caption"), 24),
                     "url": m.get("permalink", ""),
                     "cells": [c_n(m.get("views")), c_n(m.get("like_count")), c_n(m.get("comments_count")), c_n(m.get("shares")),
                               c_n(m.get("saved")), c_s(w / 1000 if w else None), c_p(m.get("reels_skip_rate"))]})
    table("Instagram reels", ["Views", "Likes", "Comments", "Shares", "Saves", "Watch", "Swiped"], rows,
          "Watch: average seconds watched. Swiped: % of plays swiped away in the first 3 seconds.")

    rows = []
    for v in yt.get("videos") or []:
        if v.get("public_at"):  # scheduled, not public yet
            continue
        av, ev = _num(v.get("analytics_views")), _num((v.get("extra") or {}).get("engagedViews"))
        rows.append({"when": _when(v.get("publishedAt") or v.get("published")), "label": short_title(v.get("title"), 24),
                     "url": f"https://youtube.com/shorts/{v['id']}" if v.get("id") else "",
                     "cells": [c_n(v.get("viewCount")), c_n(v.get("likeCount")), c_n(v.get("commentCount")),
                               c_p(v.get("avg_percent")), c_p(ev / av * 100 if av and ev is not None else None)]})
    table("YouTube Shorts", ["Views", "Likes", "Comments", "Watched", "Stayed"], rows,
          "Watched: average % of the Short seen. Stayed: % of views that kept watching (YouTube's engaged views); "
          "the rest swiped away. YouTube adds these two 2-3 days late.")

    rows = []
    for r in (others.get("fb") or {}).get("posts") or []:
        avg = _num(r.get("avg_ms"))
        rows.append({"when": _ts(r, "created_time"), "label": short_title(r.get("description"), 24),
                     "url": r.get("permalink_url", ""),
                     "cells": [c_n(r.get("plays")), c_n(r.get("likes")), c_n(r.get("comments")), c_n(r.get("shares")),
                               c_s(avg / 1000 if avg else None)]})
    table("Facebook reels", ["Plays", "Likes", "Comments", "Shares", "Watch"], rows,
          "Watch: average seconds watched. Facebook gives no swiped-away number.")

    rows = []
    for m in (others.get("th") or {}).get("posts") or []:
        rows.append({"when": _ts(m, "timestamp"), "label": short_title(m.get("text"), 24), "url": m.get("permalink", ""),
                     "cells": [c_n(m.get("views")), c_n(m.get("likes")), c_n(m.get("replies")), c_n(m.get("reposts")),
                               c_n(m.get("shares"))]})
    table("Threads posts", ["Views", "Likes", "Replies", "Reposts", "Shares"], rows,
          "Text posts (a list of jobs since 6 Dec), so no watch numbers.")

    li = others.get("li") or {}
    rows = []
    for u in li.get("post_ids") or []:
        if not li.get("posts"):  # the stats call failed: no table rather than a table of dashes
            break
        p = li["posts"].get(u) or {}  # a post LinkedIn sent no numbers for still gets its row, with "–"
        rows.append({"when": li_time(u), "label": "", "url": f"https://www.linkedin.com/feed/update/{u}/",
                     "cells": [c_n(p.get("impressions")), c_n(p.get("clicks")), c_n(p.get("likes")), c_n(p.get("comments")),
                               c_n(p.get("shares"))]})
    table("LinkedIn posts", ["Shown", "Clicks", "Likes", "Comments", "Shares"], rows,
          "Shown: times the post was on someone's screen. Clicks: taps on the post or its link. –: LinkedIn sent no "
          "numbers for that post.")
    return out


def last_reel_watch(ig: dict, yt: dict, others: dict, now: datetime, min_age_h: float = 12) -> list[dict]:
    """The newest reel / Short of each video platform that has watch numbers yet (at least `min_age_h` old, so
    tonight's few plays don't stand for the reel): [{"name", "color", "when", "watched": % of the reel seen on average,
    "swiped": % swiped away at the start}], None where the platform gives no such number. Threads and LinkedIn posts
    are text, no watch numbers. The reel's length comes from YouTube (the same video goes up everywhere that day)."""
    cut = now - timedelta(hours=min_age_h)

    def yt_when(v):
        return _when(v.get("publishedAt") or v.get("published"))

    def length_on(t: datetime) -> float | None:
        day = t.astimezone(IST).date()
        for v in yt.get("videos") or []:
            vt = yt_when(v)
            if vt and vt.astimezone(IST).date() == day and _num(v.get("duration_s")):
                return _num(v["duration_s"])
        return None
    out = []
    reels_ = sorted((m for m in ig.get("posts") or [] if m.get("media_product_type") in (None, "REELS") and m.get("ts")
                     and m["ts"] <= cut and (_num(m.get("ig_reels_avg_watch_time")) or _num(m.get("reels_skip_rate")) is not None)),
                    key=lambda m: m["ts"])
    if reels_:
        m = reels_[-1]
        w, length = _num(m.get("ig_reels_avg_watch_time")), length_on(m["ts"])
        out.append({"name": "Instagram", "when": m["ts"], "watched": w / 1000 / length * 100 if w and length else None,
                    "swiped": _num(m.get("reels_skip_rate"))})
    vs = sorted((v for v in yt.get("videos") or [] if _num(v.get("avg_percent")) is not None and _num(v.get("analytics_views"))
                 and yt_when(v)), key=yt_when)
    if vs:
        v = vs[-1]
        av, ev = _num(v["analytics_views"]), _num((v.get("extra") or {}).get("engagedViews"))
        out.append({"name": "YouTube", "when": yt_when(v), "watched": _num(v["avg_percent"]),
                    "swiped": 100 - ev / av * 100 if ev is not None else None})
    fbs = sorted((r for r in (others.get("fb") or {}).get("posts") or [] if (t := _ts(r, "created_time")) and t <= cut
                  and _num(r.get("avg_ms")) and _num(r.get("plays"))), key=lambda r: _ts(r, "created_time"))
    if fbs:
        r = fbs[-1]
        t, length = _ts(r, "created_time"), length_on(_ts(r, "created_time"))
        out.append({"name": "Facebook", "when": t, "watched": _num(r["avg_ms"]) / 1000 / length * 100 if length else None,
                    "swiped": None})
    for o in out:
        o["color"] = PLATFORM_COLOR[o["name"]]
    return out


def chart_watch(items: list[dict]) -> bytes | None:
    """Two bar panels, one bar per platform in the platform's own color (as in the followers chart): how much of the
    last reel people watched on average, and how many swiped it away at the start. A platform without the number gets
    the words "no number", not a 0."""
    items = [i for i in items if i["watched"] is not None or i["swiped"] is not None]
    if not items:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 0.5 * len(items) + 1.2), dpi=150, sharey=True)
    fig.patch.set_facecolor("white")
    ys = list(range(len(items)))[::-1]  # the first platform on top
    labels = [f"{i['name']}, {i['when'].astimezone(IST):%d %b}".replace(", 0", ", ") for i in items]
    for ax, key, title in ((axes[0], "watched", "Watched (average % of the reel)"),
                           (axes[1], "swiped", "Swiped away at the start (%)")):
        for side in ("top", "right", "bottom"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(AXIS)
        ax.tick_params(colors=INK2, labelsize=8, length=0)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        vals = [i[key] for i in items]
        top = max([v for v in vals if v is not None] + [100])
        ax.set_xlim(0, top * 1.18)
        for y, i, v in zip(ys, items, vals):
            if v is None:
                ax.text(2, y, "no number", va="center", ha="left", fontsize=7.5, color=INK2)
                continue
            ax.barh(y, v, height=0.6, color=i["color"], edgecolor="white", linewidth=1)
            ax.text(v + top * 0.02, y, f"{v:.0f}%", va="center", ha="left", fontsize=8, color=INK)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}%"))
    axes[0].set_yticks(ys, labels, fontsize=8, color=INK)
    return _png(plt, fig)


def chart_retention(ret: dict | None) -> bytes | None:
    """YouTube's audience retention of one Short: % of the viewers still watching at each point of it (Instagram and
    Facebook give no such curve through their APIs)."""
    pts = (ret or {}).get("points") or []
    if len(pts) < 10:
        return None
    plt, fig, ax = _fig(h=2.6)
    xs, ys = [p[0] * 100 for p in pts], [p[1] * 100 for p in pts]
    color = PLATFORM_COLOR["YouTube"]
    ax.plot(xs, ys, color=color, linewidth=2, solid_capstyle="round")
    ax.plot([xs[-1]], [ys[-1]], "o", color=color, markersize=6, markeredgecolor="white", markeredgewidth=1.5)
    mid = min(range(len(xs)), key=lambda k: abs(xs[k] - 50))
    for k, words in ((mid, "half way"), (len(xs) - 1, "at the end")):
        ax.annotate(f"{ys[k]:.0f}% {words}", (xs[k], ys[k]), xytext=(4, 8), textcoords="offset points", fontsize=7.5,
                    color=INK)
    ax.set_xlim(0, 104)
    ax.set_ylim(0, max(105, max(ys) * 1.1))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}%"))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}%"))
    ax.set_xlabel("how far into the Short", fontsize=8, color=INK2)
    when = _when(ret.get("published"))
    day = f"{when.astimezone(IST):%d %b}".lstrip("0") if when else ""
    ax.set_title(f"YouTube Short of {day}: % of viewers still watching", fontsize=10, color=INK, loc="left")
    return _png(plt, fig)


# ---------- every platform, its own numbers (user, 2026-11-29: "I can't see how many views on insta, yt, threads, fb,
# linkedin individually, telegram visits and joins, link taps") ----------

def _when(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00").replace("+0000", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _follow(cur: dict, history: list[dict], now: datetime, key: str, field: str) -> tuple[int | None, int | None, int | None]:
    """(now, change since ~1 day, change since ~7 days) of a running total like followers."""
    def get(s):
        v = ((s or {}).get(key) or {}).get(field)
        return int(v) if v not in (None, "") else None
    n = get(cur)
    d1, d7 = get(snapshot_near(history, now - timedelta(days=1))), get(snapshot_near(history, now - timedelta(days=7), 36))
    return n, (n - d1 if n is not None and d1 is not None else None), (n - d7 if n is not None and d7 is not None else None)


def platform_rows(ig: dict, yt: dict, others: dict, history: list[dict], cur: dict, now: datetime,
                  before: datetime | None = None) -> list[dict]:
    """One row per platform: the newest post's views, views of the posts of the last 7 days, followers and their change.
    None = not available (that API gives no such number), never a guess. `before`: only posts put up before then
    (leaves out tonight's posts, see every_platform)."""
    week = now - timedelta(days=7)
    out = []

    def row(name, posts, views_key, ts_of, follow, note=""):
        dated = [(ts_of(p), p) for p in posts]
        dated = sorted([(t, p) for t, p in dated if t and (before is None or t < before)], key=lambda x: x[0])
        newest = dated[-1] if dated else None
        week_posts = [p for t, p in dated if t >= week]
        wv = [int(p.get(views_key) or 0) for p in week_posts if p.get(views_key) is not None]
        out.append({"name": name,
                    "newest": None if not newest or newest[1].get(views_key) is None else int(newest[1][views_key]),
                    "newest_at": None if not newest else newest[0],
                    "newest_age_h": None if not newest else (now - newest[0]).total_seconds() / 3600,
                    "week": sum(wv) if wv else None, "week_posts": len(week_posts),
                    "followers": follow[0], "f1": follow[1], "f7": follow[2], "note": note})

    reels_only = [p for p in ig.get("posts") or [] if p.get("media_product_type") in (None, "REELS")]
    row("Instagram", reels_only, "views", lambda p: p.get("ts"), _follow(cur, history, now, "ig", "followers"))
    row("YouTube", yt.get("videos") or [], "viewCount", lambda p: _when(p.get("publishedAt") or p.get("published")),
        _follow(cur, history, now, "yt", "subscribers"))
    fb, th = others.get("fb") or {}, others.get("th") or {}
    row("Facebook", fb.get("posts") or [], "plays", lambda p: _when(p.get("created_time")), _follow(cur, history, now, "fb", "followers"))
    row("Threads", th.get("posts") or [], "views", lambda p: _when(p.get("timestamp")), _follow(cur, history, now, "th", "followers"))
    li = others.get("li") or {}
    li_posts = [li["posts"][u] for u in li.get("post_ids") or [] if u in (li.get("posts") or {})]
    lf = _follow(cur, history, now, "li", "followers")
    out.append({"name": "LinkedIn", "newest": (li_posts[0].get("impressions") if li_posts else None), "newest_age_h": None,
                "week": sum(int(p.get("impressions") or 0) for p in li_posts) if li_posts else None, "week_posts": len(li_posts),
                "followers": lf[0], "f1": lf[1], "f7": lf[2],
                "note": f"{sum(int(p.get('clicks') or 0) for p in li_posts):,} link clicks on the last {len(li_posts)} posts" if li_posts else ""})
    tf = _follow(cur, history, now, "tg", "subscribers")
    out.append({"name": "Telegram", "newest": None, "newest_age_h": None, "week": None, "week_posts": 0,
                "followers": tf[0], "f1": tf[1], "f7": tf[2], "note": "members only (no view counts)"})
    return out


IST = timezone(timedelta(hours=5, minutes=30))


def every_platform(ig: dict, yt: dict, others: dict, history: list[dict], cur: dict, now: datetime) -> tuple[list[dict], str]:
    """(rows, the date they are of). The nightly run reports minutes after tonight's posts went up, so every newest post
    still has 0 views (user, 2026-11-30: "0 is understood, show yesterday's"): then the rows leave out posts of the
    last 12 hours and are dated the day before. A run later in the day (views > 0) shows today's numbers."""
    rows = platform_rows(ig, yt, others, history, cur, now)
    newest = [r["newest"] for r in rows if r.get("newest_at") is not None]
    if newest and all(v in (0, None) for v in newest) and 0 in newest:
        rows = platform_rows(ig, yt, others, history, cur, now, before=now - timedelta(hours=12))
        when = max((r["newest_at"] for r in rows if r.get("newest_at")), default=now - timedelta(days=1))
    else:
        when = now
    return rows, f"{when.astimezone(IST):%d %b}".lstrip("0")


def people_rows(ig: dict, dm: dict) -> list[tuple[str, int | None, int | None]]:
    """(what, yesterday, last 7 days): the paths that bring people to us."""
    y, w = (dm or {}).get("yesterday") or {}, (dm or {}).get("week") or {}
    acct = ((ig.get("account") or {}).get("values")) or {}
    return [("Comment → got the DM", y.get("dms"), w.get("dms")),
            ("DM → tapped Telegram", y.get("tgClicks"), w.get("tgClicks")),
            ("Joined Telegram from the DM", y.get("tgJoins"), w.get("tgJoins")),
            ("DM → tapped Follow", y.get("followClicks"), w.get("followClicks")),
            ("Instagram bio link taps", None, acct.get("profile_links_taps")),
            ("Instagram profile visits", None, acct.get("profile_views"))]


def _n(v) -> str:
    return "–" if v is None else f"{v:,}"


def _signed(v) -> str:
    return "" if v is None else f"+{v:,}" if v > 0 else f"{v:,}" if v < 0 else "±0"


# ---------- funnel ----------

def funnel(ig: dict, dm: dict) -> list[list[tuple[str, int | None]]]:
    """Two separate paths (a DM is not a subset of profile-link taps, so no rate across them)."""
    acct = ((ig.get("account") or {}).get("values")) or {}
    week = (dm or {}).get("week") or {}
    return [[("Accounts reached", acct.get("reach")), ("Engaged (liked, saved, commented...)", acct.get("accounts_engaged")),
             ("Visited the profile", acct.get("profile_views")), ("Tapped the profile link", acct.get("profile_links_taps"))],
            [("Got a DM after a keyword comment", week.get("dms")), ("Clicked to Telegram from the DM", week.get("tgClicks")),
             ("Joined Telegram via the DM link", week.get("tgJoins")), ("Tapped Follow in the DM", week.get("followClicks"))]]


# ---------- the mail ----------

CHIP_NAMES = (("Reel ready", "Reel"), ("Instagram reel", "Insta"), ("Instagram story", "Story"), ("YouTube Short", "YouTube"),
              ("Instagram trial reel", "Trial"), ("Facebook reel", "Facebook"), ("Facebook story", "FB story"),
              ("Threads post", "Threads"), ("Telegram post", "Telegram"), ("Telegram daily jobs", "Telegram jobs"),
              ("LinkedIn post", "LinkedIn"))

SHORT_STEP = {"Accounts reached": "reached", "Engaged (liked, saved, commented...)": "liked/saved/commented",
              "Visited the profile": "opened profile", "Tapped the profile link": "tapped link",
              "Got a DM after a keyword comment": "got the DM", "Clicked to Telegram from the DM": "clicked Telegram",
              "Joined Telegram via the DM link": "joined Telegram",
              "Tapped Follow in the DM": "tapped Follow"}


def tonight_rows(steps: list[tuple[str, str, str]]) -> list[tuple[str, str, str, str]]:
    """(name, state word, its color, tonight's link or note) per thing that goes up, as the old report's table had it
    (user, 2026-11-30): Posted / Skipped / Not eligible / Failed, no icons."""
    out = []
    for long, short in CHIP_NAMES:
        found = next(((st, d) for n, st, d in steps if n.startswith(long)), None)
        if found is None:
            continue
        st, detail = found
        detail = detail or ""
        if st == "success":
            word, color = ("Made" if short == "Reel" else "Posted"), LEVEL_TEXT["good"]
        elif st == "skipped" and "not eligible" in detail:
            word, color = "Not eligible", INK2
        elif st in ("skipped", ""):
            word, color = ("Skipped" if st else "Not run"), INK2
        elif st == "cancelled":
            word, color = "Cancelled", LEVEL_TEXT["warn"]
        elif st == "partial":
            word, color = "Half posted", LEVEL_TEXT["bad"]
        else:
            word, color = "Failed", LEVEL_TEXT["bad"]
        out.append((short, word, color, detail))
    return out


def link_label(url: str, n: int = 38) -> str:
    t = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    return t if len(t) <= n else t[: n - 1] + "…"


def tonight_links(tr: list[tuple[str, str, str, str]], username: str | None, run_url: str) -> list[tuple[str, str, str, str]]:
    """The link for each row: a story's id becomes the account's stories page (a story has no permalink of its own) and
    the reel row links to the run, where the video file is kept."""
    out = []
    for name, word, color, detail in tr:
        if name == "Story" and word == "Posted" and username and not detail.startswith("http"):
            detail = f"https://www.instagram.com/stories/{username}/"
        elif name == "Reel" and run_url:
            detail = run_url
        out.append((name, word, color, detail))
    return out


def tile(m: dict) -> str:
    """The number and last week's, nothing else (no goal, no status icon); one to a row (a phone)."""
    sub = trend(m) or ("" if m["prev"] is None else f"last week {fmt(m, m['prev'])}")
    return (f'<tr><td style="padding:10px 12px;border:1px solid {GRID};vertical-align:top">'
            f'<div style="font-size:13px;color:{INK2}">{html.escape(m["name"])} '
            f'<span style="font-size:11px">({html.escape(m["how"])})</span></div>'
            f'<div style="font-size:24px;font-weight:bold;color:{INK};margin:2px 0">{fmt(m, m["now"])}</div>'
            f'<div style="font-size:12px;color:{trend_color(m) if trend(m) else INK2}">{html.escape(sub)}</div></td></tr>')


def platform_html(rows: list[dict], people: list[tuple[str, int | None, int | None]]) -> tuple[str, list[str]]:
    # four columns, the small print under each number: six side by side did not fit a phone (2026-11-30)
    th = f'style="text-align:right;padding:6px 0 6px 8px;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}"'
    td = f'style="text-align:right;padding:6px 0 6px 8px;border-bottom:1px solid {GRID};vertical-align:top"'
    sm = f'style="color:{INK2};font-size:11px;white-space:nowrap"'
    h = [f'<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;width:100%">'
         f'<tr><th style="text-align:left;padding:6px 0;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}">Platform</th>'
         f'<th {th}>Followers</th><th {th}>Views, posts of 7 days</th></tr>']
    t = []

    def coloured(v):
        return "" if v is None else f'<span style="color:{UP_GOOD if v > 0 else DOWN_BAD if v < 0 else INK2}">{_signed(v)}</span>'
    for r in rows:
        age = f'<br><span {sm}>{r["newest_age_h"]:.0f} h old</span>' if r["newest_age_h"] is not None and r["newest"] is not None else ""
        posts = f'<br><span {sm}>{r["week_posts"]} posts</span>' if r["week"] is not None and r["week_posts"] else ""
        moves = [f"{coloured(v)} {w}" for v, w in ((r["f1"], "day"), (r["f7"], "week")) if v is not None]
        follow = f'<br><span {sm}>{" · ".join(moves)}</span>' if moves else ""
        note = f'<br><span style="color:{INK2};font-size:11px">{html.escape(r["note"])}</span>' if r["note"] else ""
        h.append(f'<tr><td style="padding:6px 0;border-bottom:1px solid {GRID};vertical-align:top"><b>{html.escape(r["name"])}</b>{note}</td>'
                 f'<td {td}><b>{_n(r["followers"])}</b>{follow}</td><td {td}>{_n(r["week"])}{posts}</td></tr>')
        t.append(f"{r['name']}: followers {_n(r['followers'])} ({_signed(r['f1']) or '–'} 1 day, {_signed(r['f7']) or '–'} 7 days), "
                 f"7 days {_n(r['week'])} views" + (f" · {r['note']}" if r["note"] else ""))
    h.append("</table>")
    got = [(w, y, k) for w, y, k in people if y is not None or k is not None]
    if got and people:
        h.append(f'<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;margin-top:12px">'
                 f'<tr><th style="text-align:left;padding:5px 8px;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}">People who came to us</th>'
                 f'<th {th}>Yesterday</th><th {th}>7 days</th></tr>')
        for w, y, k in got:
            h.append(f'<tr><td style="padding:5px 8px;border-bottom:1px solid {GRID}">{html.escape(w)}</td><td {td}>{_n(y)}</td><td {td}><b>{_n(k)}</b></td></tr>')
            t.append(f"{w}: yesterday {_n(y)}, 7 days {_n(k)}")
        h.append("</table>")
    return "".join(h), t


def render(folder: Path, day: str, ig: dict, yt: dict, history: list[dict], cur: dict, others: dict,
           steps: list[tuple[str, str, str]], tokens: list[dict], voice_line: dict, models: dict, cfg: dict,
           now: datetime | None = None, series_dir: Path | None = None, charts: bool = True, run_url: str = "") -> dict:
    """{"level", "headline", "html", "text", "images": {cid: png}}"""
    now = now or datetime.now(timezone.utc)
    settings = {**DEFAULTS, **{k: v for k, v in cfg.items() if k != "targets"}}
    targets = cfg.get("targets") or {}
    rows = reels(ig, history, now)
    items, passed = watch_items(folder, day, rows, steps, tokens, voice_line, models, cur, history, ig, yt, now,
                                settings, series_dir, others)
    nums = five_numbers(rows, history, cur, ig, others.get("dm") or {}, now)
    level = max((i["level"] for i in items), key=lambda lv: RANK[lv], default="ok")
    worst = next((i for i in items if i["level"] in ("bad", "warn")), None)
    good = next((i for i in items if i["level"] == "good"), None)
    headline = worst["title"] if worst else (good["title"] if good else "all good")

    def h2(txt: str) -> str:
        return f'<p style="font-size:15px;font-weight:bold;margin:22px 0 8px;color:{INK}">{txt}</p>'

    def small(txt: str) -> str:
        return f'<p style="font-size:12px;color:{INK2};margin:4px 0">{txt}</p>'

    h, t = [f'<div style="font-family:Arial,Helvetica,sans-serif;max-width:600px;color:{INK}">'], []

    # Tonight: what went up, with tonight's links (a table, as the old report had it)
    tr = tonight_links(tonight_rows(steps), ig.get("username"), run_url)
    if tr:
        h.append(h2("Tonight's posts"))
        hs = f'style="text-align:left;padding:6px 8px 6px 0;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}"'
        h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;width:100%">'
                 f'<tr><th {hs}>Post</th><th {hs}>Status</th><th {hs}>Link</th></tr>')
        for name, word, color, detail in tr:
            shown = (f'<a href="{html.escape(detail)}" style="color:{BLUE_DARK}">{html.escape(link_label(detail))}</a>'
                     if detail.startswith("http")
                     else f'<span style="color:{INK2};font-size:12px">{html.escape(detail[:60])}</span>')
            h.append(f'<tr><td style="padding:6px 8px 6px 0;border-bottom:1px solid {GRID}"><b>{html.escape(name)}</b></td>'
                     f'<td style="padding:6px 8px;border-bottom:1px solid {GRID};color:{color};white-space:nowrap">{word}</td>'
                     f'<td style="padding:6px 0 6px 8px;border-bottom:1px solid {GRID}">{shown}</td></tr>')
            t.append(f"{name}: {word}" + (f" {detail}" if detail else ""))
        h.append("</table>")
        t.insert(0, "TONIGHT")

    # Fix: problems only (and the good news), one line each, in the problem's color (no icons)
    fix = [i for i in items if i["level"] in ("bad", "warn", "good")]
    has_problem = any(i["level"] in ("bad", "warn") for i in fix)
    h.append(h2("Fix" if has_problem else "Nothing to fix"))
    t += ["", "FIX" if has_problem else "NOTHING TO FIX"]
    for i in fix:
        detail = (f'<br><span style="color:{INK2};font-size:12px">{html.escape(i["detail"])}</span>'
                  if i["detail"] else "")
        h.append(f'<p style="margin:6px 0;font-size:14px;color:{LEVEL_TEXT[i["level"]]}"><b>{html.escape(i["title"])}</b>{detail}</p>')
        t.append(i["title"] + (f" ({i['detail']})" if i["detail"] else ""))
    if passed:
        h.append(small("Fine: " + html.escape(", ".join(passed))))
        t.append("Fine: " + ", ".join(passed))

    th = f'style="text-align:right;padding:6px 0 6px 8px;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}"'
    thl = f'style="text-align:left;padding:6px 8px 6px 0;border-bottom:2px solid {AXIS};font-size:11px;color:{INK2}"'
    td = f'style="text-align:right;padding:6px 0 6px 8px;border-bottom:1px solid {GRID};vertical-align:top"'
    tdl = f'style="padding:6px 8px 6px 0;border-bottom:1px solid {GRID};vertical-align:top"'
    sm = f'style="color:{INK2};font-size:11px"'
    tbl = '<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;width:100%">'

    # Each post, every platform: the last 7, with their numbers as they are now (user, 2026-12-06). Replaces the
    # Instagram-only "Each reel - day 1" table, which hid a reel younger than 18 h behind "day 1 in the next report".
    tables = post_tables(ig, yt, others, now, series_dir)
    if tables:
        h.append(h2("Each post, last 7 per platform"))
        t += ["", "EACH POST, LAST 7 PER PLATFORM"]
        ths = f'style="text-align:right;padding:5px 0 5px 6px;border-bottom:2px solid {AXIS};font-size:10px;color:{INK2}"'
        tds = f'style="text-align:right;padding:5px 0 5px 6px;border-bottom:1px solid {GRID};vertical-align:top;white-space:nowrap"'
    for tb in tables:
        h.append(f'<p style="font-size:13px;font-weight:bold;margin:14px 0 4px;color:{INK}">{html.escape(tb["name"])}</p>')
        h.append('<table cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:12px;width:100%">'
                 f"<tr><th {thl}>Post</th>" + "".join(f"<th {ths}>{c}</th>" for c in tb["cols"]) + "</tr>")
        t += ["", f"{tb['name']} (" + " | ".join(tb["cols"]) + ")"]
        for r in tb["rows"]:
            day = f"{r['when'].astimezone(IST):%d %b}"
            link = (f'<a href="{html.escape(r["url"])}" style="color:{BLUE_DARK}">{day}</a>' if r["url"] else day)
            label = f'<br><span {sm}>{html.escape(r["label"])}</span>' if r["label"] else ""
            h.append(f"<tr><td {tdl}>{link}{label}</td>" + "".join(f"<td {tds}>{c}</td>" for c in r["cells"]) + "</tr>")
            t.append(f"{day}" + (f" {r['label']}" if r["label"] else "") + ": " + " | ".join(r["cells"]))
        h.append("</table>")
        h.append(small(html.escape(tb["note"])))

    # The last reel: how much people watched and how many swiped away, per platform in its own color, and YouTube's
    # retention curve (the one platform whose API gives the curve)
    images: dict[str, bytes] = {}
    if charts:
        try:
            watch_png = chart_watch(last_reel_watch(ig, yt, others, now))
            ret_png = chart_retention(yt.get("retention"))
            if watch_png or ret_png:
                h.append(h2("Last reel: how long people watched"))
            for cid, png in (("watch", watch_png), ("retention", ret_png)):
                if png:
                    images[cid] = png
                    h.append(f'<p style="margin:0 0 10px"><img src="cid:{cid}" width="600" '
                             f'style="max-width:100%;height:auto;display:block" alt="{cid}"></p>')
            if watch_png or ret_png:
                h.append(small("Each platform's newest reel that is at least 12 hours old and has its numbers (YouTube "
                               "sends them 2-3 days late). Swiped, Instagram: gone in the first 3 seconds. Swiped, "
                               "YouTube: views that did not become engaged views. Facebook gives no swipe number; "
                               "Threads and LinkedIn posts are text. Only YouTube gives the curve."))
        except ImportError:
            t.append("(charts need matplotlib)")

    # This week vs last week, Instagram first (was "Goals - last 7 days"; user, 2026-12-06: the meaning wasn't clear)
    gl = goals(rows, history, cur, yt, now, targets)
    h.append(h2("This week vs last week"))
    h.append(tbl + f"<tr><th {thl}>Number</th><th {th}>This week</th><th {th}>Last week</th><th {th}>Target</th></tr>")
    t += ["", "THIS WEEK VS LAST WEEK (this week | last week | target)"]
    for m in gl:
        h.append(f'<tr><td {tdl}><b>{html.escape(m["name"])}</b><br><span {sm}>{html.escape(m["how"])}</span></td>'
                 f'<td {td}><b style="color:{goal_color(m)}">{fmt(m, m["now"])}</b></td><td {td}>{fmt(m, m["prev"])}</td>'
                 f'<td {td}>{fmt(m, m["goal"]) if m.get("goal") else "–"}</td></tr>')
        t.append(f"{m['name']}: {fmt(m, m['now'])} | {fmt(m, m['prev'])} | {fmt(m, m['goal']) if m.get('goal') else '–'}")
    h.append("</table>")
    h.append(small("Reels posted in the last 7 days against the 7 before, each counted when it was 24 hours old so new "
                   "and old reels compare fairly. Green: at the target. Amber: past half of it. Red: under half."))

    # By format: roasts vs tips vs skits, 14 days
    bf = by_format(rows, now, series_dir)
    if len(bf) > 1:
        h.append(h2("Which format works best (14 days)"))
        h.append(tbl + f"<tr><th {thl}>Format</th><th {th}>Views</th><th {th}>Shares /1k</th><th {th}>Saves /1k</th>"
                 f"<th {th}>Watch</th></tr>")
        t += ["", "WHICH FORMAT WORKS BEST, 14 DAYS (reels | views | shares /1k | saves /1k | watch)"]
        for g in bf:
            cells = [_n(None if g["views"] is None else round(g["views"])), "–" if g["shares"] is None else f"{g['shares']:.1f}",
                     "–" if g["saves"] is None else f"{g['saves']:.1f}", "–" if g["watch"] is None else f"{g['watch']:.0f} s"]
            h.append(f'<tr><td {tdl}><b>{html.escape(g["format"])}</b><br><span {sm}>{g["reels"]} reel{"" if g["reels"] == 1 else "s"}</span></td>'
                     + "".join(f"<td {td}>{c}</td>" for c in cells) + "</tr>")
            t.append(f"{g['format']}: {g['reels']} | " + " | ".join(cells))
        h.append("</table>")
        h.append(small("Instagram, each reel at 24 hours old. Shares and saves per 1,000 views."))

    # Followers per platform, dated (yesterday's when tonight's posts have no views yet), then the 30-day chart
    prow, of = every_platform(ig, yt, others, history, cur, now)
    ph, pt = platform_html(prow, [])
    h.append(h2(f"Followers (as of {of})"))
    h.append(ph)
    t += ["", f"FOLLOWERS (as of {of})"] + pt
    if charts:
        try:
            png = chart_followers(history, cur)
            if png:
                images["followers"] = png
                h.append(f'<p style="margin:12px 0"><img src="cid:followers" width="600" '
                         f'style="max-width:100%;height:auto;display:block" alt="followers"></p>')
        except ImportError:
            pass

    # Drop-off: one line of arrows per path (a 0 is a number, not an error)
    lines = []
    for path in funnel(ig, others.get("dm") or {}):
        got = [(n, v) for n, v in path if v is not None]
        if got:
            lines.append(" → ".join(f"<b>{v:,}</b> {html.escape(SHORT_STEP.get(n, n))}" for n, v in got))
    if lines:
        h.append(h2("From viewer to follower (7 days)"))
        h += [f'<p style="font-size:13px;margin:4px 0">{ln}</p>' for ln in lines]
        t += ["", "FROM VIEWER TO FOLLOWER (7 days)"] + [re.sub(r"<[^>]+>", "", ln) for ln in lines]

    # (no "Changed lately": user, 2026-11-30)
    h.append(small("All numbers and every post: the attached file."))
    h.append("</div>")
    return {"level": level, "headline": headline, "html": "\n".join(h), "text": t, "images": images}
