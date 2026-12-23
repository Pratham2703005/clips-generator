"""The planned daily scripts (scripts/daily/<date>-<slot>.txt, 2026-12-13): 2 reels a day in the fix format, each day
on its own set (public/backgrounds/sets, make_sets.py). The daily workflow reads '# cast:' and '# set:' from them."""

from __future__ import annotations

import re
from collections import Counter

from conftest import ROOT

DAILY = ROOT / "scripts" / "daily"
SETS = ROOT / "public" / "backgrounds" / "sets"


def head(text: str, key: str) -> str:
    m = re.search(rf"^# *{key}: *(.+)$", text, re.M)
    return m.group(1).strip() if m else ""


def test_each_script_parses_and_has_the_beats(run_py):
    chars = run_py.characters()
    files = sorted(DAILY.glob("*.txt"))
    assert files, "no planned scripts"
    for p in files:
        assert re.fullmatch(r"\d{4}-\d\d-\d\d-(am|pm)\.txt", p.name), p.name
        text = p.read_text(encoding="utf-8")
        parsed = run_py.parse_script(p, chars)
        assert not parsed.get("problems"), (p.name, parsed.get("problems"))
        words = sum(len(ln["text"].split()) for ln in parsed["lines"])
        assert 38 <= words <= 70, f"{p.name}: {words} words (20-28 s at 2.8 words/s)"
        assert len(parsed.get("hook_card", "").split()) <= 7, f"{p.name}: hook too long"
        assert text.count("[rewind]") == 1 and text.count("[card:") == 1, p.name
        assert "[stamp:" in text and "[ok:" in text, p.name
        for stamp in re.findall(r"\[(?:stamp|ok): ([^\]]+)\]", text):
            assert len(stamp) <= 16, f"{p.name}: stamp {stamp!r} is {len(stamp)} characters, 16 already wraps onto the captions"
        cast = head(text, "cast").split()
        assert len(cast) == 2 and all(run_py.find_char(c, chars) for c in cast), f"{p.name}: cast {cast}"
        assert (SETS / f"{head(text, 'set')}.png").is_file(), f"{p.name}: set {head(text, 'set')!r} not drawn"


def test_two_reels_a_day_share_a_set():
    by_day: dict[str, set[str]] = {}
    for p in DAILY.glob("*.txt"):
        by_day.setdefault(p.name[:10], set()).add(head(p.read_text(encoding="utf-8"), "set"))
    assert all(len(s) == 1 for s in by_day.values()), {d: s for d, s in by_day.items() if len(s) != 1}
    uses = Counter(next(iter(s)) for s in by_day.values())
    assert max(uses.values()) == 1, "a set comes back before every other set was used"


def test_rewritten_scripts_name_the_myth_and_the_value():
    """Scripts marked '# rewrite: v2' (2026-12-20, scripts/daily/WRITING.md) say what common belief Bunty acts out and
    what specific thing the viewer learns, and keep the on-screen card short enough for about 3 lines."""
    v2 = [p for p in sorted(DAILY.glob("*.txt")) if head(p.read_text(encoding="utf-8"), "rewrite") == "v2"]
    assert v2, "no rewritten scripts"
    for p in v2:
        text = p.read_text(encoding="utf-8")
        myth, value = head(text, "myth"), head(text, "value")
        assert len(myth.split()) >= 4 and len(value.split()) >= 6, f"{p.name}: '# myth:' and '# value:' lines"
        card = re.search(r"\[card: ([^\]]+)\]", text).group(1)
        assert len(card) <= 60, f"{p.name}: card is {len(card)} characters"
        hook = re.search(r"^hook: *(.+)$", text, re.M).group(1)
        assert re.match(r"BUNTY PART \d+: \S", hook), f"{p.name}: hook {hook!r}"
