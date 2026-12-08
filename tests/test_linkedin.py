"""LinkedIn (2026-11-23): the post's text, the Make webhook round trip, the report's LinkedIn stats and the report-only
mode. Nothing here opens a network connection."""

from __future__ import annotations

import io
import json
import tomllib

from conftest import ROOT, load

li = load("tools/linkedin-publisher/publish.py")
rp = load("tools/report/report.py")
CFG = tomllib.loads((ROOT / "tools/linkedin-publisher/config.toml").read_text(encoding="utf-8"))["linkedin"]
JOBS = [{"title": "Data Analyst", "company": "Acme", "where": "Pune, India", "work_mode": "onsite", "apply_url": "https://example.com/1",
         "category": "Data & AI", "subcategory": "Analytics & BI", "posted": "yesterday"},
        {"title": "QA Intern", "company": "Beta", "where": "Remote", "work_mode": "remote", "apply_url": "https://example.com/2",
         "category": "Data & AI", "subcategory": "Analytics & BI"},
        {"title": "Third", "company": "Gamma", "where": "Delhi, India", "apply_url": "https://example.com/3",
         "category": "Data & AI", "subcategory": "Analytics & BI"}]


def test_text_is_the_shared_format_with_hashtags():
    # 2026-12-08 (user): "on linkedin we gonna have same format" as Telegram: one category - subcategory, numbered jobs
    text = li.build_text(JOBS, CFG)
    assert text.startswith("🚨 Hiring for Data & AI - Analytics & BI:\n\n1. Data Analyst\nPune, India · On-site\nAcme\n"
                           "https://example.com/1\n\n2. QA Intern\nAnywhere · Remote\nBeta\nhttps://example.com/2\n\n3. Third\nDelhi, India\nGamma")
    assert "https://t.me/fresherjobs_isha" in text and "instagram.com/isha.07007" in text and "apify.com" in text
    assert text.endswith("#hiring #freshers #fresherjobs #jobsinindia #careers")
    assert "yesterday" not in text and "youtube" not in text.lower() and "aaj" not in text.lower()
    assert CFG["jobs"] == 5


def test_text_drops_whole_jobs_to_fit():
    long = [{**j, "apply_url": j["apply_url"] + "x" * 900} for j in JOBS]
    text = li.build_text(long, {**CFG, "text_max": 1500})
    assert len(text) <= 1500 and "1. Data Analyst" in text and "3. Third" not in text and text.endswith("#careers")
    assert "#" in li.little_text("#hiring") and li.little_text("#hiring").startswith("{hashtag|")


def test_day_jobs_only_from_the_telegram_list(tmp_path):
    (tmp_path / "daily-jobs.json").write_text(json.dumps(JOBS), encoding="utf-8")
    (tmp_path / "brief.json").write_text(json.dumps({"jobs": [{"title": "X", "company": "Y", "apply_url": "u"}]}), encoding="utf-8")
    assert [j["company"] for j in li.day_jobs(tmp_path, 2)] == ["Acme", "Beta"]
    (tmp_path / "daily-jobs.json").unlink()
    assert li.day_jobs(tmp_path, 2) == []  # 2026-12-08: the reel's mixed jobs never stand in for the day's subcategory


