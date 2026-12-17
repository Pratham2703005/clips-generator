"""Check a finished voice take, and rebuild a bad one from the day's other takes. No TTS calls (replace_lines splices
in lines that generate_voice.py --revoice made).

Why (2026-11-27): Gemini's two-speaker TTS returned the 27 Nov reel with Arjun's first six lines in Riya's voice
(186-281 Hz; Arjun's Algenib is ~113 Hz). The captions matched only 62% of the words, the composer's timeline went
wrong (a caption frozen for 8 s, characters flickering in and out) and the reel was posted anyway. The trial and
YouTube takes of the same script, made in the same run, were fine (91%).

check_take   per line: the median pitch of the line (from timeline.json's line times) against each cast voice's
             measured pitch (voice-pitch.json). A line spoken nearer another cast voice is "wrong voice". The take
             fails when wrong-voice lines hold more than max_wrong_share of the words, or the captions matched fewer
             than min_match of the script's words.
splice_take  a bad take's voice rebuilt from good takes: every line taken from a take that has the same speaker and
             text and passed the check, consecutive lines from one take cut as one piece so the delivery stays natural.

Command line (for a day folder by hand):  python voice_check.py FOLDER [OTHER_TAKE_FOLDER ...] [--splice]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PITCH_FILES = [HERE / "voice-pitch.json", HERE / "voice-pitch-oldman.json"]
SR = 16000          # pitch is measured at 16 kHz mono
FRAME, HOP = 0.04, 0.01
F0_MIN, F0_MAX = 70.0, 400.0

DEFAULTS = {
    "min_match": 0.75,          # captions must match at least this share of the script's words
    "max_wrong_share": 0.15,    # at most this share of the words may be in another cast member's voice
    "margin_semitones": 2.0,    # a line counts as wrong only when it is this much nearer the other voice...
    "margin_share": 0.5,        # ...or this share of the gap between the two cast voices, if larger. Gemini moves a
                                # voice's pitch from take to take: on 28 Nov Arjun (Algenib ~114 Hz) sat at 114-152 Hz
                                # in the YouTube take, close to Bunty (Sadachbia ~168 Hz, only ~7 semitones away), and
                                # a fixed 2-semitone margin flagged 3 lines. A real swap sits ~the whole gap away.
    "min_voiced_frames": 8,     # lines with fewer voiced 10 ms frames ("Bilkul.") are not judged
    "min_gap_semitones": 3.0,   # cast voices closer than this can't be told apart by pitch: no voice test
}


# ---------- audio ----------

def load_audio(path: Path, sr: int = SR) -> np.ndarray:
    """Mono float32 at `sr` (ffmpeg decodes any format the pipeline writes)."""
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def frame_f0(x: np.ndarray, sr: int = SR) -> np.ndarray:
    """F0 per 10 ms frame (NaN where unvoiced), by normalised autocorrelation computed with an FFT."""
    n, hop = int(FRAME * sr), int(HOP * sr)
    if len(x) < n:
        return np.array([])
    count = 1 + (len(x) - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(count)[:, None]
    fr = x[idx]
    fr = fr - fr.mean(axis=1, keepdims=True)
    rms = np.sqrt((fr ** 2).mean(axis=1))
    spec = np.fft.rfft(fr * np.hanning(n), n=2 * n, axis=1)
    ac = np.fft.irfft(np.abs(spec) ** 2, axis=1)[:, :n]
    lo, hi = int(sr / F0_MAX), int(sr / F0_MIN)
    seg = ac[:, lo:hi]
    k = seg.argmax(axis=1)
    peak = seg[np.arange(count), k] / np.maximum(ac[:, 0], 1e-12)
    loud = rms > max(1e-4, 0.1 * np.percentile(rms, 95))
    f0 = sr / (lo + k)
    f0[(peak < 0.45) | ~loud] = np.nan
    return f0


def line_pitches(f0: np.ndarray, lines: list[dict]) -> list[tuple[float | None, int]]:
    """(median F0, voiced frames) for each timeline line."""
    out = []
    for ln in lines:
        a, b = int(float(ln["start"]) / HOP), int(math.ceil(float(ln["end"]) / HOP))
        v = f0[max(a, 0):max(b, 0)]
        v = v[~np.isnan(v)]
        out.append((float(np.median(v)) if len(v) else None, int(len(v))))
    return out


# ---------- cast pitch ----------

def voice_pitch() -> dict[str, float]:
    """voice name -> measured median Hz (voice-pitch.json, then the old-man audition)."""
    out: dict[str, float] = {}
    for f in PITCH_FILES:
        if f.is_file():
            for name, d in json.loads(f.read_text(encoding="utf-8")).items():
                out.setdefault(name, float(d["median_hz"]))
    return out


def cast_pitch(voice_json: dict, pitches: dict[str, float] | None = None) -> dict[str, float]:
    """speaker id -> Hz, from voice.json's "voices" ({speaker: {"voice": name}} or {speaker: name}). Unknown voices
    are left out."""
    pitches = voice_pitch() if pitches is None else pitches
    out = {}
    for spk, v in (voice_json.get("voices") or {}).items():
        name = v.get("voice") if isinstance(v, dict) else v
        if name in pitches:
            out[spk] = pitches[name]
    return out


def semitones(a: float, b: float) -> float:
    return 12.0 * math.log2(a / b)


# ---------- the check ----------

def words(text: str) -> int:
    return len(re.findall(r"[\w']+", text))


def check_take(script: dict, timeline: dict, pitches: list[tuple[float | None, int]], cast: dict[str, float],
               settings: dict | None = None, solo_lines: list[int] | None = None) -> dict:
    """{"ok", "match", "wrong_share", "lines": [...], "reasons": [...]} for one take. solo_lines: 1-based lines made in a
    single-voice TTS request (voice.json), which can't be in another voice whatever their pitch (2026-12-12: Riya's
    calm answer in Leda's own voice measured 210 Hz, near Malhotra's 205)."""
    solo_set = set(solo_lines or [])
    s = {**DEFAULTS, **(settings or {})}
    match = float(timeline.get("match") or 0.0)
    reasons = []
    if match < s["min_match"]:
        reasons.append(f"captions matched only {match:.0%} of the words (need {s['min_match']:.0%})")
    # 2026-12-14: both reels that day had Gemini speaking words not in the script (~19 s of an invented scene in the
    # evening one); the captions matched 96% of the script, so nothing failed. timeline.json's "unscripted" runs come
    # from caption-maker (whisper heard them, the script has no words there).
    extra = timeline.get("unscripted") or []
    if extra:
        reasons.append("words not in the script: " + "; ".join(
            f"{r['from']:.1f}-{r['to']:.1f} s ({r['extra_words']} words: {r['heard'][:60]})" for r in extra))
    speakers = sorted({ln["speaker"] for ln in script["lines"]})
    known = [spk for spk in speakers if spk in cast]
    gaps = [abs(semitones(cast[a], cast[b])) for i, a in enumerate(known) for b in known[i + 1:]]
    testable = len(known) >= 2 and len(known) == len(speakers) and min(gaps) >= s["min_gap_semitones"]
    def nearer_other(hz: float, spk: str, ref: dict[str, float]) -> str | None:
        """The other speaker this pitch is nearer to by the margin, against the reference pitches `ref`."""
        own = abs(semitones(hz, ref[spk]))
        near_spk, near = min(((o, abs(semitones(hz, ref[o]))) for o in known if o != spk), key=lambda t: t[1])
        gap = abs(semitones(ref[spk], ref[near_spk]))
        return near_spk if near + max(s["margin_semitones"], s["margin_share"] * gap) <= own else None

    rows, wrong_words, total_words = [], 0, 0
    for i, ln in enumerate(script["lines"]):
        hz, voiced = pitches[i] if i < len(pitches) else (None, 0)
        row = {"line": i + 1, "speaker": ln["speaker"], "hz": round(hz, 1) if hz else None, "voiced": voiced, "verdict": "ok"}
        if not testable:
            row["verdict"] = "not tested"
        elif hz is None or voiced < s["min_voiced_frames"]:
            row["verdict"] = "too short"
        elif i + 1 in solo_set:
            row["note"] = "single-voice request"
        else:
            other = nearer_other(hz, ln["speaker"], cast)
            if other:
                row["verdict"] = f"sounds like {other}"
        rows.append(row)

    # 2026-12-09: Gemini can move a whole take's pitch. That morning Verma (Charon, 123 Hz in the audition) spoke at
    # 94-106 Hz and Bunty (Sadachbia, 168 Hz) at ~166 Hz, so two of Bunty's lines at 111 and 130 Hz sat nearer Charon's
    # audition pitch. Both takes were held back, though a timbre comparison put line 2 at 83-90% Bunty and line 6 at
    # 50/50 (a swapped line sits with the other speaker). So a line is wrong only when it is also nearer the other speaker
    # as that speaker sounds in this take (the median of their lines that passed). A speaker with no passed line (every
    # line swapped, as on 27 Nov) has no take pitch, and the audition verdict stands.
    if testable:
        take_ref = {}
        for spk in known:
            ok_hz = [r["hz"] for r in rows if r["speaker"] == spk and r["verdict"] == "ok"]
            if ok_hz:
                take_ref[spk] = float(np.median(ok_hz))
        if len(take_ref) == len(known) and min(abs(semitones(take_ref[a], take_ref[b])) for i, a in enumerate(known)
                                               for b in known[i + 1:]) >= s["min_gap_semitones"]:
            for r in rows:
                if r["verdict"].startswith("sounds like") and not nearer_other(r["hz"], r["speaker"], take_ref):
                    r["verdict"] = "ok"
                    r["note"] = "nearer another voice's audition pitch, not as the voices sound in this take"
    for ln, r in zip(script["lines"], rows):
        w = words(ln["text"])
        total_words += w
        if r["verdict"].startswith("sounds like"):
            wrong_words += w
    share = wrong_words / total_words if total_words else 0.0
    if share > s["max_wrong_share"]:
        bad = [f"{r['line']} ({r['speaker']}, {r['hz']:.0f} Hz)" for r in rows if r["verdict"].startswith("sounds like")]
        reasons.append(f"{share:.0%} of the words are in another cast voice: lines {', '.join(bad)}")
    if not testable and len(speakers) >= 2:
        reasons_note = "voice test skipped (cast voices too close in pitch or not measured)"
    else:
        reasons_note = ""
    return {"ok": not reasons, "match": round(match, 3), "wrong_share": round(share, 3), "voice_tested": testable,
            "note": reasons_note, "reasons": reasons, "lines": rows, "unscripted": extra,
            # only the extra words are wrong: cut_unscripted can fix the take from its own audio
            "cuttable": bool(extra) and all("cut" in r for r in extra) and match >= s["min_match"] and share <= s["max_wrong_share"]}


def check_folder(folder: Path, settings: dict | None = None, pitches_hz: dict[str, float] | None = None) -> dict:
    """check_take for a take folder (script.json, timeline.json, voice.wav, voice.json); writes voice-check.json."""
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    timeline = json.loads((folder / "timeline.json").read_text(encoding="utf-8"))
    vj = json.loads((folder / "voice.json").read_text(encoding="utf-8")) if (folder / "voice.json").is_file() else {}
    cast = cast_pitch(vj, pitches_hz)
    f0 = frame_f0(load_audio(folder / "voice.wav"))
    res = check_take(script, timeline, line_pitches(f0, timeline.get("lines", [])), cast, settings, vj.get("solo_lines"))
    (folder / "voice-check.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return res


def summary(res: dict) -> str:
    if res["ok"]:
        return f"voice check ok (captions {res['match']:.0%}" + (", voices right)" if res.get("voice_tested") else ", voice test skipped)")
    return "voice check FAILED: " + "; ".join(res["reasons"])


# ---------- the cut ----------

def quietest(x: np.ndarray, sr: int, t: float, reach: float, lo: float, hi: float) -> float:
    """The time of the quietest 20 ms window within `reach` s of t (kept inside lo..hi): a cut edge set from Whisper's
    word times (off by ~0.1 s) moves into the pause, so it doesn't clip a word."""
    win = int(sr * 0.02)
    a, b = max(lo, t - reach), min(hi, t + reach)
    best, best_t = None, t
    k = a
    while k + 0.02 <= b:
        seg = x[int(k * sr):int(k * sr) + win].astype(np.float32)
        if len(seg):
            e = float((seg ** 2).mean())
            if best is None or e < best:
                best, best_t = e, k + 0.01
        k += 0.01
    return best_t


