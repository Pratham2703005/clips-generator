"""The report's dashboard (tools/report/dashboard.py, 2026-11-27): views at 24 h, the watch list, five numbers, charts."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import load

NOW = datetime(2026, 11, 27, 2, 0, tzinfo=timezone.utc)


@pytest.fixture
def dash():
    return load("tools/report/dashboard.py")


def post(i: int, hours_old: float, views: int, saves=10, shares=5, watch_ms=12000, caption=None):
    return {"id": f"p{i}", "ts": NOW - timedelta(hours=hours_old), "views": views, "saved": saves, "shares": shares,
            "ig_reels_avg_watch_time": watch_ms, "media_product_type": "REELS",
            "caption": caption or f"Reel number {i} | search words", "permalink": f"https://instagram.com/reel/{i}"}


def snap(hours_ago: float, posts: dict, followers: int) -> dict:
    return {"at": (NOW - timedelta(hours=hours_ago)).isoformat(), "ig": {"followers": followers, "posts": posts}}


def test_views_at_24h_from_snapshots(dash):
    # p1 is 3 days old: its 24 h number comes from the snapshot taken 2 days ago (age then ~24 h), not today's total
    ig = {"posts": [post(1, 72, 5000), post(2, 24, 1800), post(3, 3, 40)]}
    history = [snap(48, {"p1": {"views": 2100, "saves": 9, "shares": 3}}, 20)]
    rows = dash.reels(ig, history, NOW)
    assert [(r["id"], r["v24"]) for r in rows] == [("p1", 2100), ("p2", 1800), ("p3", None)]
    assert rows[0]["ss24"] == 12 and rows[1]["ss24"] == 15
    assert rows[0]["title"] == "Reel number 1"


def daily(n=10, flop_last=False):
    posts, history = [], []
    for i in range(n):
        age = 24 * (n - i)
        v = 300 if (flop_last and i == n - 1) else 2000 + 100 * i
        posts.append(post(i, age, v * 2))
    for i in range(n - 1):  # a snapshot when each older reel was ~24 h old
        age_then = 24 * (n - i) - 24
        history.append(snap(age_then, {f"p{i}": {"views": 2000 + 100 * i, "saves": 20, "shares": 10}}, 20 + i))
    return {"posts": posts}, history


def watch(dash, tmp_path, ig, history, **kw):
    rows = dash.reels(ig, history, NOW)
    cur = {"ig": {"followers": kw.pop("followers", 40), "posts": {}}}
    args = dict(folder=tmp_path, day="2026-11-27", rows=rows, steps=kw.pop("steps", [("Reel ready", "success", "")]),
                tokens=kw.pop("tokens", []), voice_line=kw.pop("voice_line", {}), models=kw.pop("models", {}), cur=cur,
                history=history, ig=ig, yt=kw.pop("yt", {}), now=NOW, settings={}, series_dir=kw.pop("series_dir", tmp_path))
    return dash.watch_items(**args)


def test_low_numbers_are_not_problems_but_a_missing_episode_is(dash, tmp_path):
    # 2026-11-29 (user): a warning only when something failed or did not go as planned, never for a low number
    ig, history = daily(flop_last=True)
    ig["account"] = {"values": {"reach": 9000, "profile_links_taps": 0}}
    items, passed = watch(dash, tmp_path, ig, history, followers=20)
    titles = [i["title"] for i in items]
    assert "No episode for 28 Nov" in titles
    assert not any(t.startswith(("Yesterday's reel", "Followers stuck", "Nobody tapped", "YouTube views")) for t in titles)


def test_quiet_night_is_all_fine(dash, tmp_path):
    ig, history = daily()
    (tmp_path / "2026-11-28.txt").write_text("title: x\n", encoding="utf-8")
    items, passed = watch(dash, tmp_path, ig, history, voice_line={"line": "Voice check: reel ok (93%)", "warn": False})
    assert [i for i in items if i["level"] in ("bad", "warn")] == []
    assert "voice ok" in passed and "posted" in passed and "tomorrow's episode ready" in passed


def test_failed_post_voice_and_quota_fallback(dash, tmp_path):
    ig, history = daily()
    items, _ = watch(dash, tmp_path, ig, history,
                     steps=[("Reel ready", "success", ""), ("YouTube Short", "failure", "")],
                     voice_line={"line": "Voice check: reel FAILED (not posted): captions 62%", "warn": True},
                     models={"voice": {"model": "gemini-3.8-flash-tts",
                                       "tried": [{"model": "gemini-2.5-flash-preview-tts", "outcome": "429 daily quota"},
                                                 {"model": "gemini-3.8-flash-tts", "outcome": "used (attempt 1)"}]}})
    levels = {i["title"]: i["level"] for i in items}
    assert levels["Not posted: YouTube Short"] == "bad"
    assert levels["Reel voice wrong, reel held back"] == "bad"
    assert levels["Backup voice model used"] == "warn"
    assert items[0]["level"] == "bad"  # worst first


def test_missing_numbers_are_flagged(dash, tmp_path):
    ig, history = daily()
    rows = dash.reels(ig, history, NOW)
    items, _ = dash.watch_items(tmp_path, "2026-11-27", rows, [], [], {}, {}, {"ig": {}}, history, ig, {"note": "YT_* secrets not set"},
                                NOW, {}, tmp_path, {"th": {"note": "Threads stats failed: 190"}})
    titles = {i["title"]: i["level"] for i in items}
    assert titles["Threads numbers missing tonight"] == "warn" and titles["YouTube numbers missing tonight"] == "warn"


def test_platform_rows(dash):
    ig = {"posts": [post(1, 30, 1200), post(2, 100, 900), post(3, 200, 5000)]}
    yt = {"videos": [{"published": "2026-11-26", "viewCount": "45"}, {"published": "2026-11-10", "viewCount": "300"}]}
    others = {"th": {"posts": [{"timestamp": "2026-11-26T10:00:00+0000", "views": 80}]},
              "fb": {"posts": [{"created_time": "2026-11-26T10:00:00+0000", "plays": 15}]},
              "li": {"post_ids": ["u2", "u1"], "posts": {"u2": {"impressions": 120, "clicks": 3}, "u1": {"impressions": 60, "clicks": 1}}}}
    cur = {"ig": {"followers": 50}, "yt": {"subscribers": 12}, "tg": {"subscribers": 9}, "th": {"followers": 4}}
    history = [{"at": (NOW - timedelta(days=1)).isoformat(), "ig": {"followers": 47}, "tg": {"subscribers": 8}},
               {"at": (NOW - timedelta(days=7)).isoformat(), "ig": {"followers": 40}, "tg": {"subscribers": 5}}]
    rows = {r["name"]: r for r in dash.platform_rows(ig, yt, others, history, cur, NOW)}
    assert rows["Instagram"]["newest"] == 1200 and rows["Instagram"]["week"] == 2100 and rows["Instagram"]["week_posts"] == 2
    assert (rows["Instagram"]["followers"], rows["Instagram"]["f1"], rows["Instagram"]["f7"]) == (50, 3, 10)
    assert rows["YouTube"]["newest"] == 45 and rows["YouTube"]["week"] == 45
    assert rows["Threads"]["newest"] == 80 and rows["Facebook"]["newest"] == 15
    assert rows["LinkedIn"]["newest"] == 120 and rows["LinkedIn"]["week"] == 180 and "4 link clicks" in rows["LinkedIn"]["note"]
    assert (rows["Telegram"]["followers"], rows["Telegram"]["f1"], rows["Telegram"]["f7"]) == (9, 1, 4)
    people = dict((w, (y, k)) for w, y, k in dash.people_rows({"account": {"values": {"profile_links_taps": 2}}},
                                                             {"yesterday": {"dms": 1, "tgClicks": 1, "tgJoins": 0}, "week": {"dms": 6, "tgClicks": 2, "tgJoins": 1}}))
    assert people["Comment → got the DM"] == (1, 6) and people["Joined Telegram from the DM"] == (0, 1)
    assert people["Instagram bio link taps"] == (None, 2)


def test_followers_chart_one_axis_every_platform(dash):
    # 2026-12-05 (user: "same graph pr different colors"): one line per platform, a fixed color per platform,
    # all-zero platforms named instead of drawn, no count at all = absent
    history = [{"at": (NOW - timedelta(days=d)).isoformat(), "ig": {"followers": 30 + d}, "yt": {"subscribers": 20},
                "fb": {"followers": 0}, "tg": {"subscribers": 2}} for d in (5, 3, 1)]
    history.append({"at": (NOW - timedelta(days=40)).isoformat(), "ig": {"followers": 1}})  # outside 30 days
    cur = {"ig": {"followers": 37}, "yt": {"subscribers": 21}, "fb": {"followers": 0}, "th": {"followers": None},
           "tg": {"subscribers": 3}, "li": {"followers": 1}}
    drawn, zero = dash.follower_series(history, cur, now=NOW)
    assert [(n, c) for n, c, _ in drawn] == [("Instagram", "#257de0"), ("YouTube", "#f47230"), ("LinkedIn", "#00b894"),
                                             ("Telegram", "#f2a600")]
    assert zero == ["Facebook"] and [v for _, v in drawn[0][2]] == [35, 33, 31, 37]
    pytest.importorskip("matplotlib")
    assert dash.chart_followers(history, cur, now=NOW)[:8] == b"\x89PNG\r\n\x1a\n"
    assert dash.chart_followers([], {"fb": {"followers": 0}}, now=NOW) is None


def test_post_tables_every_platform(dash):
    # 2026-12-06 (user): each post's results for every platform, last 7, numbers as they are now; tonight's
    # minutes-old posts are left out (they're in "Tonight's posts")
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    ig = {"posts": [{**post(i, 0, 1000 + i, saves=3, shares=2), "ts": now - timedelta(hours=24 * i + 16), "like_count": 9,
                     "comments_count": 1, "reels_skip_rate": 26.4} for i in range(9)]
          + [{**post(99, 0, 0), "ts": now - timedelta(minutes=6)}]}
    yt = {"videos": [{"id": "a", "title": "Short A | x", "publishedAt": (now - timedelta(hours=40)).isoformat(),
                      "viewCount": "150", "likeCount": "3", "commentCount": "0", "avg_percent": 47.0, "analytics_views": 100,
                      "extra": {"engagedViews": 26}},
                     {"id": "b", "title": "Later", "published": "2026-11-28", "public_at": "2026-11-28T00:00:00Z"}]}
    others = {"fb": {"posts": [{"created_time": "2026-11-26T10:00:00+0000", "plays": 15, "avg_ms": 4200, "likes": 1,
                                "description": "Reel", "permalink_url": "https://facebook.com/reel/1"}]},
              "th": {"posts": [{"timestamp": "2026-11-26T10:00:00+0000", "views": 8, "likes": 0, "replies": 1,
                                "text": "Aaj ki 5 fresher jobs", "permalink": "https://threads.com/p/1"}]},
              "li": {"post_ids": ["urn:li:share:7535136296026087424", "urn:li:share:7531900869987012609"],
                     "posts": {"urn:li:share:7531900869987012609": {"impressions": 142, "clicks": 3}}}}
    tables = {t["name"]: t for t in dash.post_tables(ig, yt, others, now)}
    assert list(tables) == ["Instagram reels", "YouTube Shorts", "Facebook reels", "Threads posts", "LinkedIn posts"]
    igt = tables["Instagram reels"]
    assert len(igt["rows"]) == 7 and igt["rows"][0]["when"] > igt["rows"][1]["when"]  # newest first, 7 at most
    assert igt["rows"][0]["cells"] == ["1,000", "9", "1", "2", "3", "12 s", "26%"]
    assert [r["cells"] for r in tables["YouTube Shorts"]["rows"]] == [["150", "3", "0", "47%", "26%"]]  # scheduled one left out
    assert tables["Facebook reels"]["rows"][0]["cells"] == ["15", "1", "–", "–", "4 s"]
    li = tables["LinkedIn posts"]["rows"]
    assert [r["cells"][0] for r in li] == ["–", "142"] and li[0]["when"].date().isoformat() == "2026-12-06"
    assert dash.post_tables({"posts": [post(1, 0.5, 0)]}, {}, {}, NOW) == []


def test_last_reel_watch_and_charts(dash):
    # % watched (average watch / the reel's length from YouTube) and % swiped away, newest reel at least 12 h old
    ig = {"posts": [{**post(1, 30, 4000, watch_ms=18400), "reels_skip_rate": 26.1}, {**post(2, 3, 50), "reels_skip_rate": 40}]}
    yt = {"videos": [{"id": "a", "publishedAt": (NOW - timedelta(hours=30)).isoformat(), "duration_s": 33},
                     {"id": "b", "publishedAt": (NOW - timedelta(days=3)).isoformat(), "duration_s": 37, "avg_percent": 47.0,
                      "analytics_views": 100, "extra": {"engagedViews": 26}}],
          "retention": {"published": (NOW - timedelta(days=3)).isoformat(), "points": [[k / 100, 1 - k / 120] for k in range(1, 101)]}}
    got = {i["name"]: i for i in dash.last_reel_watch(ig, yt, {}, NOW)}
    assert set(got) == {"Instagram", "YouTube"}
    assert round(got["Instagram"]["watched"]) == 56 and got["Instagram"]["swiped"] == 26.1
    assert got["YouTube"]["watched"] == 47.0 and got["YouTube"]["swiped"] == 74.0
    assert got["Instagram"]["color"] == "#257de0" and got["YouTube"]["color"] == "#f47230"
    assert dash.li_time("urn:li:share:7535136296026087424").isoformat().startswith("2026-12-06T00:21")
    pytest.importorskip("matplotlib")
    assert dash.chart_watch(list(got.values()))[:8] == b"\x89PNG\r\n\x1a\n"
    assert dash.chart_retention(yt["retention"])[:8] == b"\x89PNG\r\n\x1a\n"
    assert dash.chart_watch([]) is None and dash.chart_retention(None) is None


def test_iso_seconds():
    report = load("tools/report/report.py")
    assert report.iso_seconds("PT37S") == 37 and report.iso_seconds("PT1M7S") == 67 and report.iso_seconds(None) is None


def test_five_numbers(dash):
    ig, history = daily()
    ig["account"] = {"values": {"reach": 9000, "profile_links_taps": 0}}
    rows = dash.reels(ig, history, NOW)
    cur = {"ig": {"followers": 30, "posts": {}}}
    nums = {m["key"]: m for m in dash.five_numbers(rows, history, cur, ig, {"week": {"dms": 4}}, NOW)}
    assert set(nums) == {"views_24h", "saves_shares_per_1k", "followers_per_1k", "watch_s", "own_channel_week"}
    assert nums["own_channel_week"]["now"] == 4 and nums["watch_s"]["now"] == 12.0
    assert not any("status" in m or "target" in m for m in nums.values())  # no goals


def test_changes_file(dash, tmp_path):
    f = tmp_path / "changes.toml"
    f.write_text('[[change]]\ndate = 2026-11-27\nwhat = "A"\nwhy = "B"\nwatch = "C"\n'
                 '[[change]]\ndate = 2026-11-01\nwhat = "old"\nwhy = "x"\n', encoding="utf-8")
    got = dash.recent_changes(NOW, 3, f)
    assert [c["what"] for c in got] == ["A"] and got[0]["date"] == "2026-11-27"


def test_render_has_charts_and_verdict(dash, tmp_path):
    pytest.importorskip("matplotlib")
    ig, history = daily(flop_last=True)
    ig["account"] = {"values": {"reach": 9000, "accounts_engaged": 200, "profile_views": 30, "profile_links_taps": 0}}
    cur = {"ig": {"followers": 40, "posts": {}}}
    out = dash.render(tmp_path, "2026-11-27", ig, {}, history, cur, {"dm": {"week": {"dms": 4, "tgClicks": 0}}},
                      [("Reel ready", "success", "")], [], {}, {}, {}, now=NOW, series_dir=tmp_path)
    assert out["level"] == "warn" and out["headline"] == "No episode for 28 Nov"
    # 2026-12-01: the day-1 bar charts became the "Each reel" table; the followers chart stays (needs history)
    assert "views24" not in out["images"] and "saves24" not in out["images"]
    for cid in out["images"]:
        assert f"cid:{cid}" in out["html"] and out["images"][cid][:8] == b"\x89PNG\r\n\x1a\n"
    assert "From viewer to follower" in out["html"] and "Followers (as of " in out["html"] and "Do this week" not in out["html"]
    # 2026-12-06: plain headings, every platform's posts, no "day 1 in the next report"
    assert "This week vs last week" in out["html"] and "Each post, last 7 per platform" in out["html"] and "❌" not in out["html"]
    assert "Instagram reels" in out["html"] and "Goals" not in out["html"] and "day 1 in the next report" not in out["html"]
    # Instagram's numbers once: no "Instagram this week" tiles, no newest-post column, no people table
    assert "Instagram this week" not in out["html"] and "Newest post" not in out["html"]
    assert "People who came to us" not in out["html"]
    assert "8,804" not in out["html"] and "9,000</b> reached" in out["html"] and "<b>0</b> tapped link" in out["html"]


def test_report_build_puts_dashboard_on_top(run_py, reel_folder):
    report = load("tools/report/report.py")
    top = {"level": "bad", "headline": "Reel voice wrong", "html": "<p>TOP</p>", "text": ["TOP"], "images": {}}
    subject, text, body, attachment = report.build(reel_folder, "2026-11-15", "", {}, {}, 60, [], top=top)
    assert subject == "Job Shorts 2026-11-15: Reel voice wrong"  # no icon (user, 2026-11-30)
    assert "TOP" in body and "Reel ready" not in body          # the mail is the short part only
    assert "all numbers" in attachment and "Reel ready" in attachment
    assert text.splitlines()[2] == "TOP"


def test_tonight_rows(dash):
    steps = [("Reel ready", "success", "Ep 4"), ("Instagram reel", "success", "https://instagram.com/reel/x"),
             ("YouTube Short ('subscribe' version)", "failure", ""),
             ("Instagram trial reel", "skipped", "account not eligible for trial reels yet (Instagram subcode 2207081)"),
             ("Threads post", "skipped", ""), ("LinkedIn post", "success", "https://linkedin.com/x")]
    got = [(n, w, d) for n, w, _, d in dash.tonight_rows(steps)]
    assert got == [("Reel", "Made", "Ep 4"), ("Insta", "Posted", "https://instagram.com/reel/x"), ("YouTube", "Failed", ""),
                   ("Trial", "Not eligible", "account not eligible for trial reels yet (Instagram subcode 2207081)"),
                   ("Threads", "Skipped", ""), ("LinkedIn", "Posted", "https://linkedin.com/x")]


def test_half_posted_thread_is_flagged(dash, tmp_path, monkeypatch):
    # 2026-12-10: the jobs thread's first post went up, its replies were refused, and the mail said "Posted / all good"
    rep = load("tools/report/report.py")
    (tmp_path / "posted.json").write_text('{"threads_id": "m1", "threads_url": "https://threads.com/p/1"}', encoding="utf-8")
    monkeypatch.setenv("OUT_THREADS", "failure")
    rows, _, _ = rep.step_rows(tmp_path, {})
    assert ("Threads post", "partial", "https://threads.com/p/1") in rows
    assert [(n, w) for n, w, _, _ in dash.tonight_rows(rows) if n == "Threads"] == [("Threads", "Half posted")]
    ig, history = daily()
    items, passed = watch(dash, tmp_path, ig, history, steps=rows)
    assert any(i["level"] == "bad" and i["title"] == "Half posted: Threads post" for i in items)
    assert "posted" not in passed
    # the step succeeded: posted as before
    monkeypatch.setenv("OUT_THREADS", "success")
    rows, _, _ = rep.step_rows(tmp_path, {})
    assert ("Threads post", "success", "https://threads.com/p/1") in rows


def test_every_platform_uses_yesterday_while_tonight_has_no_views(dash):
    ig = {"posts": [post(1, 0.5, 0), post(2, 24, 1500)]}
    yt = {"videos": [{"published": (NOW - timedelta(hours=1)).isoformat(), "viewCount": "0"},
                     {"published": (NOW - timedelta(hours=25)).isoformat(), "viewCount": "90"}]}
    rows, of = dash.every_platform(ig, yt, {}, [], {}, NOW)
    by = {r["name"]: r for r in rows}
    assert by["Instagram"]["newest"] == 1500 and by["YouTube"]["newest"] == 90 and of == "26 Nov"
    # later in the day the new reel has views: today's numbers
    ig["posts"][0]["views"] = 40
    rows, of = dash.every_platform(ig, yt, {}, [], {}, NOW)
    assert {r["name"]: r for r in rows}["Instagram"]["newest"] == 40 and of == "27 Nov"


def test_linkedin_per_post_shapes():
    report = load("tools/report/report.py")
    raw = {"elements": [{"share": "urn:li:share:2", "totalShareStatistics": {"impressionCount": 120, "clickCount": 3, "engagement": 0.05}}]}
    flat = {"posts": [{"urn": "urn:li:share:1", "impressions": 80, "likes": 2}]}
    assert report.linkedin_posts(raw) == {"urn:li:share:2": {"impressions": 120, "clicks": 3, "engagement": 0.05}}
    assert report.linkedin_posts(flat) == {"urn:li:share:1": {"impressions": 80, "likes": 2}}
    assert report.linkedin_posts({"posts": '[{"urn": "u", "clicks": 1}]'}) == {"u": {"clicks": 1}}
    ids = report.linkedin_post_ids({"seed_posts": ["urn:li:share:5"], "max_posts": 3},
                                   [{"li": {"post_ids": ["urn:li:share:7", "urn:li:share:6"]}}], {"linkedin_post_id": "urn:li:share:9"})
    assert ids == ["urn:li:share:9", "urn:li:share:7", "urn:li:share:6"]


def test_day1_views_interpolated_for_afternoon_posts(dash):
    # posted 14:00 UTC, snapshots at ~02:00 UTC: seen at 12 h (600) and 36 h (1,800) -> ~1,200 at 24 h
    ig = {"posts": [post(1, 60, 2000)]}
    history = [snap(48, {"p1": {"views": 600, "saves": 6, "shares": 0}}, 20),
               snap(24, {"p1": {"views": 1800, "saves": 18, "shares": 0}}, 21)]
    r = dash.reels(ig, history, NOW)[0]
    assert r["v24"] == 1200 and r["ss24"] == 12




def test_goals_against_targets(dash):
    ig, history = daily()
    rows = dash.reels(ig, history, NOW)
    cur = {"ig": {"followers": 30, "posts": {}}}
    yt = {"videos": [{"published": (NOW - timedelta(days=d)).isoformat(), "viewCount": str(v), "avg_percent": p}
                     for d, v, p in ((1, 40, 30.0), (2, 60, 50.0), (3, 20, 40.0), (9, 10, 20.0))]}
    gl = {m["key"]: m for m in dash.goals(rows, history, cur, yt, NOW, {"shares_per_1k": 10, "yt_views": 100})}
    assert gl["shares_per_1k"]["now"] is not None and gl["shares_per_1k"]["goal"] == 10
    assert gl["saves_per_1k"]["goal"] is None
    assert gl["yt_views"]["now"] == 40 and gl["yt_views"]["prev"] == 10 and gl["yt_percent"]["now"] == 40
    assert dash.goal_color(gl["shares_per_1k"]) == dash.DOWN_BAD
    assert dash.goal_color({"now": 120, "goal": 100}) == dash.UP_GOOD and dash.goal_color({"now": None, "goal": 1}) == dash.INK2


def test_format_from_series_title_and_by_format(dash, tmp_path):
    ig, history = daily(4)
    rows = dash.reels(ig, history, NOW)
    for r in rows:
        day = r["ts"].astimezone(dash.IST)
        title = "Interview Roast #2 | x" if day.day % 2 else "Interview prep | y"
        (tmp_path / f"{day:%Y-%m-%d}.txt").write_text(f"# note\ntitle: {title}\n", encoding="utf-8")
    assert {dash.reel_format(r["ts"], tmp_path) for r in rows} == {"Interview Roast", "Interview prep"}
    assert dash.reel_format(NOW + timedelta(days=30), tmp_path) == "Other"
    groups = dash.by_format(rows, NOW, tmp_path)
    assert {g["format"] for g in groups} <= {"Interview Roast", "Interview prep"} and sum(g["reels"] for g in groups) >= 3


def test_tonight_links_story_and_reel(dash):
    tr = [("Reel", "Made", "", "Ep 4"), ("Story", "Posted", "", "18404300461203089"), ("Insta", "Posted", "", "https://x/reel/1")]
    got = dash.tonight_links(tr, "isha.07007", "https://github.com/o/r/actions/runs/1")
    assert got[0][3] == "https://github.com/o/r/actions/runs/1"
    assert got[1][3] == "https://www.instagram.com/stories/isha.07007/" and got[2][3] == "https://x/reel/1"
    assert dash.link_label("https://www.instagram.com/reel/DgZcdwmOlrx/") == "instagram.com/reel/DgZcdwmOlrx"
