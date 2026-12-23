"""
trends.py: which topics small Indian career / office channels are getting views on, read-only.

    python tools/youtube-publisher/trends.py                          # the TOPICS below
    python tools/youtube-publisher/trends.py "gen z manager hindi"    # your own searches

Two searches per topic, because sorting by views alone shows only the winners:
  ordinary   the newest 50 Shorts that are 10-60 days old: their median views and the share over 10k. This is what an average
             upload on the topic gets, so it is the number to choose topics by.
  breakouts  the most viewed of the last 120 days from channels under 50k subscribers, by views / subscribers. A small
             channel's hit is the topic's doing, not the audience's. Read these for the situation; never copy the lines.

YouTube's API gives 10,000 units a day, shared with the uploads: a topic costs about 205 units, so at most 15 a run.
Needs youtube.readonly (authorize.py). First run: 2026-12-23, results in custom-skills/job-shorts-playbook/NICHE.md.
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://www.googleapis.com/youtube/v3/"
TOPICS = ["gen z employee vs manager hindi", "sarkari naukri vs private job", "office mein extra kaam boss employee hindi",
          "resignation notice period hindi", "PF withdrawal kaise kare", "ctc in hand salary hindi",
          "job interview comedy hindi", "interview tips freshers hindi", "job scam fraud hindi", "resume tips freshers hindi"]
SMALL = 50_000        # subscribers: above this a hit may be the channel's audience
ORDINARY = 20_000     # subscribers: the channels an "ordinary" upload is counted from
MOST_TOPICS = 15


def seconds(iso: str) -> int:
    """PT1M30S -> 90. Hours or days count as far too long for a Short."""
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", iso)
    return int(m[1] or 0) * 60 + int(m[2] or 0) if m else 9999


def ordinary(rows: list[dict]) -> dict:
    views = [r["views"] for r in rows if r["subs"] < ORDINARY]
    return {"n": len(views), "median": st.median(views) if views else 0,
            "over_10k": sum(v >= 10_000 for v in views) / len(views) if views else 0}


def breakouts(rows: list[dict], top: int = 6) -> list[dict]:
    hits = [r for r in rows if r["subs"] < SMALL and r["views"] >= SMALL and r["seconds"] <= 180]
    return sorted(hits, key=lambda r: -r["views"] / max(r["subs"], 500))[:top]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("topics", nargs="*", help="searches to use instead of the built-in list")
    topics = p.parse_args().topics or TOPICS
    if len(topics) > MOST_TOPICS:
        sys.exit(f"at most {MOST_TOPICS} topics a run: the quota is shared with the uploads")
    sys.stdout.reconfigure(encoding="utf-8")
    spec = importlib.util.spec_from_file_location("yt_reoptimize", HERE / "reoptimize.py")
    re_opt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(re_opt)  # also makes Google calls use IPv4 (this PC's IPv6 route hangs)
    yt = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))["youtube"]
    re_opt.pub.load_env_files([(HERE / f).resolve() for f in yt.get("env_files", [])])
    headers = {"Authorization": f"Bearer {re_opt.pub.access_token(yt)}"}
    now = datetime.now(timezone.utc)
    ago = lambda days: (now - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")  # noqa: E731

    def get(path: str, **q) -> dict:
        with re_opt.pub.request(API + path + "?" + urllib.parse.urlencode(q), headers=headers) as r:
            return json.loads(r.read())

    def search(q: str, **more) -> list[dict]:
        ids = [i["id"]["videoId"] for i in get("search", part="id", q=q, type="video", videoDuration="short", regionCode="IN",
                                               relevanceLanguage="hi", maxResults=50, **more).get("items", [])]
        videos = get("videos", part="snippet,statistics,contentDetails", id=",".join(ids))["items"] if ids else []
        channels = sorted({v["snippet"]["channelId"] for v in videos})
        subs = {}
        if channels:
            subs = {c["id"]: int(c["statistics"].get("subscriberCount", 0))
                    for c in get("channels", part="statistics", id=",".join(channels), maxResults=50).get("items", [])}
        return [{"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                 "views": int(v["statistics"].get("viewCount", 0)), "subs": subs.get(v["snippet"]["channelId"], 0),
                 "seconds": seconds(v["contentDetails"]["duration"])} for v in videos]

    found = [(t, ordinary(search(t, order="date", publishedAfter=ago(60), publishedBefore=ago(10))),
              breakouts(search(t, order="viewCount", publishedAfter=ago(120)))) for t in topics]
    print("ordinary small-channel upload\n   n   median  over 10k  topic")
    for t, o, _ in sorted(found, key=lambda f: -f[1]["median"]):
        print(f"{o['n']:4}  {o['median']:7,.0f}  {o['over_10k']:8.0%}  {t}" + ("  (few videos: weak evidence)" if o["n"] < 20 else ""))
    for t, _, hits in found:
        print(f"\nbreakouts: {t}")
        for r in hits:
            print(f"  {r['views']:>10,} views  {r['subs']:>6,} subs  {r['seconds']:3}s  {r['title'][:80]}  youtu.be/{r['id']}")


if __name__ == "__main__":
    main()