def cut_unscripted(wav: Path, runs: list[dict], out: Path, keep: float = 0.12, reach: float = 0.15) -> list[list[float]]:
    """Write out the voice with each run's "cut" stretch (between the spoken neighbours of words not in the script)
    taken out, leaving `keep` s of it as the pause; returns the stretches removed. No TTS call."""
    with wave.open(str(wav), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch)
    mono = x.mean(axis=1)
    spans = sorted((float(r["cut"][0]), float(r["cut"][1])) for r in runs if "cut" in r)
    chunks, at, removed = [], 0, []
    for a, b in spans:
        a, b = a + keep / 2, b - keep / 2
        if b <= a:
            continue
        a, b = quietest(mono, sr, a, reach, a - reach, b), quietest(mono, sr, b, reach, a, b + reach)
        if b <= a:
            continue
        ia, ib = max(int(a * sr), at), int(b * sr)
        if ib <= ia:
            continue
        chunks.append(x[at:ia])
        at = ib
        removed.append([round(a, 3), round(b, 3)])
    chunks.append(x[at:])
    with wave.open(str(out), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(width); w.setframerate(sr)
        w.writeframes(np.concatenate(chunks).astype(np.int16).tobytes())
    return removed


def shift_timeline(timeline: dict, removed: list[list[float]]) -> dict:
    """The timeline for the cut voice: times after a removed stretch move back by its length (a time inside one goes
    to where it was). No new Whisper pass: on 14 Dec the cut voices re-timed at 57% and 9% (Whisper wrote the
    Hinglish in English) though the uncut ones had matched 94-96%."""
    spans = sorted((float(a), float(b)) for a, b in removed)

    def move(t: float) -> float:
        t, back = float(t), 0.0
        for a, b in spans:
            if t >= b:
                back += b - a
            elif t > a:
                return round(a - back, 3)
        return round(t - back, 3)

    lines = []
    for ln in timeline.get("lines", []):
        words = [{**w, "start": move(w["start"]), "end": move(w["end"])} for w in ln.get("words", [])]
        lines.append({**ln, "start": move(ln["start"]), "end": move(ln["end"]), **({"words": words} if words else {})})
    cut = sum(b - a for a, b in spans)
    left = [r for r in timeline.get("unscripted") or [] if "cut" not in r]
    out = {**timeline, "lines": lines, "unscripted": left, "cut": [[a, b] for a, b in spans]}
    if "seconds" in timeline:
        out["seconds"] = round(float(timeline["seconds"]) - cut, 3)
    return out


# ---------- the re-voice ----------

def trim_clip(x: np.ndarray, sr: int, floor_db: float = -30.0, margin: float = 0.03) -> np.ndarray:
    """A re-voiced line with the quiet before and after it taken off (quiet = 10 ms windows this far below the clip's
    loudest window), keeping `margin` s on each side."""
    win = max(1, int(sr * 0.01))
    m = x.astype(np.float32).reshape(len(x), -1).mean(axis=1)
    n = len(m) // win
    if n == 0:
        return x
    rms = np.sqrt((m[: n * win].reshape(n, win) ** 2).mean(axis=1))
    loud = np.nonzero(rms >= rms.max() * 10 ** (floor_db / 20))[0]
    if not len(loud):
        return x
    a = max(0, loud[0] * win - int(margin * sr))
    b = min(len(x), (loud[-1] + 1) * win + int(margin * sr))
    return x[a:b]


def speech_rms(x: np.ndarray, sr: int) -> float:
    """RMS of the loud 10 ms windows (within 30 dB of the loudest): the level of the speech, not of its pauses."""
    win = max(1, int(sr * 0.01))
    m = x.astype(np.float32).reshape(len(x), -1).mean(axis=1)
    n = len(m) // win
    if n == 0:
        return 0.0
    rms = np.sqrt((m[: n * win].reshape(n, win) ** 2).mean(axis=1))
    loud = rms[rms >= rms.max() * 10 ** (-30 / 20)]
    return float(np.sqrt((loud ** 2).mean())) if len(loud) else 0.0


def replace_lines(wav: Path, timeline: dict, clips: list[dict], out: Path, pad: float = 0.15, reach: float = 0.1) -> dict:
    """Write `out`: the take in `wav` with each clip ({"first", "last": 0-based timeline lines, "wav": a re-voiced
    recording of those lines at the take's rate}) put in place of those lines. The pauses around them stay as they
    were (half the gap to the neighbouring line, at most `pad`), the cut edges move to the quietest point near them so
    no neighbouring word is clipped, and each clip is levelled to the speech it replaces. Returns the timeline for
    `out`: the re-voiced lines' words stretched over their clip, every later time moved by the change in length.
    No Whisper pass (2026-12-14: Whisper re-timed edited Hinglish voices badly)."""
    with wave.open(str(wav), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch)
    mono = x.mean(axis=1)
    dur = len(x) / sr
    tl = timeline["lines"]
    segs, chunks, at = [], [], 0
    for c in sorted(clips, key=lambda c: c["first"]):
        first, last = c["first"], c["last"]
        s, e = float(tl[first]["start"]), float(tl[last]["end"])
        before = float(tl[first - 1]["end"]) if first > 0 else None
        after = float(tl[last + 1]["start"]) if last + 1 < len(tl) else None
        lead = min(pad, (s - before) / 2) if before is not None else min(pad, s)
        tail = min(pad, (after - e) / 2) if after is not None else min(pad, dur - e)
        lead, tail = max(lead, 0.0), max(tail, 0.0)
        a = quietest(mono, sr, s - lead, reach, before if before is not None else 0.0, s)
        b = quietest(mono, sr, e + tail, reach, e, after if after is not None else dur)
        ia, ib = max(int(a * sr), at), min(int(b * sr), len(x))
        with wave.open(str(c["wav"]), "rb") as w:
            if w.getframerate() != sr:
                raise ValueError(f"{c['wav']} is {w.getframerate()} Hz, the take {sr} Hz")
            y = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, w.getnchannels()).mean(axis=1)
        y = trim_clip(y, sr).astype(np.float32)
        old, new = speech_rms(x[int(s * sr):int(e * sr)], sr), speech_rms(y, sr)
        if old > 0 and new > 0:
            y = y * (old / new)
        peak = float(np.abs(y).max()) if len(y) else 0.0
        if peak > 32000:
            y = y * (32000 / peak)
        gap_a, gap_b = max(lead, 0.04), max(tail, 0.04)
        piece = np.concatenate([np.zeros(int(gap_a * sr)), y, np.zeros(int(gap_b * sr))])
        piece = np.repeat(piece[:, None], ch, axis=1).astype(np.int16)
        chunks += [x[at:ia], piece]
        segs.append({"a": ia / sr, "b": ib / sr, "len": len(piece) / sr, "s": s, "e": e,
                     "clip_from": gap_a, "clip_len": len(y) / sr, "first": first, "last": last})
        at = ib
    chunks.append(x[at:])
    with wave.open(str(out), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(width); w.setframerate(sr)
        w.writeframes(np.concatenate(chunks).astype(np.int16).tobytes())

    def shift(t: float) -> float:
        """A time outside the re-voiced lines in the new take."""
        back = 0.0
        for g in segs:
            if t >= g["b"]:
                back += g["len"] - (g["b"] - g["a"])
            elif t > g["a"]:
                return round(g["a"] + back + (t - g["a"]) * g["len"] / max(g["b"] - g["a"], 1e-6), 3)
        return round(t + back, 3)

    def stretch(t: float, g: dict) -> float:
        """A time inside a re-voiced line, mapped onto its clip."""
        start = shift(g["a"]) + g["clip_from"]
        return round(start + (float(t) - g["s"]) * g["clip_len"] / max(g["e"] - g["s"], 1e-6), 3)

    lines = []
    for i, ln in enumerate(tl):
        g = next((g for g in segs if g["first"] <= i <= g["last"]), None)
        move = (lambda t, g=g: stretch(t, g)) if g else shift
        words = [{**wd, "start": move(wd["start"]), "end": move(wd["end"])} for wd in ln.get("words", [])]
        lines.append({**ln, "start": move(ln["start"]), "end": move(ln["end"]), **({"words": words} if words else {})})
    total = sum(len(c) for c in chunks) / sr
    return {**timeline, "lines": lines, "seconds": round(total, 3),
            "revoiced": [[g["first"] + 1, g["last"] + 1] for g in segs]}


# ---------- the splice ----------

def norm(text: str) -> str:
    return " ".join(re.findall(r"[\w']+", text.lower()))


def plan_splice(script: dict, takes: list[dict]) -> list[tuple[int, int]] | None:
    """For each script line: (take index, line index in that take) from a take with the same speaker and text whose
    line passed the check, preferring to stay in the take the previous line came from. None if a line has no source."""
    plan: list[tuple[int, int]] = []
    for i, ln in enumerate(script["lines"]):
        key = (ln["speaker"], norm(ln["text"]))
        options = []
        for t, take in enumerate(takes):
            for j, other in enumerate(take["script"]["lines"]):
                if (other["speaker"], norm(other["text"])) == key and not take["check"]["lines"][j]["verdict"].startswith("sounds like"):
                    options.append((t, j))
        if not options:
            return None
        prev = plan[-1] if plan else None
        best = next((o for o in options if prev and o == (prev[0], prev[1] + 1)), None)
        best = best or next((o for o in options if o[1] == i), None) or options[0]
        plan.append(best)
    return plan


def splice_take(script: dict, takes: list[dict], out_wav: Path, pad: float = 0.15) -> list[dict] | None:
    """Write out_wav from the takes ({"script", "timeline", "check", "wav"}); returns the pieces, or None when a line
    has no good source. Each piece runs from just before its first line to just after its last one (half the gap to
    the neighbouring line, at most `pad`), so the pauses between lines stay close to the original ones."""
    plan = plan_splice(script, takes)
    if plan is None:
        return None
    groups: list[list[tuple[int, int]]] = []
    for p in plan:
        if groups and groups[-1][-1][0] == p[0] and groups[-1][-1][1] + 1 == p[1]:
            groups[-1].append(p)
        else:
            groups.append([p])
    audio: dict[int, tuple[np.ndarray, int]] = {}
    pieces, chunks = [], []
    for g in groups:
        t = g[0][0]
        take = takes[t]
        if t not in audio:
            with wave.open(str(take["wav"]), "rb") as w:
                sr, ch = w.getframerate(), w.getnchannels()
                x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch)
            audio[t] = (x, sr)
        x, sr = audio[t]
        tl = take["timeline"]["lines"]
        first, last = g[0][1], g[-1][1]
        dur = len(x) / sr
        before = float(tl[first - 1]["end"]) if first > 0 else None
        after = float(tl[last + 1]["start"]) if last + 1 < len(tl) else None
        a = float(tl[first]["start"]) - (min(pad, (float(tl[first]["start"]) - before) / 2) if before is not None else pad)
        b = float(tl[last]["end"]) + (min(pad, (after - float(tl[last]["end"])) / 2) if after is not None else dur)
        a, b = max(0.0, a), min(dur, b)
        chunks.append(x[int(a * sr):int(b * sr)])
        pieces.append({"take": take.get("name", str(t)), "lines": [first + 1, last + 1], "from": round(a, 3), "to": round(b, 3)})
    rates = {audio[t][1] for t in audio}
    chans = {audio[t][0].shape[1] for t in audio}
    if len(rates) != 1 or len(chans) != 1:
        raise ValueError(f"takes differ in format (rates {rates}, channels {chans})")
    out = np.concatenate(chunks)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(chans.pop()); w.setsampwidth(2); w.setframerate(rates.pop())
        w.writeframes(out.astype(np.int16).tobytes())
    return pieces


