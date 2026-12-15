"""Words not in the script (2026-12-14: Gemini ad-libbed ~19 s of a scene after "Bas aise hi. Likh liya." in the
evening reel and ~3 s inside Bunty's line in the morning one; both passed the voice check and were posted), and cue
stamps that ran into the next speaker's turn (SELECTED sat on Bunty). No network, no TTS."""

from __future__ import annotations

import json
import shutil
import wave

import numpy as np
import pytest

from conftest import load

cm = load("tools/caption-maker/make_captions.py")
gv = load("tools/voice-generator/generate_voice.py")
cp = load("tools/composer/compose.py")


def heard(words, at=0.0, step=0.4):
    return [{"word": w, "start": round(at + i * step, 3), "end": round(at + i * step + 0.35, 3)} for i, w in enumerate(words)]


SCRIPT = "Bas aise hi. Likh liya. Ruko! Phir se.".split()


def test_clean_take_has_no_unscripted_run():
    assert cm.unscripted(SCRIPT, heard([w.strip(".!") for w in SCRIPT]), 3.0) == []


def test_ad_lib_after_a_line_is_found_and_cuttable():
    # the 14 Dec evening take: an invented scene between "Likh liya." and Riya's "Ruko! Phir se."
    said = heard(["Bas", "aise", "hi", "Likh", "liya"]) + heard("Accha what is this your koga soto rejected".split(), at=2.4) \
        + heard(["Ruko", "Phir", "se"], at=6.0)
    runs = cm.unscripted(SCRIPT, said, 7.5)
    assert len(runs) == 1
    r = runs[0]
    assert r["extra_words"] == 8 and r["before_word"] == 5
    assert r["cut"] == [said[4]["end"], 6.0]


def test_misheard_words_are_not_unscripted():
    # Whisper writing Hinglish its own way (same number of words) is a caption problem, not extra speech
    said = heard(["Bus", "a", "see", "Lick", "Leah", "Rukko", "fir", "say"])
    assert cm.unscripted(SCRIPT, said, 4.0) == []


def test_extra_words_inside_a_line_are_found():
    # the 14 Dec morning take: extra Hindi before "Ma'am, mujhe job ki bahut zaroorat hai!"
    script = "Hum aapko kyun hire karein? Ma'am, mujhe job ki bahut zaroorat hai!".split()
    said = heard("Hum aapko kyun hire karein".split()) + heard("use sab sach pata lag jayega phir woh kya karegi".split(), at=2.1) \
        + heard("Ma'am mujhe job ki bahut zaroorat hai".split(), at=6.2)
    runs = cm.unscripted(script, said, 9.5)
    assert len(runs) == 1 and runs[0]["extra_words"] == 10 and "cut" in runs[0]


def test_timeline_carries_unscripted():
    script = {"lines": [{"speaker": "m", "text": "Bas aise hi. Likh liya."}, {"speaker": "r", "text": "Ruko! Phir se."}]}
    tl, _ = cm.build_timeline(script, heard(["Bas", "aise", "hi", "Likh", "liya", "Ruko", "Phir", "se"]), 4.0)
    assert tl["unscripted"] == []


# ---------- generation: a reply far longer than its words is retried ----------

def pcm_of(*pieces, rate=24000):
    out = []
    for kind, secs in pieces:
        n = int(secs * rate)
        out.append((0.3 * np.sin(2 * np.pi * 150 * np.arange(n) / rate) * 32767).astype(np.int16) if kind == "tone"
                   else np.zeros(n, dtype=np.int16))
    return np.concatenate(out).tobytes()


def test_speech_seconds_cuts_pauses_like_finish_audio():
    v = {"max_gap": 0.12, "gap_threshold_db": -35}
    secs = gv.speech_seconds(pcm_of(("tone", 1.0), ("quiet", 3.0), ("tone", 1.0)), v)
    assert abs(secs - 2.12) < 0.05


