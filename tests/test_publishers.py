"""The publishers' text and posting logic, with fake APIs: nothing leaves this machine."""

from __future__ import annotations

import json
import re
import tomllib
from datetime import date, datetime, timezone

import pytest

from conftest import ROOT, load

ig = load("tools/instagram-publisher/publish.py")
fb = load("tools/facebook-publisher/publish.py")
th = load("tools/threads-publisher/publish.py")
tg = load("tools/telegram-publisher/publish.py")
yt = load("tools/youtube-publisher/publish.py")

POLL = {"every_seconds": 0, "max_minutes": 1}
REFUSED = 'POST upload: HTTP 400: {"retriable": false, "type": "ProcessingFailedError", "message": "Request processing failed"}'


# ---------- Instagram ----------

class FakeIg:
    """Graph API + upload host. upload_fails: how many uploads ProcessingFailedError refuses (99 = all)."""
    version = "v26.0"

    def __init__(self, upload_fails=0, create_error=None):
        self.upload_fails, self.create_error, self.calls = upload_fails, create_error, []

    def call(self, method, path, fields=None, url=None, body=None, headers=None):
        self.calls.append((method, path or "upload", dict(fields or {})))
        if url:
            if self.upload_fails > 0:
                self.upload_fails -= 1
                raise RuntimeError(REFUSED)
            return {"success": True}
        if path.endswith("/media"):
            if self.create_error:
                raise RuntimeError(self.create_error)
            return {"id": "C1", "uri": "https://rupload.example/x"}
        if method == "GET":
            return {"status_code": "FINISHED", "permalink": "https://instagram.com/reel/x"}
        if path.endswith("media_publish"):
            return {"id": "M1"}
        raise AssertionError(f"unexpected call {method} {path}")


class FakeHosted:
    def __init__(self):
        self.gets = 0

    def get(self):
        self.gets += 1
        return "https://github.com/o/r/releases/download/reel-uploads/a.mp4"


def video(tmp_path):
    v = tmp_path / "reel.mp4"
    v.write_bytes(b"x" * 3000)
    return v


def test_ig_upload_in_one_piece(tmp_path):
    api = FakeIg()
    assert ig.post(api, "U", video(tmp_path), "REELS", {"caption": "c"}, POLL, 8, FakeHosted()) == "M1"
    assert sum(1 for c in api.calls if c[1] == "upload") == 1


def test_ig_pieces_after_a_refused_upload(tmp_path):
    api, hosted = FakeIg(upload_fails=1), FakeHosted()
    assert ig.post(api, "U", video(tmp_path), "REELS", {}, POLL, 8, hosted) == "M1"
    assert hosted.gets == 0


def test_ig_video_url_when_uploads_keep_failing(tmp_path):
    """2026-11-13: every upload refused; the reel must still go up, from the temporary link."""
    api, hosted = FakeIg(upload_fails=99), FakeHosted()
    assert ig.post(api, "U", video(tmp_path), "STORIES", {}, POLL, 8, hosted) == "M1"
    assert hosted.gets == 1
    made = [c[2] for c in api.calls if c[1] == "U/media"]
    assert "video_url" in made[-1] and "upload_type" not in made[-1]


def test_ig_without_fallback_the_error_shows(tmp_path):
    with pytest.raises(RuntimeError, match="ProcessingFailedError"):
        ig.post(FakeIg(upload_fails=99), "U", video(tmp_path), "REELS", {}, POLL, 8, None)


def test_ig_other_errors_are_not_retried(tmp_path):
    api = FakeIg(create_error="POST media: HTTP 400: Invalid parameter (code 100, subcode 2207026)")
    with pytest.raises(RuntimeError, match="2207026"):
        ig.post(api, "U", video(tmp_path), "REELS", {}, POLL, 8, FakeHosted())
    assert len(api.calls) == 1


def test_ig_trial_not_eligible_is_recorded(reel_folder):
    vf = reel_folder / "variants" / "trial"
    vf.mkdir(parents=True)
    (vf / "reel.mp4").write_bytes(b"x" * 100)
    cfg = {"poll": POLL}
    igc = {"caption_max": 2200, "hashtags_max": 5, "cover_seconds": 2.2}
    ig.post_trial(FakeIg(create_error="HTTP 400: not eligible (code 9, subcode 2207081)"), "U", reel_folder, igc, cfg, False)
    rec = json.loads((reel_folder / "posted.json").read_text(encoding="utf-8"))
    assert rec["trial_status"] == "not eligible"


