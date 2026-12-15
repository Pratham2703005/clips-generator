"""Makes the reels' music beds from maths: no samples, so no licence, no credit and no Content ID claim.

  python tools/composer/make_music.py     -> public/music/synth/{sneaky,lofi,lofi2}.wav, public/sfx/open_*.wav
                                           (2026-12-15: out of rotation, the beds are Mixkit jazz now: add_music.py)

The composer loops one of them far under the voice ([audio] music_dir / music_gain_db). 2026-12-06: the user found the
5 and 6 Dec reels "plain"; public/music was empty, so no reel ever had music.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SR = 48000
rng = np.random.default_rng(11)


def t(s: float) -> np.ndarray:
    return np.arange(int(s * SR)) / SR


def hz(n: float) -> float:
    return 440 * 2 ** ((n - 69) / 12)


def lowpass(x: np.ndarray, f: float) -> np.ndarray:
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (fr / f) ** 4), len(x))


def highpass(x: np.ndarray, f: float) -> np.ndarray:
    return x - lowpass(x, f)


def pluck(n: float, s: float, bright: float = 0.5) -> np.ndarray:
    """Karplus-Strong: a plucked string (pizzicato, guitar)."""
    p = max(2, int(SR / hz(n)))
    buf = list(lowpass(rng.uniform(-1, 1, p), 1500 + 6000 * bright))
    out = np.empty(int(s * SR))
    for i in range(len(out)):
        v = buf[i % p]
        out[i] = v
        buf[i % p] = 0.5 * (v + buf[(i + 1) % p]) * 0.996
    return out * np.minimum(1, t(s) / 0.002)


def keys(notes: list[int], s: float) -> np.ndarray:
    """Soft electric-piano chord with a slow wobble."""
    x = t(s)
    tone = sum(np.sin(2 * np.pi * hz(n) * x) + 0.18 * np.sin(4 * np.pi * hz(n) * x) * np.exp(-x * 6) for n in notes)
    return tone * np.exp(-x * 1.4) * (1 + 0.12 * np.sin(2 * np.pi * 4.5 * x)) * np.minimum(1, x / 0.01) / len(notes)


def kick(s: float = 0.3) -> np.ndarray:
    x = t(s)
    f = 45 + 110 * np.exp(-x * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x * 10)


def noise_hit(s: float, lo: float, fall: float) -> np.ndarray:
    return highpass(rng.standard_normal(int(s * SR)), lo) * np.exp(-t(s) * fall)


def snap() -> np.ndarray:
    return noise_hit(0.08, 1800, 70) + noise_hit(0.08, 900, 120) * 0.5


def hat() -> np.ndarray:
    return noise_hit(0.04, 7500, 110)


class Track:
    def __init__(self, bpm: float, bars: int):
        self.beat = 60 / bpm
        self.total = int(round(bars * 4 * self.beat * SR))
        self.out = np.zeros(self.total + 3 * SR)

    def put(self, beats: float, x: np.ndarray, g: float) -> None:
        i = int(beats * self.beat * SR)
        n = min(len(x), len(self.out) - i)
        self.out[i:i + n] += x[:n] * g

    def done(self) -> np.ndarray:
        o = self.out
        o[:len(o) - self.total] += o[self.total:]                       # tails wrap round: the loop has no seam
        return np.tanh(o[:self.total] * 1.2)


def sneaky() -> np.ndarray:
    """Tip-toe pizzicato in A minor, 112 bpm: the "someone is about to get caught" sound of comedy skits."""
    tr = Track(112, 8)
    bass = [45, 45, 41, 40, 45, 45, 43, 40]                          # A A F E, A A G E
    tune = [69, None, 72, 69, None, 76, 75, None, 69, None, 72, 69, None, 67, 68, None]
    for b in range(8):
        b0 = b * 4
        for k in (0, 2):
            tr.put(b0 + k, kick(), 0.8)
            tr.put(b0 + k + 0.5, pluck(bass[b], 0.3, 0.2), 0.55)
        for k in (1, 3):
            tr.put(b0 + k, snap(), 0.35)
            tr.put(b0 + k, pluck(bass[b] + 7, 0.25, 0.2), 0.4)
        for s, n in enumerate(tune):
            if n is not None and not (b % 4 == 3 and s > 9):
                tr.put(b0 + s / 4, pluck(n + (bass[b] - 45 if b % 4 == 2 else 0), 0.22, 0.25), 0.26)
    return lowpass(tr.done(), 3500)


LOFI_A = [[57, 60, 64, 67], [50, 57, 60, 65], [55, 59, 62, 65], [48, 55, 59, 64]]     # Am7 Dm7 G7 Cmaj7
LOFI_B = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]]     # Fmaj7 Em7 Dm7 Cmaj7


def lofi(chords: list[list[int]] = LOFI_A, bpm: float = 88) -> np.ndarray:
    """Lazy boom-bap with soft keys, swung (the ear's pick: 9/10, "stays out of the vocal range", 2026-12-06)."""
    tr = Track(bpm, 8)
    sw = 0.58                                                       # swing: the off-beat 8th comes late
    for b in range(8):
        b0 = b * 4
        ch = chords[b % 4]
        tr.put(b0, keys(ch, 4 * tr.beat), 0.5)
        tr.put(b0 + 2 + sw, keys(ch[1:], 1.2 * tr.beat), 0.25)
        for k in ((0, 1 + sw, 2.5) if b % 2 else (0, 2 + sw)):
            tr.put(b0 + k, kick(), 0.9)
        for k in (1, 3):
            tr.put(b0 + k, noise_hit(0.2, 1200, 18), 0.4)
        for h in range(4):
            tr.put(b0 + h, hat(), 0.18)
            tr.put(b0 + h + sw, hat(), 0.1)
        tr.put(b0, pluck(ch[0] - 12, 1.5 * tr.beat, 0.1), 0.6)
        tr.put(b0 + 2.5, pluck(ch[0] - 12, 0.9 * tr.beat, 0.1), 0.45)
    out = tr.done()
    return lowpass(out, 5500) + lowpass(rng.standard_normal(len(out)), 3000) * 0.006   # a little vinyl hiss


def bell(f: float, s: float, fall: float = 5.0) -> np.ndarray:
    """A small bright bell: inharmonic partials, the high ones die first."""
    x = t(s)
    parts = ((1, 1.0, 1), (2.76, 0.45, 2.2), (5.4, 0.25, 4), (8.9, 0.12, 6))
    return sum(g * np.sin(2 * np.pi * f * k * x) * np.exp(-x * fall * d) for k, g, d in parts) * np.minimum(1, x / 0.001)


def seq(*parts: tuple[float, np.ndarray, float]) -> np.ndarray:
    end = max(s + len(x) / SR for s, x, _ in parts)
    out = np.zeros(int(end * SR) + 1)
    for s, x, g in parts:
        i = int(s * SR)
        out[i:i + len(x)] += x * g
    return out


def openers() -> dict[str, np.ndarray]:
    """The pattern break ~0.6 s into a reel (2026-12-06, user: "0.5-1 s baad koi badiya sound effect, like coin sound,
    audience ka watching pattern toot jata hai"). Varied per reel so it never becomes wallpaper. A deep boom
    was dropped: phone speakers lose it (ear, 5/10)."""
    x = t(0.05)
    pop = np.sin(2 * np.pi * np.cumsum(300 + 900 * x / 0.05) / SR) * np.exp(-x * 60)
    swish = highpass(lowpass(rng.standard_normal(int(0.25 * SR)), 6000), 800) * np.sin(np.pi * np.clip(t(0.25) / 0.25, 0, 1)) ** 2
    return {
        "coin": seq((0, bell(1760, 0.08, 20), 0.8), (0.07, bell(2637, 0.6, 6), 1.0)),          # ti-ting
        "ding": bell(1568, 1.2, 3.5),                                                              # a clean "ding!"
        "kaching": seq((0, noise_hit(0.05, 2500, 90), 0.6), (0.03, bell(2093, 0.8, 5) + bell(2637, 0.8, 5), 0.6)),
        "pop": seq((0, pop, 1.0), (0.04, bell(1318, 0.3, 12), 0.35)),                              # bubble pop
        "swishding": seq((0, swish, 0.7), (0.2, bell(1975, 0.9, 4.5), 0.8)),                     # whoosh into a ding
    }


def save(path: Path, x: np.ndarray, rms_db: float = -16) -> None:
    x = highpass(x, 40)
    x = x / np.sqrt(np.mean(x ** 2)) * 10 ** (rms_db / 20)           # every bed at about the same loudness
    if np.abs(x).max() > 0.97:
        x = x / np.abs(x).max() * 0.97
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    music = ROOT / "public" / "music" / "synth"  # kept, not played: the composer only reads public/music itself
    for name, make in (("sneaky", sneaky), ("lofi", lofi), ("lofi2", lambda: lofi(LOFI_B, 84))):
        save(music / f"{name}.wav", make())
        print(f"wrote {music / name}.wav")
    for name, x in openers().items():
        x = x / np.abs(x).max() * 0.9
        path = ROOT / "public" / "sfx" / f"open_{name}.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        print(f"wrote {path}")
