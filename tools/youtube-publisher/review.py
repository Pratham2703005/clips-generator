"""
review.py: how the Shorts are doing, read-only, with the numbers that matter in the Shorts feed.

    python tools/youtube-publisher/review.py [--days 30]

stay    engaged views / views: the share that didn't swipe away at once. 92% of our views are the Shorts feed (2026-12-23),
        so this is the opening's score.
viewed  average % watched (over 100 is possible: loops).
line 1  words in the first spoken line (scripts/daily, matched by "Bunty part N" in the description, else by its "# yt_title:").

Ends with the two tests in EXPERIMENTS.md: short first lines against long ones (24-30 Dec 2026), and the breakout topics
(scripts marked "# test: breakout", 31 Dec - 13 Jan) against the planned reel of the same day. YouTube's analytics lag
2-3 days, so the newest Shorts show "-". Needs youtube.readonly and yt-analytics.readonly (authorize.py).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import statistics as st
import sys
import tomllib
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAILY = HERE.parents[1] / "scripts" / "daily"
SHORT = 5     # words: a first line up to this long is over in about 2 s
ENOUGH = 100  # views: below this the shares are noise


def first_lines() -> dict[int, int]:
    """Bunty part number -> words in its first spoken line."""
    out = {}
    for p in DAILY.glob("*.txt"):
        text = p.read_text(encoding="utf-8").split("--- description")[0]
        part = re.search(r"^hook: *BUNTY PART (\d+)", text, re.M)
        line = re.search(r"^(?!hook:|#)\w[\w ]*(?:\([^)]*\))?: *(.+)$", text, re.M)
        if part and line:
            out[int(part[1])] = len(re.sub(r"\[[^\]]*\]", "", line[1]).split())
    return out


def title_parts() -> dict[str, int]:
    """A script's own YouTube title -> its Bunty part number: how a Short without a description is matched (2026-12-25)."""
    out = {}
    for p in DAILY.glob("*.txt"):
        text = p.read_text(encoding="utf-8")
        part, title = re.search(r"^hook: *BUNTY PART (\d+)", text, re.M), re.search(r"^# *yt_title: *(.+?)\s*$", text, re.M)
        if part and title:
            out[title[1]] = int(part[1])
    return out


def rows_of(videos: list[dict], stats: dict[str, dict], words: dict[int, int], since: str, titles: dict[str, int] | None = None) -> list[dict]:
    out = []
    for v in videos:
        sn = v["snippet"]
        if v.get("status", {}).get("privacyStatus") != "public" or sn["publishedAt"][:10] < since:
            continue
        a = stats.get(v["id"], {})
        views = a.get("views") or 0
        m = re.search(r"\bBunty part (\d+)", sn.get("description", ""), re.I)
        part = int(m[1]) if m else (titles or {}).get(sn["title"].strip())
        out.append({"date": sn["publishedAt"][:10], "title": sn["title"], "views": views,
                    "stay": a["engagedViews"] / views if views else None, "viewed": a.get("averageViewPercentage"),
                    "subs": a.get("subscribersGained", 0), "words": words.get(part), "part": part})
    return sorted(out, key=lambda r: r["date"])


def test_parts(name: str) -> dict[int, bool]:
    """Bunty part number -> marked '# test: <name>', for the days that have a marked script."""
    texts = {p.name: p.read_text(encoding="utf-8") for p in DAILY.glob("*.txt")}
    marked = {n for n, t in texts.items() if re.search(rf"^# test: *{re.escape(name)}\s*$", t, re.M)}
    days = {n[:10] for n in marked}
    return {int(m[1]): n in marked for n, t in texts.items()
            if n[:10] in days and (m := re.search(r"^hook: *BUNTY PART (\d+)", t, re.M))}


def topic_groups(rows: list[dict], parts: dict[int, bool]) -> dict[str, list[dict]]:
    use = [r for r in rows if r["part"] in parts and r["stay"] is not None]
    return {"breakout": [r for r in use if parts[r["part"]]], "planned": [r for r in use if not parts[r["part"]]]}


def opener_groups(rows: list[dict]) -> dict[str, list[float]]:
    use = [r for r in rows if r["words"] and r["stay"] is not None and r["views"] >= ENOUGH]
    return {"short": [r["stay"] for r in use if r["words"] <= SHORT], "long": [r["stay"] for r in use if r["words"] > SHORT]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=30)
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    spec = importlib.util.spec_from_file_location("yt_reoptimize", HERE / "reoptimize.py")
    re_opt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(re_opt)  # also makes Google calls use IPv4 (this PC's IPv6 route hangs)
    yt = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))["youtube"]
    re_opt.CHANNEL_ID = yt.get("channel_id", "")
    re_opt.pub.load_env_files([(HERE / f).resolve() for f in yt.get("env_files", [])])
    token = re_opt.pub.access_token(yt)
    since = (date.today() - timedelta(days=a.days)).isoformat()
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": since, "endDate": date.today().isoformat(),
                                "dimensions": "video", "sort": "-views", "maxResults": 200,
                                "metrics": "views,engagedViews,averageViewPercentage,subscribersGained"})
    with re_opt.pub.request("https://youtubeanalytics.googleapis.com/v2/reports?" + q, headers={"Authorization": f"Bearer {token}"}) as r:
        d = json.loads(r.read())
    names = [h["name"] for h in d["columnHeaders"]]
    stats = {row[0]: dict(zip(names, row)) for row in d.get("rows") or []}
    rows = rows_of(re_opt.uploads(token), stats, first_lines(), since, title_parts())
    pct = lambda x, k=100: "-" if x is None else f"{x * k:.0f}%"  # noqa: E731
    print("date        views  stay  viewed  subs  line 1  title")
    for r in rows:
        print(f"{r['date']}  {r['views'] or '-':>5}  {pct(r['stay']):>4}  {pct(r['viewed'], 1):>6}  {r['subs']:>4}  {r['words'] or '-':>6}  {r['title'][:60]}")
    counted = [r for r in rows if r["views"]]
    if counted:
        total = sum(r["views"] for r in counted)
        print(f"\nmedian views {st.median(r['views'] for r in counted):.0f}, stay {sum(r['stay'] * r['views'] for r in counted) / total:.0%}, "
              f"subscribers per 1,000 views {1000 * sum(r['subs'] for r in counted) / total:.1f}")
    print(f"\nOpener: first line up to {SHORT} words against longer ({ENOUGH}+ views only)")
    for name, g in opener_groups(rows).items():
        print(f"  {name:5}  n {len(g):2}  " + (f"mean stay {st.mean(g):.0%}" if g else "no data yet"))
    groups = topic_groups(rows, test_parts("breakout"))
    if any(groups.values()):
        print("\nBreakout topics against the same days' planned reels")
        for name, g in groups.items():
            print(f"  {name:8}  n {len(g):2}  " + (f"median views {st.median(r['views'] for r in g):.0f}, mean stay "
                                                  f"{st.mean(r['stay'] for r in g):.0%}" if g else "no data yet"))


if __name__ == "__main__":
    main()