def test_ig_caption_keeps_five_hashtags(reel_folder):
    (reel_folder / "description.txt").write_text("Hi\n#a #b #c #d #e #f #g", encoding="utf-8")
    cap = ig.caption_for(reel_folder, {"caption_max": 2200, "hashtags_max": 5})
    assert cap.split() == ["Hi", "#a", "#b", "#c", "#d", "#e"]


# ---------- Threads ----------

def test_threads_question_only(reel_folder):
    (reel_folder / "threads.txt").write_text("Weakness kya batate ho?\n", encoding="utf-8")
    assert th.threads_text(reel_folder, 500, "https://site") == "Weakness kya batate ho?\n\n#interviewtips"
    assert th.threads_text(reel_folder, 500, "https://site", topic_tag=False) == "Weakness kya batate ho?"


def test_threads_falls_back_to_the_description(reel_folder):
    t = th.threads_text(reel_folder, 500, "https://site")
    assert t.endswith("#interviewtips") and t.count("#") == 1
    assert "link in bio" not in t and "https://site" in t
    assert len(th.threads_text(reel_folder, 120, "")) <= 120


def test_threads_jobs_post(tmp_path):
    # 2026-12-08 (user): the same format as Telegram and LinkedIn, apply links included, so it goes up as a thread
    jobs = [{"title": f"Graduate Engineer {i}", "company": f"Company{i}", "where": "Bengaluru, India", "work_mode": "onsite",
             "category": "Software Engineering", "subcategory": "Backend",
             "apply_url": f"https://careers.example.com/jobs/{i}" + "x" * 80} for i in range(5)]
    (tmp_path / "daily-jobs.json").write_text(json.dumps(jobs + [{"title": "No company"}]), encoding="utf-8")
    got = th.day_jobs(tmp_path, 5)
    assert [j["company"] for j in got] == [f"Company{i}" for i in range(5)]
    pieces = th.jobs_thread(got, 500, "#fresherjobs")
    assert len(pieces) > 1 and all(len(p) <= 500 for p in pieces)
    assert pieces[0].startswith("🚨 Hiring for Software Engineering - Backend:\n\n1. Graduate Engineer 0\nBengaluru, India · On-site\nCompany0\nhttps://careers.example.com/jobs/0")
    whole = "\n\n".join(pieces)
    assert all(f"{i + 1}. Graduate Engineer {i}" in whole and f"jobs/{i}" in whole for i in range(5))  # every job, whole
    assert "https://t.me/fresherjobs_isha" in pieces[-1] and "instagram.com/isha.07007" in pieces[-1]
    assert "apify.com" in pieces[-1] and pieces[-1].endswith("#fresherjobs")
    assert th.day_jobs(tmp_path / "missing", 5) == []


