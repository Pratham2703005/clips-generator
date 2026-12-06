"""
linkedin-publisher: the day's post on the LinkedIn Page "Isha - Job Shorts" (user, 2026-11-23), through a Make.com scenario.

    python tools/linkedin-publisher/publish.py --folder content/<date> [--as text|image|video] [--dry-run]

Only the day's jobs (user, 2026-12-05: "only post daily 5 jobs, no content regarding video or image"): the first
`jobs` jobs (daily-jobs.json from the Telegram jobs step, else the reel's own in brief.json) and "Aaj ki aur jobs" + the
Telegram channel. No reel text, no video link, so it posts even on a day the reel fails.

What goes with the text is `post_as` in config.toml (or --as), one Make scenario for all three (user, 2026-12-05:
"flexible ... image, reel or only text"):
- text: the text alone (the default now);
- image: the reel's cover frame as a JPEG;
- video: reel.mp4, when it is under `max_file_mb` (Make's free plan takes files up to 5 MB; a reel is ~20 MB).
A missing or too-big file falls back a step (video -> image -> text) and says so. It POSTs
{kind, text, day, title, file_base64, file_name, file_mime} to the webhook in MAKE_LINKEDIN_POST_WEBHOOK; the
scenario's router picks the LinkedIn module by `kind` and answers with {"post_id": "urn:li:share:..."} (any JSON with
an id). Writes linkedin_post_id / linkedin_url /
linkedin_posted_at into posted.json and skips when they are already there. No webhook set: says so and exits 0
(the report shows the post as skipped). The webhook URL is a secret: it is never printed.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "config.toml"


def load_env_files(paths: list[Path]) -> None:
    for p in paths:
        if not p.is_file():
            continue
        for raw in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", raw)
            if m and m.group(1) not in os.environ:
                os.environ[m.group(1)] = m.group(2).strip("'\"")


def read_json(path: Path) -> dict | list:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        return {}


# lines that belong to Instagram only (the DM ask, the bio link) or to another section
SKIP = re.compile(r"link in bio|\bcomment karo\b|\bDM mein\b|^#|^kal\b|^job in this episode|^- .+ at .+|^\s*apply:", re.I)


def day_jobs(folder: Path, n: int) -> list[dict]:
    jobs = read_json(folder / "daily-jobs.json")
    if not isinstance(jobs, list) or not jobs:
        brief = read_json(folder / "brief.json")
        jobs = brief.get("jobs", []) if isinstance(brief, dict) else []
    return [j for j in jobs if j.get("title") and j.get("company") and j.get("apply_url")][:n]


def hiring_for(j: dict) -> str:
    """'Hiring for Data & AI - Machine learning & AI' from the job's category and subcategory (user, 2026-12-06)."""
    cat, sub = (j.get("category") or "").strip(), (j.get("subcategory") or "").strip()
    what = f"{cat} - {sub}" if cat and sub and sub.lower() != cat.lower() else cat or sub or "freshers"
    return f"Hiring for {what}"


def job_block(j: dict, link: bool = True) -> str:
    """One job in the user's order (2026-12-06): Hiring for ..., Role, Company, Apply link, Location."""
    rows = [hiring_for(j), f"Role: {j['title']}", f"Company: {j['company']}"]
    if link and j.get("apply_url"):
        rows.append(f"Apply link: {j['apply_url']}")
    if j.get("where"):
        rows.append(f"Location: {j['where']}")
    return "\n".join(rows)


def build_text(jobs: list[dict], cfg: dict) -> str:
    """Only the day's jobs (user, 2026-12-05: "only post daily 5 jobs, no content regarding video or image"), written
    the way a professional HR would post them, in English, with hashtags (user, 2026-12-06)."""
    tags = " ".join(cfg.get("hashtags", []))
    tail = [cfg.get("note", ""), f"More openings are shared every day here: {cfg['telegram_url']}", tags]
    for k in range(len(jobs), -1, -1):  # whole jobs are dropped from the end until the post fits, never cut mid-line
        text = "\n\n".join([job_block(j) for j in jobs[:k]] + [t for t in tail if t])
        if len(text) <= cfg["text_max"]:
            return text
    return text[: cfg["text_max"]]


LITTLE = re.compile(r"[\\|{}@\[\]()<>#*_~]")  # LinkedIn's reserved characters, backslash included


def little_text(text: str) -> str:
    """LinkedIn's "little text format" (the API's post text, passed through by Make): reserved characters need a
    backslash, or the post is cut at the first one (an unescaped "(" ends it); "#tag" becomes a real hashtag."""
    out = []
    for tok in re.split(r"(#\w+)", text):
        out.append("{hashtag|\\#|" + tok[1:] + "}" if re.fullmatch(r"#\w+", tok) else LITTLE.sub(lambda m: "\\" + m.group(0), tok))
    return "".join(out)


KINDS = ("text", "image", "video")