def test_generate_retries_an_ad_libbed_reply(monkeypatch):
    long = pcm_of(("tone", 1.5), ("quiet", 0.3), ("tone", 18.0))  # 5 words, then ~18 s more
    short = pcm_of(("tone", 1.5), ("quiet", 0.3))
    replies = [long, short]
    monkeypatch.setattr(gv, "call_tts", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(gv.time, "sleep", lambda s: None)
    cfg = {"tts": {"attempts": 3, "timeout_seconds": 5, "min_words_per_second": 1.5, "max_words_per_second": 5.0,
                   "short_words": 6, "extra_speech_slack": 1.5},
           "voice": {"direction": "Read it.", "max_gap": 0.12, "gap_threshold_db": -35}}
    cast = {"m": {"label": "Malhotra", "voice": "Kore", "notes": ""}}
    trail, logs = [], []
    pcm, model = gv.generate({"lines": [{"speaker": "m", "text": "Bas aise hi. Likh liya."}]}, cast, cfg, "k",
                             ["gemini-2.5-flash-preview-tts"], logs.append, trail)
    assert pcm == short and not replies
    assert any("not in the script" in m for m in logs)
    assert trail[-1]["outcome"] == "used (attempt 2)"


# ---------- the voice check fails it, and the take's own voice is cut ----------

@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_check_fails_and_cut_fixes(tmp_path):
    vc = load("tools/voice-generator/voice_check.py")
    sr = 24000
    f = tmp_path / "t"
    f.mkdir()
    # line 1 (0-2 s), pause, 9.4 s of ad-lib, pause, line 2 (12-13 s)
    with wave.open(str(f / "voice.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm_of(("tone", 2.0), ("quiet", 0.3), ("tone", 9.4), ("quiet", 0.3), ("tone", 1.0)))
    (f / "script.json").write_text(json.dumps({"lines": [{"speaker": "m", "text": "Bas aise hi."}, {"speaker": "r", "text": "Ruko!"}]}))
    # Whisper's word times are a little off: the cut edges must land in the pauses anyway
    run = {"from": 2.4, "to": 11.6, "extra_words": 20, "before_word": 3, "heard": "accha what is this", "cut": [2.05, 12.05]}
    tl = {"match": 1.0, "seconds": 13.0, "unscripted": [run], "lines": [
        {"speaker": "m", "text": "Bas aise hi.", "start": 0.0, "end": 2.0, "words": [{"word": "Bas", "start": 0.0, "end": 2.0}]},
        {"speaker": "r", "text": "Ruko!", "start": 12.0, "end": 13.0, "words": [{"word": "Ruko!", "start": 12.0, "end": 13.0}]}]}
    (f / "timeline.json").write_text(json.dumps(tl))
    res = vc.check_folder(f, pitches_hz={})
    assert not res["ok"] and res["cuttable"] and "not in the script" in res["reasons"][0]
    removed = vc.cut_unscripted(f / "voice.wav", res["unscripted"], tmp_path / "cut.wav", keep=0.12)
    assert len(removed) == 1
    a, b = removed[0]
    assert 2.0 <= a <= 2.3 and 11.7 <= b <= 12.0, removed  # both edges in the pauses: no word clipped
    with wave.open(str(tmp_path / "cut.wav")) as w:
        assert abs(w.getnframes() / w.getframerate() - (13.0 - (b - a))) < 0.01
    shifted = vc.shift_timeline(tl, removed)
    assert shifted["unscripted"] == [] and shifted["lines"][0]["end"] == 2.0
    assert shifted["lines"][1]["start"] == round(12.0 - (b - a), 3)
    assert shifted["lines"][1]["words"][0]["start"] == shifted["lines"][1]["start"]
    assert shifted["seconds"] == round(13.0 - (b - a), 3)


def test_shift_timeline_moves_only_later_times():
    vc = load("tools/voice-generator/voice_check.py")
    tl = {"lines": [{"start": 1.0, "end": 2.0}, {"start": 5.0, "end": 6.0}, {"start": 9.0, "end": 9.5}]}
    out = vc.shift_timeline(tl, [[2.5, 4.5], [6.5, 7.5]])
    assert [(x["start"], x["end"]) for x in out["lines"]] == [(1.0, 2.0), (3.0, 4.0), (6.0, 6.5)]
    assert vc.shift_timeline({"lines": [{"start": 3.0, "end": 5.0}]}, [[2.5, 4.5]])["lines"][0] == {"start": 2.5, "end": 3.0}


def test_split_script_word_still_leaves_a_cuttable_run():
    # 14 Dec morning, as Whisper heard it: "Ma'am," written "Ma 'am," right after the extra words
    script = "Hum aapko kyun hire karein? Ma'am, mujhe job ki".split()
    said = heard("Hum aapko kyun hire karein".split()) + heard("Usse sab sach pata lag jayega phir woh kya kareegi".split(), at=2.4) \
        + heard(["Ma", "'am,", "mujhe", "job", "ki"], at=6.4)
    runs = cm.unscripted(script, said, 9.0)
    assert len(runs) == 1 and runs[0]["extra_words"] == 10 and runs[0]["before_word"] == 5
    assert runs[0]["cut"] == [said[4]["end"], 6.4]


def test_captions_from_timeline_needs_no_whisper(tmp_path, monkeypatch):
    import sys
    f = tmp_path / "t"
    f.mkdir()
    (f / "script.json").write_text(json.dumps({"lines": [{"speaker": "riya", "name": "Riya", "text": "Ruko! Phir se."}]}))
    tl, _ = cm.build_timeline(json.loads((f / "script.json").read_text()), heard(["Ruko", "Phir", "se"]), 2.0)
    (f / "timeline.json").write_text(json.dumps(tl))
    monkeypatch.setattr(cm, "load_model", lambda *a, **k: pytest.fail("Whisper was loaded"))
    monkeypatch.setattr(sys, "argv", ["make_captions.py", "--script", str(f / "script.json"), "--from-timeline"])
    cm.main()
    assert "Dialogue:" in (f / "captions.ass").read_text(encoding="utf-8")


# ---------- cue stamps leave before the next speaker ----------

LINES = [
    {"index": 0, "speaker": "malhotra", "start": 8.76, "end": 10.94},
    {"index": 1, "speaker": "riya", "start": 11.64, "end": 12.72},
    {"index": 2, "speaker": "malhotra", "start": 19.98, "end": 21.98},
    {"index": 3, "speaker": "bunty", "start": 21.98, "end": 24.82},
]


def test_stamp_leaves_before_the_next_speaker():
    # 14 Dec morning: SELECTED on "laga." (21.68) held 1.6 s, over Bunty's turn from 21.86
    at, until = cp.stamp_span(LINES[2], LINES, 21.68, 1.6, 1.0, 0.12)
    assert (round(at, 2), round(until, 2)) == (20.86, 21.86)
    at, until = cp.stamp_span(LINES[0], LINES, 10.56, 1.6, 1.0, 0.12)
    assert (round(at, 2), round(until, 2)) == (10.52, 11.52)


def test_stamp_on_the_last_line_keeps_its_hold():
    assert cp.stamp_span(LINES[3], LINES, 24.5, 1.6, 1.0, 0.12) == (24.5, 24.5 + 1.6)


# ---------- captions: the line-by-line Whisper pass (2026-12-15: whole-take passes 7% / 11%, held back) ----------

def test_pause_chunks_cut_at_pauses():
    sr = 16000
    tone = lambda s: 0.3 * np.sin(2 * np.pi * 200 * np.arange(int(s * sr)) / sr)
    audio = np.concatenate([tone(2.0), np.zeros(int(0.3 * sr)), tone(0.5), np.zeros(int(0.3 * sr)), tone(2.0),
                            np.zeros(int(0.05 * sr)), tone(2.0)]).astype(np.float32)
    cuts = cm.pause_chunks(audio, sr)
    # a cut in the first pause; none after the 0.5 s piece (too short) and none at the 0.05 s gap
    assert len(cuts) == 3 and 2.0 < cuts[1] < 2.3 and cuts[-1] == len(audio) / sr


def test_heard_in_chunks_moves_times_back(monkeypatch):
    sr = 16000
    monkeypatch.setattr(cm, "pause_chunks", lambda audio, sr=16000: [0.0, 2.0, 5.0])
    calls = []

    def fake(model, audio, prompt, language="en"):
        calls.append(len(audio) / sr)
        return [{"word": "w", "start": 0.5, "end": 0.9}]
    monkeypatch.setattr(cm, "heard_words", fake)
    got = cm.heard_in_chunks(None, np.zeros(5 * sr, dtype=np.float32), "hint")
    assert calls == [2.0, 3.0]
    assert [(w["start"], w["end"]) for w in got] == [(0.5, 0.9), (2.5, 2.9)]