def _threads_run(tmp_path, monkeypatch, record: dict, recent: list[dict], refuse_first_reply: bool = False,
                 refuse: str = ""):
    """main() for the jobs thread against a fake Threads API; returns (calls, posted.json). `refuse`: replies whose
    text starts with it are always refused."""
    jobs = [{"title": f"Analyst {i}", "company": f"Co{i}", "where": "Pune, India", "work_mode": "onsite",
             "category": "Data & AI", "subcategory": "Analytics & BI", "apply_url": f"https://x.example/{i}" + "y" * 90}
            for i in range(5)]
    (tmp_path / "daily-jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    if record:
        (tmp_path / "posted.json").write_text(json.dumps(record), encoding="utf-8")
    calls, n, refused = [], [0], [False]

    def fake(method, path, token, fields=None):
        fields = fields or {}
        calls.append((method, path, fields.get("reply_to_id", ""), fields.get("text", "")[:20]))
        if path == "me":
            return {"id": "u", "username": "isha.07007"}
        if method == "GET" and path.endswith("/threads"):
            return {"data": recent}
        if method == "GET":
            return {"status": "FINISHED", "permalink": f"https://threads.net/p/{path}"}
        if path.endswith("/threads"):
            if refuse_first_reply and fields.get("reply_to_id") and not refused[0]:
                refused[0] = True
                raise RuntimeError("POST threads: HTTP 400: An unknown error occurred (code 1, subcode 2207051)")
            if refuse and fields.get("reply_to_id") and fields.get("text", "").startswith(refuse):
                raise RuntimeError("POST threads: HTTP 400: An unknown error occurred (code 1, subcode 2207051)")
            n[0] += 1
            return {"id": f"c{n[0]}"}
        return {"id": "m" + fields["creation_id"][1:]}

    monkeypatch.setattr(th, "call", fake)
    monkeypatch.setattr(th.time, "sleep", lambda s: None)
    monkeypatch.setattr(th, "load_env_files", lambda *a, **k: None)
    monkeypatch.setenv("THREADS_ACCESS_TOKEN", "t")
    monkeypatch.setenv("THREADS_USER_ID", "u")
    monkeypatch.setattr("sys.argv", ["publish.py", "--folder", str(tmp_path), "--as", "jobs"])
    th.main()
    return calls, json.loads((tmp_path / "posted.json").read_text(encoding="utf-8"))


def test_threads_reply_refused_once_is_retried(tmp_path, monkeypatch):
    # 9 Dec 2026: the first reply was refused (subcode 2207051); it is tried again, and every post is recorded
    calls, rec = _threads_run(tmp_path, monkeypatch, {}, [], refuse_first_reply=True)
    posts = [c for c in calls if c[0] == "POST" and c[1].endswith("/threads")]
    assert rec["threads_id"] == "m1" and len(rec["threads_reply_ids"]) == len(posts) - 2  # one refused try
    assert [c[2] for c in posts][1:3] == ["m1", "m1"]   # the retry answers the same post


def test_threads_finishes_a_half_posted_thread(tmp_path, monkeypatch):
    # an earlier run posted the first post and one reply, then stopped: only the rest goes up, after that reply
    calls, rec = _threads_run(tmp_path, monkeypatch, {"threads_id": "m7", "threads_reply_ids": ["m8"]}, [])
    posts = [c for c in calls if c[0] == "POST" and c[1].endswith("/threads")]
    pieces = th.jobs_thread(th.day_jobs(tmp_path, 5), 500, "#fresherjobs")
    assert len(posts) == len(pieces) - 2 and posts[0][2] == "m8"
    assert rec["threads_id"] == "m7" and rec["threads_reply_ids"][0] == "m8"
    calls, _ = _threads_run(tmp_path, monkeypatch, rec, [])
    assert not [c for c in calls if c[0] == "POST"]   # complete: a third run posts nothing


def _analyst_jobs():
    return [{"title": f"Analyst {i}", "company": f"Co{i}", "where": "Pune, India", "work_mode": "onsite",
             "category": "Data & AI", "subcategory": "Analytics & BI", "apply_url": f"https://x.example/{i}" + "y" * 90}
            for i in range(5)]


def test_threads_refused_footer_reply_is_not_a_failure(tmp_path, monkeypatch):
    # 10 Dec 2026: every job went up, then the footer-only reply (links, no job) was refused and the step failed
    pieces = th.jobs_thread(_analyst_jobs(), 500, "#fresherjobs")
    footer = "\n".join(th.jobs_post.footer(_analyst_jobs()))
    assert len(pieces) == 3 and pieces[-1].startswith(footer[:40])   # the shape the real night had
    calls, rec = _threads_run(tmp_path, monkeypatch, {}, [], refuse=pieces[-1][:20])
    assert rec["threads_footer"] == "refused" and len(rec["threads_reply_ids"]) == 1
    calls, _ = _threads_run(tmp_path, monkeypatch, rec, [], refuse=pieces[-1][:20])
    assert not [c for c in calls if c[0] == "POST"]   # done: a rerun does not ask again


def test_threads_refused_job_reply_still_fails(tmp_path, monkeypatch):
    pieces = th.jobs_thread(_analyst_jobs(), 500, "#fresherjobs")
    with pytest.raises(RuntimeError):
        _threads_run(tmp_path, monkeypatch, {}, [], refuse=pieces[1][:20])
    rec = json.loads((tmp_path / "posted.json").read_text(encoding="utf-8"))
    assert "threads_footer" not in rec and rec["threads_reply_ids"] == []


def test_threads_reuses_a_first_post_with_no_record(tmp_path, monkeypatch):
    # 9 Dec 2026: the first post went up but posted.json never said so; the next run finds it by its text
    jobs = [{"title": f"Analyst {i}", "company": f"Co{i}", "where": "Pune, India", "work_mode": "onsite",
             "category": "Data & AI", "subcategory": "Analytics & BI", "apply_url": f"https://x.example/{i}" + "y" * 90}
            for i in range(5)]
    first = th.jobs_thread(jobs, 500, "#fresherjobs")[0]
    now = th.datetime.now(th.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
    calls, rec = _threads_run(tmp_path, monkeypatch, {}, [{"id": "old1", "text": first, "timestamp": now}])
    posts = [c for c in calls if c[0] == "POST" and c[1].endswith("/threads")]
    assert rec["threads_id"] == "old1" and posts[0][2] == "old1" and all(c[2] for c in posts)  # replies only


# ---------- Facebook ----------

def test_facebook_without_links(reel_folder):
    note = "Apply links: Telegram pe fresherjobs_isha search karo."
    cap = fb.caption_for(reel_folder, 2200, "https://site", links=False, links_note=note)
    assert "http" not in cap and "link in bio" not in cap.lower()
    assert note in cap and cap.splitlines()[-1].startswith("#")
    assert "- Data Analyst at Infosys" in cap  # the job itself stays, only its link goes


def test_facebook_with_links(reel_folder):
    cap = fb.caption_for(reel_folder, 2200, "https://site")
    assert "every day: https://site" in cap


# ---------- Telegram ----------

def test_telegram_channel_text(reel_folder):
    (reel_folder / "brief.json").write_text(json.dumps({"platform": {"id": "n8n", "name": "n8n", "url": "https://n8n.io/workflows/1"}}),
                                            encoding="utf-8")
    t = tg.channel_text(reel_folder)
    assert t.startswith("Interview prep | Test")
    # a promo reel's own jobs go with it again (2026-12-08): the day's jobs post is one subcategory and leaves them out
    assert ("Apply:" in t) == ("Apply:" in (reel_folder / "description.txt").read_text(encoding="utf-8"))
    assert t.endswith("N8n: https://n8n.io/workflows/1")
    cap, rest = tg.caption_parts(reel_folder, 20, 4096)
    assert len(cap) <= 20 and rest


dj = load("tools/telegram-publisher/daily_jobs.py")


def test_daily_jobs_message():
    # 2026-12-08 (user): "🚨 Hiring for category - subcategory:", numbered title / place · mode / company / link, no "yesterday"
    jobs = [{"title": "Data Analyst <Fresher> " + "x" * 80, "company": "A&B", "where": "Pune, India", "work_mode": "hybrid",
             "posted": "yesterday", "apply_url": "https://x.com/a?b=1&c=2", "category": "Data & AI", "subcategory": "Analytics & BI"},
            {"title": "BI Intern", "company": "C", "where": "Remote (India)", "work_mode": "remote", "apply_url": "https://c.io/1",
             "category": "Data & AI", "subcategory": "Analytics & BI"}]
    m = dj.message(jobs)
    assert m.startswith("🚨 Hiring for Data &amp; AI - Analytics &amp; BI:\n\n1. Data Analyst &lt;Fresher&gt;")
    assert "\nPune, India · Hybrid\nA&amp;B\nhttps://x.com/a?b=1&amp;c=2\n\n2. BI Intern\nIndia · Remote\nC\nhttps://c.io/1" in m
    assert "yesterday" not in m and "…" in m
    assert "Need more Analytics &amp; BI jobs? https://apify.com/pk07007/ats-jobs-api" in m
    assert m.endswith("Follow here for interview prep: https://www.instagram.com/isha.07007/")


def test_daily_jobs_one_subcategory(monkeypatch):
    # 2026-12-08 (user): 5 jobs of ONE subcategory, never one job each from many; a short one is passed over
    from datetime import date

    def job(i, sub, co=None):
        return {"title": f"Role {i}", "company": co or f"Co{i}", "where": "Pune, India", "apply_url": f"https://j/{i}",
                "category": "Data & AI", "subcategory": sub}
    feed = {"Data & AI › Analytics & BI": [job(1, "Analytics & BI"), job(2, "Analytics & BI")],
            "Data & AI › Data engineering": [job(i, "Data engineering") for i in range(3, 6)] + [job(6, "Analytics & BI")]
            + [job(7, "Data engineering", co="Co3")] + [job(i, "Data engineering") for i in range(8, 10)]}
    asked = []
    monkeypatch.setenv("JOB_FEED_API_KEY", "k")
    monkeypatch.setattr(dj.prep, "choose_jobs", lambda cfg, key, f, *a, **k: (asked.append(f), ([], feed[f["subcategories"]]))[1])
    monkeypatch.setattr(dj.prep, "link_is_live", lambda url: True)
    subs = list(feed)
    day = date.fromordinal(len(subs) * 1000)               # starts at the first subcategory
    got = dj.pick_jobs(5, subs, {"countries": "India", "includeWorldwideRemote": "true"}, day, log=lambda *_: None)
    assert [j["title"] for j in got] == ["Role 3", "Role 4", "Role 5", "Role 8", "Role 9"]  # other subcategory and repeat company out
    assert {j["subcategory"] for j in got} == {"Data engineering"}
    assert asked[0] == {"countries": "India", "includeWorldwideRemote": "true", "subcategories": "Data & AI › Analytics & BI"}
    feed["Data & AI › Data engineering"] = feed["Data & AI › Data engineering"][:2]
    assert len(dj.pick_jobs(5, subs, {}, day, log=lambda *_: None)) == 2  # none has 5: the fullest one, still one subcategory


def test_telegram_reel_has_the_instagram_link(reel_folder):
    (reel_folder / "posted.json").write_text(json.dumps({"permalink": "https://www.instagram.com/reel/abc/"}), encoding="utf-8")
    assert tg.channel_text(reel_folder).endswith("Watch it on Instagram: https://www.instagram.com/reel/abc/")


def test_telegram_value_episode_has_no_jobs(reel_folder):
    (reel_folder / "description.txt").write_text(
        "Search line\nInterview prep\nTips.\nInstagram pe \"JOBS\" comment karo, link DM mein.\nSave karo.\n\n#a", encoding="utf-8")
    # the tips go along (2026-11-18); the label, the Instagram-only ask and the hashtags don't
    assert tg.channel_text(reel_folder) == "Interview prep | Test\n\nTips."


# ---------- YouTube ----------

def test_youtube_title():
    t = yt.make_title("Interview prep | Strengths and weaknesses",
                      "Strengths and weaknesses answer for freshers | What is your weakness interview", 92)
    assert t.startswith("Strengths and weaknesses answer for freshers") and len(t) <= 92


def test_youtube_metadata(reel_folder):
    v = {"title_max": 100, "shorts_tag": True, "description_max": 5000, "category_id": "27", "language": "hi",
         "privacy": "private", "made_for_kids": False, "synthetic_media": True, "site_url": "https://site"}
    md = yt.metadata(reel_folder, v)  # suggest=False: no network in tests
    assert md["snippet"]["title"].endswith("#Shorts") and len(md["snippet"]["title"]) <= 100
    assert "every day: https://site" in md["snippet"]["description"]
    assert {"interviewtips", "hrinterview"} <= set(md["snippet"]["tags"])


def test_youtube_title_keyword_then_hook(reel_folder):
    s = json.loads((reel_folder / "script.json").read_text(encoding="utf-8"))
    s["hook_card"] = "'I WORK TOO HARD' = GALAT"
    (reel_folder / "script.json").write_text(json.dumps(s), encoding="utf-8")
    (reel_folder / "description.txt").write_text("Strengths and weaknesses answer for freshers | HR interview\nBody\n#a", encoding="utf-8")
    v = {"title_max": 100, "shorts_tag": True, "description_max": 5000, "category_id": "27", "language": "hi",
         "privacy": "public", "made_for_kids": False, "synthetic_media": False}
    title = yt.metadata(reel_folder, v)["snippet"]["title"]
    assert title.startswith("Strengths and weaknesses answer for freshers") and "'I work too hard' = galat" in title


def test_sentence_case_keeps_acronyms():
    assert yt.sentence_case("LOW CGPA? SORRY MAT BOLO") == "Low CGPA? Sorry mat bolo"
    assert yt.sentence_case("NA HARDWORKING. NA PASSIONATE.") == "Na hardworking. Na passionate."


def test_youtube_tags(monkeypatch):
    monkeypatch.setattr(yt, "suggestions", lambda q: ["why should we hire you best answer", "why should we hire you meme",
                                                     "why should we hire you in hindi"])
    desc = "Why should we hire you answer for freshers | HR interview questions\nBody\n#interviewtips #fresherjobs"
    tags = yt.make_tags(desc)
    assert tags[:2] == ["why should we hire you answer for freshers", "hr interview questions"]
    assert "why should we hire you best answer" in tags and not any("meme" in t for t in tags)
    assert tags[-2:] == ["interviewtips", "fresherjobs"]
    long = yt.make_tags("x" * 90 + " | " + " | ".join(f"phrase number {i} here" for i in range(60)), 450, suggest=False)
    assert sum(len(t) + (2 if " " in t else 0) + 1 for t in long) <= 450


def test_upload_name():
    assert yt.upload_name("Why should we hire you answer for freshers | Na hardworking. #Shorts") == \
        "why-should-we-hire-you-answer-for-freshers-na-hardworking.mp4"


def test_captions_from_timeline(reel_folder, tmp_path):
    (reel_folder / "timeline.json").write_text(json.dumps({"lines": [
        {"text": "Do sau applications.", "start": 0.0, "end": 2.4}, {"text": "Follow karo.", "start": 2.4, "end": 4.0}]}), encoding="utf-8")
    var = reel_folder / "variants" / "youtube"
    var.mkdir(parents=True)
    (var / "script.json").write_text(json.dumps({"lines": [{"text": "Do sau applications."}, {"text": "Subscribe karo."}]}), encoding="utf-8")
    lines = yt.caption_lines(reel_folder, var)
    assert lines[-1] == (2.4, 4.0, "Subscribe karo.")
    assert yt.srt(lines).startswith("1\n00:00:00,000 --> 00:00:02,400\nDo sau applications.\n")


def test_captions_failure_never_raises(reel_folder, monkeypatch):
    (reel_folder / "timeline.json").write_text(json.dumps({"lines": [{"text": "Hi.", "start": 0, "end": 1}]}), encoding="utf-8")
    def refuse(*a, **k):
        raise RuntimeError("POST /upload/youtube/v3/captions: HTTP 403: insufficient scopes")
    monkeypatch.setattr(yt, "request", refuse)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    out = yt.add_captions("T", "VID", reel_folder, reel_folder, {"caption_languages": ["hi-Latn", "en"]})
    assert "force-ssl" in out["youtube_captions"]["hi-Latn"] and out["youtube_captions"]["en"] == "skipped"


def test_youtube_publish_time():
    early = datetime(2026, 11, 13, 0, 5, tzinfo=yt.IST).astimezone(timezone.utc)  # the nightly run, 00:05 IST
    when = yt.publish_time("19:00", early)
    assert when and when.hour == 19
    late = datetime(2026, 11, 13, 18, 50, tzinfo=yt.IST)
    assert yt.publish_time("19:00", late) is None  # under 15 min away: public right away


def test_youtube_config_publishes_at_once():
    """User, 2026-11-22: no schedule, the Short goes public with the other platforms (was 19:00 IST from 2026-11-14)."""
    import tomllib
    from conftest import ROOT
    cfg = tomllib.loads((ROOT / "tools/youtube-publisher/config.toml").read_text(encoding="utf-8"))
    assert cfg["video"]["publish_at"] == ""
    assert yt.publish_time(cfg["video"]["publish_at"]) is None


def test_youtube_cover_without_ffmpeg(reel_folder, monkeypatch):
    """2026-11-10: the Post reel runner had no ffmpeg and the step failed after the upload."""
    monkeypatch.setattr(yt.shutil, "which", lambda name: None)
    assert yt.cover_frame(reel_folder, reel_folder / "reel.mp4", 2.2) is None


# ---------- Instagram comment -> DM ----------

igdm = load("tools/instagram-dm/reply_comments.py")


@pytest.mark.parametrize("text,want", [("JOBS", True), ("jobs pls", True), ("Link?", True), ("telegram link do", True),
                                       ("🔥", True), ("🙏🙏 ", True), ("❤️", True), ("👍 nice", False),
                                       ("great video", False), ("jobless life 😂", False), ("", False)])
def test_dm_wants_link(text, want):
    assert igdm.wants_link(text, ["job", "jobs", "link", "daily jobs", "telegram", "channel"], True) is want


def test_dm_config_parses():
    import tomllib
    from conftest import ROOT
    dm_cfg = tomllib.loads((ROOT / "tools/instagram-dm/config.toml").read_text(encoding="utf-8"))["dm"]
    assert "telegram.me/fresherjobs_isha" in dm_cfg["message"] and dm_cfg["max_age_days"] <= 7


def test_dm_card_then_text_fallback(monkeypatch):
    dm_cfg = {"message": "text", "card": {"title": "T", "subtitle": "S", "buttons": [{"title": "Telegram kholo", "url": "https://t"}]}}
    sent = []

    def fake(api, path, payload):
        sent.append(payload["message"])
        if "attachment" in payload["message"]:
            raise RuntimeError("POST x: HTTP 400: template not supported (code 100, subcode None)")
    monkeypatch.setattr(igdm, "_post_json", fake)
    assert igdm.private_reply(None, "U", "C", dm_cfg) == "text"
    assert "attachment" in sent[0] and sent[1] == {"text": "text"}

    def no_permission(api, path, payload):
        raise RuntimeError("POST x: HTTP 403: (#10) no permission (code 10, subcode None)")
    monkeypatch.setattr(igdm, "_post_json", no_permission)
    with pytest.raises(RuntimeError):
        igdm.private_reply(None, "U", "C", dm_cfg)


@pytest.mark.parametrize("text,want", [("mining engineer", True), ("B.Tech fresher hu", True), ("any vacancy?", True),
                                       ("jobless life 😂", False), ("great video", False)])
def test_dm_role_words(text, want):
    import tomllib
    from conftest import ROOT
    dm_cfg = tomllib.loads((ROOT / "tools/instagram-dm/config.toml").read_text(encoding="utf-8"))["dm"]
    assert igdm.wants_link(text, dm_cfg["keywords"], True, dm_cfg["role_words"]) is want


# ---------- 2026-12-23: the YouTube channel review ----------

def test_youtube_title_is_short_and_says_things_once():
    yt = load("tools/youtube-publisher/publish.py")
    t = yt.short_title("Bunty part 15: chhutti kaise maange?", "Office mein chhutti kaise maange? Leave tips | First job | Bunty part 15", 60)
    assert t == "Office mein chhutti kaise maange? Leave tips | First job"  # no series name, no repeated hook
    assert yt.short_title("Bunty part 20: PF mat nikalo", "PF nikaale ya transfer kare? | Job change", 60) == "PF nikaale ya transfer kare? | PF mat nikalo | Job change"
    long = "Joining pe service bond sign karne se pehle ye 3 sawaal poocho"
    assert yt.short_title("Bond?", f"{long} | Offer letter tips", 60) == long
    assert yt.short_title("x", "Bunty part 3", 60) == ""


def test_youtube_never_promises_a_dm():
    yt = load("tools/youtube-publisher/publish.py")
    v = tomllib.loads((ROOT / "tools/youtube-publisher/config.toml").read_text(encoding="utf-8"))["video"]
    for p in (ROOT / "scripts/daily").glob("*.txt"):
        desc = yt.no_dm(p.read_text(encoding="utf-8").split("--- description")[1].strip(), v["dm_line"])
        assert not re.search(r"\bDM\b", desc) and desc.count(v["dm_line"]) == 1, p.name
    assert yt.no_dm("a\nlink DM mein", "") == "a\nlink DM mein"


def test_dm_line_fix_keeps_every_other_field(monkeypatch):
    ro = load("tools/youtube-publisher/reoptimize.py")
    sent = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(ro.pub, "request", lambda url, data, headers, method: sent.append(json.loads(data)) or Reply())
    sn = {"title": "T", "description": "one\nlink DM mein\n#x", "tags": ["a"], "categoryId": "27", "defaultLanguage": "hi", "channelId": "c"}
    videos = [{"id": "1", "snippet": sn, "status": {"privacyStatus": "public"}},
              {"id": "2", "snippet": sn, "status": {"privacyStatus": "private"}},
              {"id": "3", "snippet": {**sn, "description": "fine"}, "status": {"privacyStatus": "public"}}]
    assert ro.fix_dm_lines("t", videos, "NEW", False) == 1 and sent == []  # dry run writes nothing
    ro.fix_dm_lines("t", videos, "NEW", True)
    assert sent == [{"id": "1", "snippet": {"title": "T", "tags": ["a"], "categoryId": "27", "defaultLanguage": "hi", "description": "one\nNEW\n#x"}}]


def test_review_groups_openers():
    rv = load("tools/youtube-publisher/review.py")
    words = rv.first_lines()
    assert len(words) >= 90 and words[15] == 5  # "Sir, kal nahi aaunga. Bye."
    vid = lambda i, part: {"id": i, "status": {"privacyStatus": "public"}, "snippet": {"publishedAt": "2026-12-19T01:00:00Z", "title": i, "description": f"x | Bunty part {part}"}}
    stats = {"a": {"views": 1000, "engagedViews": 400}, "b": {"views": 1000, "engagedViews": 200}, "c": {"views": 50, "engagedViews": 50}}
    rows = rv.rows_of([vid("a", 1), vid("b", 2), vid("c", 1), vid("d", 1)], stats, {1: 5, 2: 9}, "2026-12-01")
    assert rv.opener_groups(rows) == {"short": [0.4], "long": [0.2]}  # c: too few views, d: no analytics yet


def test_review_compares_breakout_topics_with_the_same_days():
    rv = load("tools/youtube-publisher/review.py")
    parts = rv.test_parts("breakout")
    assert len(parts) == 28 and sum(parts.values()) == 14  # 31 Dec - 13 Jan: one of the two reels each day
    row = lambda part, stay: {"part": part, "stay": stay, "views": 500}  # noqa: E731
    g = rv.topic_groups([row(47, 0.4), row(48, 0.3), row(47, None), row(1, 0.9), row(None, 0.9)], parts)
    assert [r["part"] for r in g["breakout"]] == [47] and [r["part"] for r in g["planned"]] == [48]


def test_trends_counts_ordinary_uploads_and_small_channel_hits():
    tr = load("tools/youtube-publisher/trends.py")
    assert (tr.seconds("PT1M30S"), tr.seconds("PT45S"), tr.seconds("PT1H2M")) == (90, 45, 9999)
    row = lambda views, subs, s=60: {"views": views, "subs": subs, "seconds": s}  # noqa: E731
    o = tr.ordinary([row(100, 10), row(300, 10), row(20_000, 10), row(9_000_000, 2_000_000)])
    assert o["n"] == 3 and o["median"] == 300 and round(o["over_10k"], 2) == 0.33
    assert tr.ordinary([])["median"] == 0
    hits = tr.breakouts([row(700_000, 5_000), row(900_000, 40_000), row(60_000, 100, 400), row(9_000_000, 2_000_000), row(900, 10)])
    assert [h["subs"] for h in hits] == [5_000, 40_000]  # by views per subscriber; long videos and big channels left out


# ---------- 2026-12-25: a week of bare Shorts (short titles, no description, no tags) ----------

def test_bare_shorts_through_the_day_then_back(reel_folder):
    v = tomllib.loads((ROOT / "tools/youtube-publisher/config.toml").read_text(encoding="utf-8"))["video"]
    v["bare_until"] = "2027-01-03"
    sj = json.loads((reel_folder / "script.json").read_text(encoding="utf-8"))
    (reel_folder / "script.json").write_text(json.dumps({**sj, "yt_title": "6 baje urgent kaam?! 👿"}), encoding="utf-8")
    sn = yt.metadata(reel_folder, v, today=date(2027, 1, 3))["snippet"]
    assert (sn["title"], sn["description"], sn["tags"]) == ("6 baje urgent kaam?! 👿", "", [])
    (reel_folder / "script.json").write_text(json.dumps(sj), encoding="utf-8")
    sn = yt.metadata(reel_folder, v, today=date(2027, 1, 4))["snippet"]
    assert sn["description"] and sn["tags"] and sn["title"].endswith("#Shorts")
    assert not yt.is_bare({"bare_until": ""}) and not yt.is_bare({})


def test_own_youtube_titles_are_short_and_tell_the_shorts_apart(run_py, tmp_path):
    rv = load("tools/youtube-publisher/review.py")
    files = [p for p in (ROOT / "scripts/daily").glob("*.txt") if "# yt_title:" in p.read_text(encoding="utf-8")]
    titles = rv.title_parts()
    assert len(titles) == len(files) >= 19 and all(len(t) <= 40 for t in titles)  # one title each: review.py matches by it
    folder = run_py.build_custom(ROOT / "scripts/daily/2026-12-31-pm.txt", {"left": "bunty", "right": "verma"}, "2026-12-31", folder=tmp_path / "r")
    assert titles[json.loads((folder / "script.json").read_text(encoding="utf-8"))["yt_title"]] == 40
    video = {"id": "a", "status": {"privacyStatus": "public"},
             "snippet": {"publishedAt": "2026-12-31T11:20:00Z", "title": "6 baje urgent kaam?! 👿", "description": ""}}
    assert rv.rows_of([video], {}, {40: 5}, "2026-12-01", titles)[0]["part"] == 40