def run_main(monkeypatch, folder, env: dict, answer: dict | None = None):
    sent = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        sent.append(json.loads(req.data))
        return Resp(json.dumps(answer or {}).encode())

    for k in ("MAKE_LINKEDIN_POST_WEBHOOK",):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(li.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(li, "load_env_files", lambda *a, **k: None)  # never the PC's real .env
    monkeypatch.setattr("sys.argv", ["publish.py", "--folder", str(folder)])
    li.main()
    return sent


def test_posts_through_the_webhook_and_records_it(tmp_path, monkeypatch):
    (tmp_path / "daily-jobs.json").write_text(json.dumps(JOBS), encoding="utf-8")
    sent = run_main(monkeypatch, tmp_path, {"MAKE_LINKEDIN_POST_WEBHOOK": "https://hook.example/abc"},
                    {"post_id": "urn:li:share:123"})
    assert len(sent) == 1 and "1. Data Analyst" in sent[0]["text"] and "image_base64" not in sent[0]
    assert r"{hashtag|\#|hiring}" in sent[0]["text"]  # sent in LinkedIn's little text format: real hashtags
    rec = json.loads((tmp_path / "posted.json").read_text(encoding="utf-8"))
    assert rec["linkedin_post_id"] == "urn:li:share:123"
    assert rec["linkedin_url"] == "https://www.linkedin.com/feed/update/urn:li:share:123/"
    assert run_main(monkeypatch, tmp_path, {"MAKE_LINKEDIN_POST_WEBHOOK": "https://hook.example/abc"}) == []  # once


def test_kind_text_by_default(tmp_path, monkeypatch):
    (tmp_path / "daily-jobs.json").write_text(json.dumps(JOBS), encoding="utf-8")
    sent = run_main(monkeypatch, tmp_path, {"MAKE_LINKEDIN_POST_WEBHOOK": "https://hook.example/abc"}, {"id": "x"})
    assert CFG["post_as"] == "text"
    assert sent[0]["kind"] == "text" and sent[0]["file_base64"] == "" and sent[0]["file_name"] == ""


def test_video_falls_back_when_too_big_or_missing(tmp_path, monkeypatch):
    cfg = dict(CFG, max_file_mb=1)
    monkeypatch.setattr(li, "cover_image", lambda video, s, w, out: (out.write_bytes(b"jpg"), out)[1] if video.is_file() else None)
    assert li.attachment(tmp_path, "video", cfg, tmp_path)[0] == "text"  # no reel at all
    (tmp_path / "reel.mp4").write_bytes(b"0" * (2 * 1024 * 1024))       # 2 MB > 1 MB
    kind, file, mime = li.attachment(tmp_path, "video", cfg, tmp_path)
    assert (kind, mime, file.suffix) == ("image", "image/jpeg", ".jpg")
    (tmp_path / "reel.mp4").write_bytes(b"0" * 1000)                   # small enough
    kind, file, mime = li.attachment(tmp_path, "video", cfg, tmp_path)
    assert (kind, file.name, mime) == ("video", "reel.mp4", "video/mp4")


def test_no_webhook_skips_quietly(tmp_path, monkeypatch, capsys):
    (tmp_path / "daily-jobs.json").write_text(json.dumps(JOBS), encoding="utf-8")
    assert run_main(monkeypatch, tmp_path, {}) == []
    assert "not set" in capsys.readouterr().out
    assert not (tmp_path / "posted.json").exists()


def test_report_reads_linkedin_stats_and_tracks_growth(monkeypatch):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setenv("MAKE_LINKEDIN_STATS_WEBHOOK", "https://hook.example/stats")
    monkeypatch.setattr(rp.urllib.request, "urlopen", lambda req, timeout=0: Resp(json.dumps(
        {"followers": "12", "impressions": 340, "clicks": 9, "likes": 4, "engagement": 0.05}).encode()))
    cfg = tomllib.loads((ROOT / "tools/report/config.toml").read_text(encoding="utf-8"))["linkedin"]
    li_stats = rp.linkedin_stats(cfg)
    assert li_stats["followers"] == 12 and li_stats["totals"]["impressions"] == 340
    snap = rp.snapshot({}, {}, others={"li": li_stats})
    prev = {"li": {"followers": 10, "totals": {"impressions": 300, "clicks": 5}}}
    rows = {name: (now, ch) for name, now, ch in rp.growth_rows(snap, [prev, None])}
    assert rows["LinkedIn followers"][1][0] == "+2"
    assert rows["LinkedIn impressions (all posts)"][1][0] == "+40"
    monkeypatch.delenv("MAKE_LINKEDIN_STATS_WEBHOOK")
    assert rp.linkedin_stats(cfg) == {}


def test_little_text_escapes_and_keeps_hashtags():
    assert li.little_text("Fix (3 step) a_b #fresherjobs") == r"Fix \(3 step\) a\_b {hashtag|\#|fresherjobs}"
