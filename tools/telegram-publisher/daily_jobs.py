"""
Daily jobs post for the Telegram channel (user, 2026-11-18): a reel and 1-2 links a day gave nobody a reason to join, so
the channel gets one short message of N fresh jobs every day, whatever the reel is about (a value episode has none).

    python tools/telegram-publisher/daily_jobs.py --folder content/<date> [--dry-run]

Jobs (user, 2026-12-08): `count` jobs of ONE category - subcategory, India + remote; today's subcategory from
[daily_jobs] subcategories, a different one each day, the next one when today's has too few. They come from the job
feed through content-data-preparation's own filters (fresh, fresher-level, live apply link, distinct companies). The
text is tools/jobs-post's format (heading, numbered jobs, Apify / channel / Instagram links), the same on Threads and
LinkedIn. Needs TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL and JOB_FEED_API_KEY.
Writes telegram_jobs_message_id into the folder's posted.json and skips when it is already there; the jobs themselves go
to the folder's daily-jobs.json, which Threads and LinkedIn post.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import tomllib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IST = timezone(timedelta(hours=5, minutes=30))


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tg_pub = load("tg_publish", HERE / "publish.py")
prep = load("prep_content", ROOT / "tools" / "content-data-preparation" / "prepare_content.py")
jobs_post = load("jobs_post", ROOT / "tools" / "jobs-post" / "jobs_post.py")


def pick_jobs(count: int, subcategories: list[str], filters: dict, today: date, log=print, exclude: str = "") -> list[dict]:
    """`count` jobs of ONE subcategory (user, 2026-12-08: "single category/subcategory's 5 jobs, not 1 of many"): today's
    subcategory from the list (a different one each day), India + remote (`filters`); one job per company, live links.
    A subcategory without `count` such jobs today is passed over for the next one, so a post is never mixed or short
    while another has enough; if none has enough, the fullest one is used. Titles matching `exclude` (gig / freelance /
    volunteer work) are left out."""
    skip = re.compile(exclude, re.I) if exclude else None
    cfg = prep.load_config(ROOT / "tools" / "content-data-preparation" / "config.toml")
    key = os.environ.get(cfg["api"]["key_env"], "").strip()
    if not key:
        sys.exit(f"set {cfg['api']['key_env']}")
    start = today.toordinal() % len(subcategories)
    best: list[dict] = []
    for sub in subcategories[start:] + subcategories[:start]:
        want_cat, _, want_sub = (x.strip() for x in sub.partition("›"))
        try:
            _, usable = prep.choose_jobs(cfg, key, {**filters, "subcategories": sub}, 0, [], today, lambda *_: None)
        except RuntimeError as e:
            log(f"  {sub}: {e}")
            continue
        chosen, seen = [], set()
        for j in usable:
            j = {**j, "company": re.sub(r"^home\s*\|\s*", "", j["company"], flags=re.I)}  # "Home | Jobbasket"
            if (j.get("subcategory") or "").lower() != want_sub.lower() or (j.get("category") or "").lower() != want_cat.lower():
                continue  # the post's heading names one subcategory: every job must be in it
            if j["company"].lower() in seen or (skip and skip.search(j["title"])):
                continue
            if cfg["rules"].get("check_links", True) and not prep.link_is_live(j["apply_url"]):
                continue
            chosen.append(j)
            seen.add(j["company"].lower())
            if len(chosen) >= count:
                break
        log(f"  {sub}: {len(chosen)} of {count}")
        if len(chosen) >= count:
            return chosen
        best = max(best, chosen, key=len)
    return best


def message(jobs: list[dict]) -> str:
    return jobs_post.post(jobs, html=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--folder", type=Path, help="the day's reel folder (its jobs go first; posted.json gets the record)")
    p.add_argument("--dry-run", action="store_true", help="pick the jobs and show the message; post nothing")
    p.add_argument("--config", type=Path, default=HERE / "config.toml")
    a = p.parse_args()
    cfg = tomllib.loads(a.config.read_text(encoding="utf-8"))
    tg, dj = cfg["telegram"], cfg["daily_jobs"]
    tg_pub.load_env_files([(a.config.resolve().parent / f).resolve() for f in tg.get("env_files", [])])
    folder = a.folder.resolve() if a.folder else None
    record_path = folder / "posted.json" if folder else None
    record = tg_pub.read_json(record_path) if record_path else {}
    if record.get("telegram_jobs_message_id"):
        print(f"daily jobs already posted: {record.get('telegram_jobs_url') or record['telegram_jobs_message_id']}")
        return
    today = datetime.now(IST).date()
    print(f"picking {dj['count']} jobs ...")
    jobs = pick_jobs(dj["count"], dj["subcategories"], dj["filters"], today, exclude=dj.get("exclude_titles", ""))
    if not jobs:
        sys.exit("no jobs found today: nothing posted")
    text = message(jobs)
    if a.dry_run:
        print("---\n" + text + "\n---\n(dry run: nothing posted)")
        return
    token, channel = os.environ.get(tg["token_env"], "").strip(), os.environ.get(tg["channel_env"], "").strip()
    if not token or not channel:
        sys.exit(f"set {tg['token_env']} and {tg['channel_env']}")
    channel = channel if channel.startswith(("@", "-")) else "@" + channel
    msg = tg_pub.Bot(token).call("sendMessage", {"chat_id": channel, "text": text, "parse_mode": "HTML",
                                                 "link_preview_options": {"is_disabled": True}})
    link = f"https://telegram.me/{channel[1:]}/{msg['message_id']}" if channel.startswith("@") else ""
    print(f"daily jobs posted ({len(jobs)}): {link or msg['message_id']}")
    if record_path:
        record = tg_pub.read_json(record_path)
        record.update({"telegram_jobs_message_id": msg["message_id"], "telegram_jobs_url": link, "telegram_jobs_count": len(jobs)})
        record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        # the same jobs for the LinkedIn post (Threads and LinkedIn post the same, in tools/jobs-post's format), so both say the same thing
        keep = ("title", "company", "where", "work_mode", "apply_url", "category", "subcategory")  # the posts' "Hiring for"
        (folder / "daily-jobs.json").write_text(json.dumps([{k: j.get(k) for k in keep} for j in jobs], indent=1,
                                                           ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
