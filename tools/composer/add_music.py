"""Turns downloaded music tracks into the reels' beds in public/music (the composer plays one per reel, under the voice).

  python tools/composer/add_music.py FILE.mp3 [FILE.mp3 ...] --title "Soul Jazz" ... --artist ... --source URL

For each track: skip the quiet intro (from the first moment the momentary loudness stays within 4 LU of the track's
median for 3 s), keep `--seconds` from there, bring it to -16 LUFS with a plain gain (the level the old synth beds had,
so [audio] music_gain_db = -13 still puts it ~15 dB under the -14 LUFS voice), and write <name>.m4a plus its entry in
public/music/music.json (length, where it came from, its licence).

2026-12-15: the user asked for smooth jazz beds instead of the three synth ones (make_music.py, now in
public/music/synth). From Mixkit (Stock Music Free License: commercial use in videos, social media included, no
credit needed); picked from its 23 jazz tracks by measurement: steady loudness (LRA under ~5 LU) and at most ~41% of
the energy in the voice band (300-3000 Hz), so a sax or piano lead doesn't sit on top of the dialogue.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MUSIC = ROOT / "public" / "music"
TARGET_LUFS = -16.0


def loudness(path: Path) -> tuple[float, list[float]]:
    """Integrated LUFS and the momentary loudness every 0.1 s (ffmpeg ebur128)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), [float(x) for x in re.findall(r"M:\s*(-?[\d.]+)", r)]


def full_from(momentary: list[float], hold: int = 30, within: float = 4.0) -> float:
    """Seconds into the track where it is at full level: the first 0.1 s step from which the next `hold` steps all stay
    within `within` LU of the median."""
    if not momentary:
        return 0.0
    med = float(np.median(momentary))
    for i in range(len(momentary)):
        if all(m > med - within for m in momentary[i:i + hold]):
            return round(i * 0.1, 1)
    return 0.0


def prepare(src: Path, out: Path, seconds: float) -> dict:
    lufs, mom = loudness(src)
    start = full_from(mom)
    gain = TARGET_LUFS - lufs
    af = f"volume={gain:.2f}dB,alimiter=limit=0.97:level=false,afade=t=in:d=0.05,afade=t=out:st={seconds - 0.05:.2f}:d=0.05"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start}", "-t", f"{seconds}", "-i", str(src),
                    "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "160k", str(out)], check=True)
    got, _ = loudness(out)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout.strip())
    return {"seconds": round(dur, 2), "from_seconds": start, "lufs": round(got, 1)}


def main() -> None:
    p = argparse.ArgumentParser(description="Add downloaded tracks to public/music as reel beds.")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--title", action="append", default=[], help="one per file, in order (default: the file name)")
    p.add_argument("--artist", action="append", default=[])
    p.add_argument("--source", action="append", default=[], help="the page or file URL it came from")
    p.add_argument("--license", default="Mixkit Stock Music Free License (https://mixkit.co/license/#musicFree)")
    p.add_argument("--seconds", type=float, default=80.0, help="length kept (reels run ~20-45 s)")
    a = p.parse_args()
    manifest_path = MUSIC / "music.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    for i, f in enumerate(a.files):
        name = re.sub(r"[^a-z0-9]+", "-", f.stem.lower()).strip("-")
        out = MUSIC / f"{name}.m4a"
        info = prepare(f, out, a.seconds)
        info.update({"title": a.title[i] if i < len(a.title) else f.stem, "artist": a.artist[i] if i < len(a.artist) else "",
                     "source": a.source[i] if i < len(a.source) else "", "license": a.license})
        manifest[out.name] = info
        print(f"{out.name}: {info['seconds']} s from {info['from_seconds']} s, {info['lufs']} LUFS", flush=True)
    manifest_path.write_text(json.dumps(dict(sorted(manifest.items())), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