def take_info(folder: Path, name: str, settings: dict | None = None) -> dict:
    res = check_folder(folder, settings) if not (folder / "voice-check.json").is_file() else json.loads((folder / "voice-check.json").read_text(encoding="utf-8"))
    return {"name": name, "folder": folder, "wav": folder / "voice.wav", "check": res,
            "script": json.loads((folder / "script.json").read_text(encoding="utf-8")),
            "timeline": json.loads((folder / "timeline.json").read_text(encoding="utf-8"))}


def main() -> None:
    p = argparse.ArgumentParser(description="Check a voice take; optionally rebuild it from other takes.")
    p.add_argument("folder", type=Path)
    p.add_argument("others", type=Path, nargs="*", help="other take folders (same day) to splice from")
    p.add_argument("--splice", action="store_true", help="write FOLDER/voice.wav from the good takes (old one kept as voice.bad.wav)")
    a = p.parse_args()
    res = check_folder(a.folder)
    print(summary(res))
    for r in res["lines"]:
        print(f"  {r['line']:2} {r['speaker']:8} {str(r['hz'] or '-'):>6} Hz  {r['verdict']}")
    if a.splice:
        others = [take_info(f, f.name) for f in a.others]
        for o in others:
            print(f"{o['name']}: {summary(o['check'])}")
        good = [o for o in others if o["check"]["ok"]]
        script = json.loads((a.folder / "script.json").read_text(encoding="utf-8"))
        bad = a.folder / "voice.bad.wav"
        if not bad.exists():
            (a.folder / "voice.wav").replace(bad)
        pieces = splice_take(script, good, a.folder / "voice.wav")
        if pieces is None:
            bad.replace(a.folder / "voice.wav")
            sys.exit("no good take has every line")
        print("spliced:", json.dumps(pieces))


if __name__ == "__main__":
    main()
