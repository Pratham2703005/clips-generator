"""The 2026-11-22 reel review fixes: the hook tracker and count-up only for counts, the step list, visual picks for series
reels. Nothing here renders or opens Chrome."""

from __future__ import annotations

import tomllib

from conftest import ROOT, load

vc = load("tools/visual-capture/capture.py")
cp = load("tools/composer/compose.py")


def test_tracker_only_for_application_counts():
    assert vc.TRACKER_HOOK.search("200 APPLICATIONS. 0 CALLS.")
    assert vc.TRACKER_HOOK.search("Maine 50 jobs pe apply kiya")
    # 2026-11-22: "10 MINUTE" made a 10-row tracker that scrolled into a blank white box
    assert not vc.TRACKER_HOOK.search("10 MINUTE RESUME FIX Ek resume, pachaas jobs. Reply zero.")


def test_series_cta_shows_no_developer_page():
    cfg = vc.load_config(vc.DEFAULT_CONFIG)
    script = {"track": "series", "lines": [{"text": "Hi"}, {"text": "Follow karke RESUME comment karo"}]}
    brief = {"platform": {"id": "make"}}
    assert vc.plan(script, brief, cfg) == []
    assert [v["key"] for v in vc.plan({**script, "track": "product_pitch"}, brief, cfg)] == ["make"]


def timeline(*texts):
    out, t = [], 0.0
    for text in texts:
        words = [{"word": w, "start": t + i * 0.3} for i, w in enumerate(text.split())]
        out.append({"text": text, "start": t, "end": t + 0.3 * len(words), "words": words})
        t += 0.3 * len(words) + 0.2
    return {"lines": out}


def test_steps_from_spoken_count_use_description_labels():
    tl = timeline("Teen step hain.", "Ek: skills dhoondo.", "Yahi galti hai. Do: unhe upar laao.", "Teen: summary likho.")
    caption = "Fix:\n1. JD ki 3 skills dhoondo\n2. Unhe upar laao\n3. Summary: role + skills\nJo nahi aata, mat likho."
    steps = cp.plan_steps({"caption": caption}, tl)
    assert [s[1] for s in steps] == ["JD ki 3 skills dhoondo", "Unhe upar laao", "Summary: role + skills"]
    # "Do:" lands on its own word, not at the start of its line
    do_line = tl["lines"][2]
    assert steps[1][0] == do_line["words"][3]["start"] > do_line["start"]


def test_steps_fall_back_to_spoken_words_and_need_a_run():
    tl = timeline("Ek: skills dhoondo.", "Do: upar laao. Phir dekho.")
    assert [s[1] for s in cp.plan_steps({}, tl)] == ["Skills dhoondo", "Upar laao"]
    assert cp.plan_steps({}, timeline("Do: upar laao.", "Teen: summary.")) == []  # doesn't start at 1
    assert cp.plan_steps({}, timeline("Ek resume, pachaas jobs.")) == []


def test_episode_steps_win_over_the_description():
    tl = timeline("Ek: job description mein skills dhoondo.", "Do: unhe upar laao.")
    caption = "1. Job description mein baar-baar aane wali 3 skills dhoondo\n2. Jo tumhare paas hain, unhe resume ke upar laao"
    assert [s[1] for s in cp.plan_steps({"caption": caption, "steps": ["JD ki 3 skills dhoondo", "Unhe upar laao"]}, tl)] \
        == ["JD ki 3 skills dhoondo", "Unhe upar laao"]


def test_series_steps_header(run_py, tmp_path):
    ep = tmp_path / "ep.txt"
    ep.write_text("title: T\ncast: arjun, riya\njobs: data-analyst-freshers, 0\nsteps: A | B c | D\nArjun: Ek: a. Do: b.\n", encoding="utf-8")
    parsed = run_py.parse_series(ep)
    assert parsed["steps"] == ["A", "B c", "D"] and "steps" not in parsed["dialogue"]


pc = load("tools/content-data-preparation/prepare_content.py")


def test_job_levels_and_acronyms():
    for title in ("Vlsi Engineer L2", "Technical Program Manager II", "Associate Manager, Finance", "Analyst Level 3"):
        assert pc.too_senior({"title": title}), title
    for title in ("Data Analyst", "Business Analyst Intern", "Associate Software Engineer", "Graduate Engineer Trainee"):
        assert not pc.too_senior({"title": title}), title
    assert pc.clean_title("Vlsi Engineer L2") == "VLSI Engineer L2"
    assert pc.clean_title("Power Bi Developer - Sql") == "Power BI Developer - SQL"


def test_free_spans():
    assert cp.free_spans(0, 10, [(2, 3), (8, 12)]) == [(0, 2), (3, 8)]
    assert cp.free_spans(0, 10, []) == [(0, 10)]


def test_hook_count_up_only_for_counts():
    cfg = cp.load_config(cp.DEFAULT_CONFIG)
    tl = timeline("Ek resume, pachaas jobs.")
    ass, _ = cp.make_overlay({"hook_card": "10 MINUTE RESUME FIX", "lines": [{"text": tl["lines"][0]["text"]}]}, tl, cfg)
    hook = [ln for ln in ass.splitlines() if ",hook," in ln]
    assert len(hook) == 1 and "10 MINUTE RESUME FIX" in hook[0]  # the whole card at once, no "1", "2", ...
    ass, _ = cp.make_overlay({"hook_card": "200 APPLICATIONS. 0 CALLS.", "lines": [{"text": tl["lines"][0]["text"]}]}, tl, cfg)
    assert len([ln for ln in ass.splitlines() if ",hook," in ln]) > 2


