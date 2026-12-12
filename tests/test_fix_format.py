"""The fix format (modes/fix.toml, 2026-12-12): script cues, three-character casts, the voice in two-speaker parts."""

from __future__ import annotations

from pathlib import Path

from conftest import ROOT, load


def test_cues_and_description(run_py, tmp_path):
    chars = run_py.characters()
    p = tmp_path / "s.txt"
    p.write_text("hook: TEST\nMalhotra: Kitni salary? [stamp: kam salary]\nRiya: Ruko! Phir se. [rewind]\n"
                 "Malhotra: Achha. [ok: SELECTED]\nRiya: Bolo. [card: X milta hai]\n\n--- description\nCaption line\n", encoding="utf-8")
    lines = run_py.parse_script(p, chars)["lines"]
    assert [ln["text"] for ln in lines] == ["Kitni salary?", "Ruko! Phir se.", "Achha.", "Bolo."]
    assert lines[0]["stamp"] == "kam salary" and lines[1]["rewind"] and lines[2]["ok"] == "SELECTED" and lines[3]["card"] == "X milta hai"
    assert not run_py.is_series_format(p)  # a description alone doesn't make it an episode


def test_three_characters(run_py, tmp_path):
    p = tmp_path / "s.txt"
    p.write_text("Malhotra: A?\nBunty: B.\nRiya: C.\n--- description\nCap\n", encoding="utf-8")
    f = run_py.build_custom(p, {"left": "bunty", "right": "malhotra", "name": "t"}, "2026-12-12", folder=tmp_path / "out")
    import json
    s = json.loads((f / "script.json").read_text(encoding="utf-8"))
    assert {c["id"]: c["position"] for c in s["cast"]} == {"bunty": "left", "malhotra": "right", "riya": "left"}
    assert (f / "description.txt").read_text(encoding="utf-8").strip() == "Cap"


def test_two_speaker_parts():
    gv = load("tools/voice-generator/generate_voice.py")
    lines = [{"speaker": s} for s in ["m", "b", "m", "b", "r", "m", "r", "b", "r"]]
    parts = gv.two_speaker_parts(lines)
    assert all(len({x["speaker"] for x in p}) <= 2 for p in parts)
    assert sum(len(p) for p in parts) == len(lines)


def test_fix_mode_files_exist():
    for f in ("modes/fix.toml", "public/backgrounds/interview-room.png", "public/sfx/rewind.mp3", "public/sfx/wrong.mp3",
              "scripts/fix/salary.txt", "scripts/fix/about-yourself.txt", "scripts/fix/fake-job.txt"):
        assert (ROOT / f).is_file(), f


def test_two_speaker_parts_keeps_apart_pairs():
    gv = load("tools/voice-generator/generate_voice.py")
    lines = [{"speaker": s} for s in ["m", "b", "m", "r", "m", "r", "m", "b", "r"]]
    parts = gv.two_speaker_parts(lines, [["r", "m"]])
    assert [[x["speaker"] for x in p] for p in parts] == [["m", "b", "m"], ["r"], ["m"], ["r"], ["m", "b"], ["r"]]
    assert sum(len(p) for p in parts) == len(lines)


def test_single_voice_prompt_has_no_labels():
    gv = load("tools/voice-generator/generate_voice.py")
    cast = {"r": {"label": "Riya", "voice": "Leda", "notes": "Riya: bright."}}
    cfg = {"voice": {"direction": "Read it."}}
    prompt = gv.build_prompt({"lines": [{"speaker": "r", "text": "Main final year mein hoon."}]}, cast, cfg)
    assert prompt.endswith("\nMain final year mein hoon.") and "Riya: Main" not in prompt


def test_voice_check_trusts_single_voice_lines():
    vc = load("tools/voice-generator/voice_check.py")
    script = {"lines": [{"speaker": "m", "text": "Tell me about yourself."}, {"speaker": "r", "text": "Main final year mein hoon aur Excel aata hai."}]}
    timeline = {"match": 0.95}
    cast = {"m": 205.0, "r": 258.0}
    pitches = [(205.0, 50), (206.0, 50)]  # Riya's line near Malhotra's pitch
    assert not vc.check_take(script, timeline, pitches, cast)["ok"]
    assert vc.check_take(script, timeline, pitches, cast, solo_lines=[1, 2])["ok"]