def cover_image(video: Path, seconds: float, width: int, out: Path) -> Path | None:
    """The reel's cover frame as a JPEG (~200 kB); None without ffmpeg or a reel."""
    if not shutil.which("ffmpeg") or not video.is_file():
        return None
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(seconds), "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={width}:-2", "-q:v", "3", str(out)], capture_output=True)
    return out if r.returncode == 0 and out.is_file() else None


def attachment(folder: Path, kind: str, cfg: dict, tmp: Path) -> tuple[str, Path | None, str]:
    """(kind actually used, file or None, mime). Falls back video -> image -> text when a file is missing or too big."""
    limit = cfg.get("max_file_mb", 5) * 1024 * 1024
    reel = folder / "reel.mp4"
    if kind == "video":
        if reel.is_file() and reel.stat().st_size <= limit:
            return "video", reel, "video/mp4"
        why = "no reel.mp4" if not reel.is_file() else f"reel.mp4 is {reel.stat().st_size / 1048576:.1f} MB (limit {cfg.get('max_file_mb', 5)} MB)"
        print(f"video: {why}, posting the cover image instead")
        kind = "image"
    if kind == "image":
        seconds = (read_json(folder / "compose.json") or {}).get("cover_seconds", cfg.get("cover_seconds", 0.3))
        img = cover_image(reel, seconds, cfg.get("image_width", 1080), tmp / f"{folder.name}.jpg")
        if img and img.stat().st_size <= limit:
            return "image", img, "image/jpeg"
        print("image: no cover frame (no reel.mp4 or ffmpeg), posting the text alone")
    return "text", None, ""


def post(webhook: str, payload: dict, timeout: int, api_key: str = "") -> dict:
    headers = {"Content-Type": "application/json"}
    if api_key:  # the webhook's API key authentication (Make checks the x-make-apikey header)
        headers["x-make-apikey"] = api_key
    req = urllib.request.Request(webhook, data=json.dumps(payload).encode(), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:  # the message never holds the webhook URL
        raise RuntimeError(f"Make webhook: HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Make webhook: {e.reason}") from None
    try:
        return json.loads(body) if body.strip() else {}
    except ValueError:
        return {"raw": body.strip()[:300]}


def post_id(answer: dict) -> str:
    for k in ("post_id", "id", "urn", "share", "post"):
        v = answer.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--folder", type=Path, required=True, help="the reel's folder (description.txt, posted.json, reel.mp4)")
    p.add_argument("--as", dest="kind", choices=KINDS, help="text, image (cover frame) or video (reel); default: post_as")
    p.add_argument("--dry-run", action="store_true", help="show the post's text; send nothing")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    a = p.parse_args()
    cfg = tomllib.loads(a.config.read_text(encoding="utf-8"))["linkedin"]
    load_env_files([(a.config.resolve().parent / f).resolve() for f in cfg.get("env_files", [])])
    folder = a.folder.resolve()
    record_path = folder / "posted.json"
    record = read_json(record_path)
    if record.get("linkedin_post_id"):
        print(f"already on LinkedIn: {record.get('linkedin_url') or record['linkedin_post_id']}")
        return
    jobs = day_jobs(folder, cfg["jobs"])
    if not jobs:
        sys.exit("no jobs for today (daily-jobs.json / brief.json): LinkedIn not posted")
    text = build_text(jobs, cfg)
    kind = a.kind or cfg.get("post_as", "text")
    if kind not in KINDS:
        sys.exit(f"post_as must be one of {', '.join(KINDS)}, not {kind!r}")
    webhook = os.environ.get(cfg["webhook_env"], "").strip()
    if not webhook and not a.dry_run:
        print(f"{cfg['webhook_env']} is not set: LinkedIn skipped")
        return
    with tempfile.TemporaryDirectory() as tmp:
        kind, file, mime = attachment(folder, kind, cfg, Path(tmp))
        if a.dry_run:
            extra = f"{kind}: {file.name} ({file.stat().st_size / 1024:.0f} kB)" if file else "text only"
            print("---\n" + text + "\n---\n" + extra + "\n(dry run: nothing sent)")
            return
        payload = {"kind": kind, "text": little_text(text), "day": folder.name, "title": f"Fresher jobs {folder.name}",
                   "file_base64": base64.b64encode(file.read_bytes()).decode() if file else "",
                   "file_name": file.name if file else "", "file_mime": mime}
    answer = post(webhook, payload, cfg["timeout"], os.environ.get(cfg.get("api_key_env", ""), "").strip())
    pid = post_id(answer)
    if not pid:
        sys.exit(f"Make answered without a post id: {json.dumps(answer)[:300]}")
    url = f"https://www.linkedin.com/feed/update/{pid}/" if pid.startswith("urn:li:") else cfg["page_url"]
    record = read_json(record_path)
    record.update({"linkedin_post_id": pid, "linkedin_url": url,
                   "linkedin_posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"LinkedIn post up: {url}")


if __name__ == "__main__":
    main()
