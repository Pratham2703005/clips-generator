"""Voice check + repair (2026-11-27: the 27 Nov reel had Arjun's lines in Riya's voice and was posted anyway).

Synthetic takes: each line is a 1 s harmonic tone at its speaker's pitch (Arjun ~115 Hz, Riya ~255 Hz) with 0.3 s of
silence between lines, so a timeline is known exactly. Needs ffmpeg (the check decodes audio with it)."""

from __future__ import annotations

import json
import shutil
import wave

import numpy as np
import pytest

from conftest import load

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

SR = 48000
LINE, GAP = 1.0, 0.3
VOICES = {"arjun": {"label": "Arjun", "voice": "Algenib"}, "riya": {"label": "Riya", "voice": "Leda"}}
PITCH = {"Algenib": 113.5, "Leda": 258.0}
HZ = {"arjun": 115.0, "riya": 255.0}


@pytest.fixture
def vc():
    return load("tools/voice-generator/voice_check.py")


def tone(hz: float, seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 6))
    return (0.3 * x / np.abs(x).max() * 32767).astype(np.int16)


def make_take(folder, lines, spoken_by=None, match=0.95):
    """A take folder: script.json, voice.json, voice.wav, timeline.json. spoken_by[i] = whose voice line i really has."""
    folder.mkdir(parents=True, exist_ok=True)
    spoken_by = spoken_by or [ln[0] for ln in lines]
    audio, tl, t = [], [], 0.0
    for (spk, text), voice in zip(lines, spoken_by):
        audio += [tone(HZ[voice], LINE), np.zeros(int(GAP * SR), dtype=np.int16)]
        tl.append({"speaker": spk, "text": text, "start": round(t, 3), "end": round(t + LINE, 3)})
        t += LINE + GAP
    with wave.open(str(folder / "voice.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.concatenate(audio).tobytes())
    (folder / "script.json").write_text(json.dumps({"lines": [{"speaker": s, "text": x} for s, x in lines]}), encoding="utf-8")
    (folder / "voice.json").write_text(json.dumps({"voices": VOICES}), encoding="utf-8")
    (folder / "timeline.json").write_text(json.dumps({"match": match, "lines": tl}), encoding="utf-8")
    return folder


SCRIPT = [("riya", "Saath rejection ho gaye."), ("arjun", "Saath rejection ek jaise nahi hote."),
          ("riya", "Rejection toh rejection hai."), ("arjun", "Nahi, dikkat resume mein hai."),
          ("arjun", "Follow karke SABAR comment karo.")]


def test_good_take_passes(vc, tmp_path):
    res = vc.check_folder(make_take(tmp_path / "t", SCRIPT), pitches_hz=PITCH)
    assert res["ok"] and res["voice_tested"]
    assert [r["verdict"] for r in res["lines"]] == ["ok"] * 5
    assert json.loads((tmp_path / "t" / "voice-check.json").read_text())["ok"]


def test_arjun_in_riyas_voice_fails(vc, tmp_path):
    # the 27 Nov failure: Arjun's lines spoken by the female voice
    res = vc.check_folder(make_take(tmp_path / "t", SCRIPT, spoken_by=["riya", "riya", "riya", "riya", "arjun"]), pitches_hz=PITCH)
    assert not res["ok"]
    assert [r["verdict"] for r in res["lines"]][1] == "sounds like riya"
    assert "another cast voice" in res["reasons"][0]


def test_low_caption_match_fails(vc, tmp_path):
    res = vc.check_folder(make_take(tmp_path / "t", SCRIPT, match=0.62), pitches_hz=PITCH)
    assert not res["ok"] and "62%" in res["reasons"][0]


def test_one_short_wrong_line_is_tolerated(vc, tmp_path):
    # 1 wrong line of 12 short lines is under max_wrong_share (15% of the words)
    lines = SCRIPT * 2 + [("riya", "Haan."), ("arjun", "Bilkul.")]
    voices = [s for s, _ in lines]
    voices[-1] = "riya"
    res = vc.check_folder(make_take(tmp_path / "t", lines, spoken_by=voices), pitches_hz=PITCH)
    assert res["ok"] and res["lines"][-1]["verdict"] == "sounds like riya"


def test_voices_too_close_are_not_tested(vc, tmp_path):
    res = vc.check_folder(make_take(tmp_path / "t", SCRIPT, spoken_by=["riya"] * 5), pitches_hz={"Algenib": 250.0, "Leda": 258.0})
    assert res["ok"] and not res["voice_tested"]


def test_splice_takes_lines_from_good_takes(vc, tmp_path):
    youtube_lines = SCRIPT[:-1] + [("arjun", "Subscribe karo.")]
    trial_lines = [("riya", "Sixty rejections is data.")] + SCRIPT[1:]
    yt = make_take(tmp_path / "youtube", youtube_lines)
    tr = make_take(tmp_path / "trial", trial_lines)
    takes = [vc.take_info(yt, "youtube"), vc.take_info(tr, "trial")]
    for tk in takes:
        tk["check"] = vc.check_folder(tk["folder"], pitches_hz=PITCH)
    out = tmp_path / "voice.wav"
    pieces = vc.splice_take({"lines": [{"speaker": s, "text": x} for s, x in SCRIPT]}, takes, out)
    assert [(p["take"], p["lines"]) for p in pieces] == [("youtube", [1, 4]), ("trial", [5, 5])]
    with wave.open(str(out)) as w:
        seconds = w.getnframes() / w.getframerate()
    assert seconds == pytest.approx(4 * (LINE + GAP) - GAP + 0.15 + 0.15 + LINE + GAP, abs=0.02)


def test_splice_needs_every_line(vc, tmp_path):
    other = make_take(tmp_path / "o", SCRIPT[:-1] + [("arjun", "Subscribe karo.")])
    tk = vc.take_info(other, "o")
    tk["check"] = vc.check_folder(other, pitches_hz=PITCH)
    assert vc.splice_take({"lines": [{"speaker": s, "text": x} for s, x in SCRIPT]}, [tk], tmp_path / "v.wav") is None


def test_splice_skips_wrong_voice_lines(vc, tmp_path):
    a = make_take(tmp_path / "a", SCRIPT, spoken_by=["riya", "riya", "riya", "arjun", "arjun"])  # line 2 bad
    b = make_take(tmp_path / "b", SCRIPT)
    takes = [vc.take_info(a, "a"), vc.take_info(b, "b")]
    for tk in takes:
        tk["check"] = vc.check_folder(tk["folder"], pitches_hz=PITCH)
    plan = vc.plan_splice({"lines": [{"speaker": s, "text": x} for s, x in SCRIPT]}, takes)
    assert plan[1] == (1, 1)  # line 2 only from take b


# ---------- run.py: repair_takes ----------

@pytest.fixture
def day(tmp_path, vc, run_py, monkeypatch):
    """A day folder whose reel take is bad, plus good trial + youtube takes; captions/compose faked."""
    monkeypatch.setattr(vc, "voice_pitch", lambda: dict(PITCH))
    monkeypatch.setattr(run_py.voice_check_module(), "voice_pitch", lambda: dict(PITCH))  # run.py's own import
    folder = make_take(tmp_path / "2026-11-27", SCRIPT, spoken_by=["riya", "riya", "riya", "riya", "arjun"], match=0.62)
    (folder / "compose.json").write_text(json.dumps({"background": {"clip": "clip3.mp4", "offset": 1473.49}}), encoding="utf-8")
    make_take(folder / "variants" / "trial", [("riya", "Sixty rejections is data.")] + SCRIPT[1:])
    make_take(folder / "variants" / "youtube", SCRIPT[:-1] + [("arjun", "Subscribe karo.")])
    return folder


def fake_steps(monkeypatch, run_py, calls):
    def fake_run(step, args, env):
        calls.append((step, args))
        if step == "captions":  # the rebuilt voice has the same layout as a clean take: an exact timeline
            f = __import__("pathlib").Path(args[1]).parent
            lines = json.loads((f / "script.json").read_text())["lines"]
            tl = [{"speaker": l["speaker"], "text": l["text"], "start": round(i * (LINE + GAP), 3), "end": round(i * (LINE + GAP) + LINE, 3)}
                  for i, l in enumerate(lines)]
            (f / "timeline.json").write_text(json.dumps({"match": 0.93, "lines": tl}))
        if step == "compose":
            f = __import__("pathlib").Path(args[1])
            (f / "reel.mp4").write_bytes(b"new")
    monkeypatch.setattr(run_py, "run", fake_run)


def test_repair_rebuilds_the_reel_from_the_variants(run_py, day, monkeypatch):
    for f in (day, day / "variants" / "trial", day / "variants" / "youtube"):
        run_py.check_voice(f, f.name)
    calls = []
    fake_steps(monkeypatch, run_py, calls)
    assert run_py.repair_takes(day, ["trial", "youtube"], {}) is True
    res = json.loads((day / "voice-check.json").read_text())
    assert res["ok"] and [p["take"] for p in res["repaired_from"]] == ["youtube", "trial"]
    assert (day / "voice.bad.wav").is_file() and (day / "reel.mp4").read_bytes() == b"new"
    assert ("compose", ["--folder", str(day), "--background", "clip3.mp4@1473.49"]) in calls


def test_reel_held_back_when_no_good_take(run_py, day, monkeypatch):
    run_py.check_voice(day, "reel")
    calls = []
    fake_steps(monkeypatch, run_py, calls)
    assert run_py.repair_takes(day, [], {}) is False
    assert (day / "voice.wav").is_file() and not (day / "voice.bad.wav").exists()  # bad voice left as it was
    assert calls == []


def test_bad_variant_is_held_back(run_py, day, monkeypatch):
    # good reel, bad youtube take whose last line exists nowhere else: its reel is renamed so nothing posts it
    make_take(day, SCRIPT)
    yt = make_take(day / "variants" / "youtube", SCRIPT[:-1] + [("arjun", "Subscribe karo.")], match=0.22)
    (yt / "reel.mp4").write_bytes(b"old")
    for f in (day, yt):
        run_py.check_voice(f, f.name)
    fake_steps(monkeypatch, run_py, [])
    assert run_py.repair_takes(day, ["youtube"], {}) is True
    assert (yt / "reel.bad.mp4").is_file() and not (yt / "reel.mp4").exists()


def test_all_good_does_nothing(run_py, day, monkeypatch):
    make_take(day, SCRIPT)
    run_py.check_voice(day, "reel")
    calls = []
    fake_steps(monkeypatch, run_py, calls)
    assert run_py.repair_takes(day, [], {}) is True and calls == []


def test_report_line(day, vc):
    report = load("tools/report/report.py")
    vc.check_folder(day)
    line = report.voice_check_line(day)
    assert line["warn"] and "reel FAILED (not posted)" in line["line"]


def test_close_cast_voices_need_a_bigger_shift(vc):
    # 28 Nov: Arjun (Algenib 113.5 Hz) and Bunty (Sadachbia 168 Hz) are ~7 semitones apart; Arjun drifting up to
    # ~151 Hz in one take is not a swap. A real swap (Arjun at Bunty's pitch) still is.
    cast = {"arjun": 113.5, "bunty": 168.0}
    script = {"lines": [{"speaker": "arjun", "text": "Teen mahine mein ek seekh lete jawab teen line ka hai"},
                        {"speaker": "bunty", "text": "Toh sabse best kaunsi hai"}]}
    tl = {"match": 0.95}
    drift = vc.check_take(script, tl, [(151.0, 40), (130.0, 30)], cast)
    assert drift["ok"], drift["reasons"]
    swap = vc.check_take(script, tl, [(170.0, 40), (115.0, 30)], cast)
    assert not swap["ok"] and swap["lines"][0]["verdict"] == "sounds like bunty"


def test_whole_take_lower_is_judged_against_the_take(vc):
    # 9 Dec reel (measured): Verma (Charon 123 Hz) spoke at 94-129 Hz, Bunty (Sadachbia 168 Hz) at ~166 Hz, and two of
    # Bunty's lines at 130 and 111 Hz were called Verma's, holding back both takes (timbre: line 2 was 83-90% Bunty).
    cast = {"verma": 123.1, "bunty": 168.4}
    texts = [("verma", "Resume pe Advanced Excel likhna chahiye? Bunty ne likha hai. VLOOKUP lagao."),
             ("bunty", "Sir... woh... Ctrl C, Ctrl V chalega?"),
             ("verma", 'Pichhle hafte ek "expert" ne calculator khola tha.'),
             ("bunty", "Sir, main bhi?!"),
             ("verma", "Ek mauka. Jo sach mein aata hai, wahi bolo."),
             ("bunty", "Sum, average, if aata hai. Class ki attendance sheet banayi thi!"),
             ("verma", "...Ab sach hai."),
             ("bunty", "Toh VLOOKUP nahi poochoge?"),
             ("verma", "Poochunga. Kal tak seekh ke aana."),
             ("verma", "Toh jawab: wahi likho jo karke dikha sako. Advanced tab, jab sach mein ho.")]
    script = {"lines": [{"speaker": s, "text": t} for s, t in texts]}
    hz = [(129.0, 223), (129.6, 140), (95.2, 109), (164.9, 51), (93.6, 83), (111.1, 137), (93.6, 22), (166.7, 70),
          (121.2, 50), (105.6, 148)]
    res = vc.check_take(script, {"match": 0.987}, hz, cast)
    assert res["ok"], res["reasons"]
    assert res["lines"][1]["verdict"] == "ok" and "this take" in res["lines"][1]["note"]
    assert res["lines"][5]["verdict"] == "sounds like verma"  # 111 Hz is near Verma either way; one line is tolerated
    # the same take with Bunty's lines really in Verma's voice still fails
    swapped = [((h, v) if i not in (1, 3, 5, 7) else (97.0, v)) for i, (h, v) in enumerate(hz)]
    bad = vc.check_take(script, {"match": 0.987}, swapped, cast)
    assert not bad["ok"] and [r["verdict"] for r in bad["lines"]][1::2][:2] == ["sounds like verma", "sounds like verma"]


# ---------- re-voicing lines in the wrong voice (2026-12-17: Gemini swapped Verma and Riya in one request) ----------

def test_replace_lines_puts_a_clip_in_place(vc, tmp_path):
    # Arjun's line 2 came out in Riya's voice; a re-made Arjun line (longer, quieter, with quiet around it) goes in
    t = make_take(tmp_path / "t", SCRIPT, spoken_by=["riya", "riya", "riya", "arjun", "arjun"])
    assert not vc.check_folder(t, pitches_hz=PITCH)["ok"]
    clip = np.concatenate([np.zeros(int(0.2 * SR), dtype=np.int16), (tone(HZ["arjun"], 1.5) * 0.25).astype(np.int16),
                           np.zeros(int(0.2 * SR), dtype=np.int16)])
    with wave.open(str(tmp_path / "clip.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(clip.tobytes())
    tl = json.loads((t / "timeline.json").read_text())
    (t / "voice.wav").replace(t / "voice.swapped.wav")
    new = vc.replace_lines(t / "voice.swapped.wav", tl, [{"first": 1, "last": 1, "wav": tmp_path / "clip.wav"}], t / "voice.wav")
    with wave.open(str(t / "voice.wav")) as w:
        seconds = w.getnframes() / w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    assert new["seconds"] == pytest.approx(seconds, abs=0.002)
    ln = new["lines"][1]
    assert ln["end"] - ln["start"] == pytest.approx(1.5 + 0.06, abs=0.03)  # the clip, its quiet trimmed to 30 ms a side
    assert new["lines"][0] == tl["lines"][0]  # nothing before it moves
    delta = seconds - 5 * (LINE + GAP)  # make_take ends each line with its pause
    assert new["lines"][2]["start"] == pytest.approx(tl["lines"][2]["start"] + delta, abs=0.002)
    assert new["revoiced"] == [[2, 2]]
    # levelled to the speech it replaced, and the neighbouring lines are whole
    seg = x[int((ln["start"] + 0.1) * SR):int((ln["end"] - 0.1) * SR)]
    old = tone(HZ["riya"], LINE).astype(np.float32)
    assert np.sqrt((seg ** 2).mean()) == pytest.approx(np.sqrt((old ** 2).mean()), rel=0.1)
    for k in (0, 2):
        a, b = new["lines"][k]["start"], new["lines"][k]["end"]
        assert np.abs(x[int((a + 0.01) * SR):int((b - 0.01) * SR)]).min() < 32767 and \
            np.sqrt((x[int((a + 0.01) * SR):int((b - 0.01) * SR)] ** 2).mean()) > 1000
    (t / "timeline.json").write_text(json.dumps(new))
    res = vc.check_folder(t, pitches_hz=PITCH)
    assert res["lines"][1]["verdict"] == "ok" and res["lines"][1]["hz"] == pytest.approx(HZ["arjun"], rel=0.05)


def test_revoice_groups_keep_one_speakers_run_together():
    gv = load("tools/voice-generator/generate_voice.py")
    script = {"lines": [{"speaker": s, "text": "x"} for s in ["verma", "bunty", "verma", "riya", "riya", "verma", "bunty"]]}
    assert gv.revoice_groups(script, [3, 4, 5]) == [[3], [4, 5]]
    assert gv.revoice_groups(script, [5, 4, 7]) == [[4, 5], [7]]


def test_revoice_makes_lines_single_voice_and_splices_them(vc, tmp_path, monkeypatch):
    gv = load("tools/voice-generator/generate_voice.py")
    t = make_take(tmp_path / "t", SCRIPT, spoken_by=["riya", "riya", "riya", "riya", "arjun"])  # lines 2 and 4 swapped
    asked = []

    def fake_generate(script, cast, cfg, key, models, log, trail=None, solo=None):
        asked.append(([ln["text"] for ln in script["lines"]], list(cast)))
        t24 = np.arange(int(1.2 * 24000)) / 24000
        y = sum(np.sin(2 * np.pi * HZ["arjun"] * k * t24) / k for k in range(1, 6))
        return (0.3 * y / np.abs(y).max() * 32767).astype(np.int16).tobytes(), "gemini-test-tts"

    monkeypatch.setattr(gv, "generate", fake_generate)
    monkeypatch.setattr(gv, "resolve_models", lambda models, *a, **k: models)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    cfg = gv.load_config(gv.DEFAULT_CONFIG)
    cfg["tts"]["env_files"] = []
    gv.revoice(t / "script.json", [2, 4], cfg, gv.DEFAULT_CONFIG.parent, "ffmpeg", ["gemini-test-tts"], lambda m: None)
    assert asked == [([SCRIPT[1][1]], ["arjun"]), ([SCRIPT[3][1]], ["arjun"])]  # one voice per request: no swap possible
    meta = json.loads((t / "voice.json").read_text())
    assert meta["solo_lines"] == [2, 4] and [r["lines"] for r in meta["revoiced"]] == [[2], [4]]
    assert (t / "voice.swapped.wav").is_file() and (t / "timeline.swapped.json").is_file()
    res = vc.check_folder(t, pitches_hz=PITCH)
    assert res["ok"], res["reasons"]


def test_revoice_refuses_a_take_wrong_all_over(tmp_path, monkeypatch):
    gv = load("tools/voice-generator/generate_voice.py")
    t = make_take(tmp_path / "t", SCRIPT)
    monkeypatch.setattr(gv, "generate", lambda *a, **k: pytest.fail("no TTS call"))
    cfg = gv.load_config(gv.DEFAULT_CONFIG)
    cfg["tts"]["revoice_max_requests"] = 2
    with pytest.raises(SystemExit, match="more than"):
        gv.revoice(t / "script.json", [1, 2, 3], cfg, gv.DEFAULT_CONFIG.parent, "ffmpeg", [], lambda m: None)
    assert not (t / "voice.swapped.wav").exists()


def test_repair_revoices_a_swapped_reel(run_py, tmp_path, monkeypatch):
    # one take (fix mode makes no variants), lines 2 and 4 in the wrong voice, captions fine: re-voiced, not held back
    monkeypatch.setattr(run_py.voice_check_module(), "voice_pitch", lambda: dict(PITCH))
    day = make_take(tmp_path / "2026-12-17-am", SCRIPT, spoken_by=["riya", "riya", "riya", "riya", "arjun"])
    (day / "compose.json").write_text(json.dumps({"background": {"clip": "clip3.mp4", "offset": 2.0}}), encoding="utf-8")
    run_py.check_voice(day, "reel")
    calls = []
    fake_steps(monkeypatch, run_py, calls)
    inner = run_py.run

    def with_voice(step, args, env):
        if step == "voice":  # what --revoice leaves behind: the lines in their own voice, marked single-voice
            calls.append((step, args))
            make_take(day, SCRIPT)
            meta = json.loads((day / "voice.json").read_text())
            (day / "voice.json").write_text(json.dumps({**meta, "solo_lines": [2, 4]}))
            return
        inner(step, args, env)

    monkeypatch.setattr(run_py, "run", with_voice)
    assert run_py.repair_takes(day, [], {}) is True
    assert calls[0] == ("voice", ["--script", str(day / "script.json"), "--revoice", "2,4"])
    assert [c[0] for c in calls] == ["voice", "captions", "compose"] and "--from-timeline" in calls[1][1]
    res = json.loads((day / "voice-check.json").read_text())
    assert res["ok"] and res["revoiced"] == [2, 4]
    report = load("tools/report/report.py")
    assert "reel RE-VOICED lines 2, 4" in report.voice_check_line(day)["line"]


def test_no_revoice_when_the_captions_failed_too(run_py, tmp_path, monkeypatch):
    monkeypatch.setattr(run_py.voice_check_module(), "voice_pitch", lambda: dict(PITCH))
    day = make_take(tmp_path / "d", SCRIPT, spoken_by=["riya", "riya", "riya", "riya", "arjun"], match=0.5)
    (day / "compose.json").write_text(json.dumps({"background": {"clip": "c.mp4", "offset": 0}}), encoding="utf-8")
    run_py.check_voice(day, "reel")
    calls = []
    fake_steps(monkeypatch, run_py, calls)
    assert run_py.repair_takes(day, [], {}) is False and calls == []