def test_series_steps_match_the_spoken_count():
    """A series "steps:" line is only used when the dialogue counts out the same number of steps ("Ek: ... Do: ...
    Teen: ..."); otherwise the on-screen list silently falls back (2026-11-23: the puzzle's third step was said without
    "Teen:")."""
    from pathlib import Path
    from conftest import ROOT
    import re
    run = load("run.py")
    for path in sorted((ROOT / "series").glob("*.txt")) + sorted((ROOT / "series" / "specials").glob("*.txt")):
        ep = run.parse_series(path)
        if not ep.get("steps"):
            continue
        lines = [re.sub(r"^\s*\w+(\s*\([^)]*\))?\s*:\s*", "", ln) for ln in ep["dialogue"].splitlines()]  # drop "Name (face):"
        said = [cp.STEP.search(ln) for ln in lines]
        nums = [cp.STEP_WORDS.get(m.group(1).lower()) or int(m.group(1)) for m in said if m]
        assert nums == list(range(1, len(ep["steps"]) + 1)), f"{path.name}: steps: has {len(ep['steps'])}, the dialogue counts {nums}"


def test_script_sfx_cues_replace_whoosh_and_shock(tmp_path):
    # 2026-12-05: "[sfx: scratch]" plays just before its line (instead of that turn's whoosh), "[sfx: rimshot]" right
    # after its line; a line with its own cue gets no shock sound.
    for name in ("whoosh", "shock", "scratch", "rimshot"):
        (tmp_path / f"{name}.mp3").write_bytes(b"x")
    cfg = {"audio": {"sfx_dir": ".", "music_dir": "no-music", "sfx": {n: f"{n}.mp3" for n in ("whoosh", "shock", "scratch", "rimshot")},
                     "at": {"scratch": "start", "rimshot": "end"}, "shock_gap": 0}}
    turns = [{"in": 0.0, "lines": [{"index": 0, "start": 0.0, "end": 2.0}]},
             {"in": 2.2, "lines": [{"index": 1, "start": 2.3, "end": 4.0, "expression": "shocked"}]},
             {"in": 4.2, "lines": [{"index": 2, "start": 4.3, "end": 6.0}]},
             {"in": 6.2, "lines": [{"index": 3, "start": 6.3, "end": 8.0, "expression": "shocked"}]}]
    script = {"lines": [{}, {"sfx": "scratch"}, {}, {"sfx": "rimshot"}]}
    got = sorted((f.stem, round(t, 2)) for f, t, _ in cp.sound_inputs(cfg, tmp_path, turns, [], 8.0, print, script))
    assert got == [("rimshot", 8.05), ("scratch", 2.15), ("whoosh", 4.2), ("whoosh", 6.2)]
    # no script: the old sounds
    old = sorted((f.stem, round(t, 2)) for f, t, _ in cp.sound_inputs(cfg, tmp_path, turns, [], 8.0, print))
    assert old == [("shock", 2.3), ("shock", 6.3), ("whoosh", 2.2), ("whoosh", 4.2), ("whoosh", 6.2)]


def test_opener_and_music_bed(tmp_path):
    # 2026-12-06: one pattern-break sound 0.6 s in, varying with the reel; the music bed loops (start -1).
    for name in ("open_a", "open_b"):
        (tmp_path / f"{name}.wav").write_bytes(b"x")
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "bed.wav").write_bytes(b"x")
    cfg = {"audio": {"sfx_dir": ".", "music_dir": "music", "openers": ["open_a.wav", "open_b.wav"], "opener_at": 0.6,
                     "opener_gain_db": -6, "music_gain_db": -13}}
    turns = [{"in": 0.0, "lines": []}]
    picked = set()
    for total in (20.0, 21.0, 25.3, 31.7):
        got = {f.stem: (t, g) for f, t, g in cp.sound_inputs(cfg, tmp_path, turns, [], total, print)}
        assert got["bed"] == (-1.0, -13)
        opener = [k for k in got if k.startswith("open_")]
        assert len(opener) == 1 and got[opener[0]] == (0.6, -6)
        picked.add(opener[0])
    assert picked == {"open_a", "open_b"}


def test_series_name_is_a_small_line_above_the_hook():
    # 2026-12-23: "BUNTY PART 15:" took a third of the big card, and means nothing to a new viewer in the Shorts feed
    cfg = tomllib.loads((ROOT / "tools/composer/config.toml").read_text(encoding="utf-8"))
    tl = {"lines": [{"index": 0, "speaker": "bunty", "text": "Hi", "start": 0.0, "end": 1.0, "words": [{"word": "Hi", "start": 0.0, "end": 1.0}]}]}
    script = {"hook_card": "BUNTY PART 15: CHHUTTI KAISE MAANGE?", "lines": [{"text": "Hi"}]}
    ass, _ = cp.make_overlay(script, tl, cfg)
    assert "{\\fs52}BUNTY PART 15\\N{\\fs104}CHHUTTI KAISE MAANGE?" in ass
    assert "topic,,0,0,0,,{\\fad(150,120)}CHHUTTI" in ass or "topic" not in ass.split("[Events]")[1]
    cfg["overlay"]["series_size"] = 0
    assert "BUNTY PART 15: CHHUTTI KAISE MAANGE?" in cp.make_overlay(script, tl, cfg)[0]
