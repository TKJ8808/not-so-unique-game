# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-244cab93ef4046b2ab1c
"""Synthesizes Elder Mind's own sound effects (rifle, reload, hit and kill cues, power-ups, scope,
countdown, match stings, menu and city ambience) as 16-bit mono WAV files in godot/assets/audio/sfx/.

Everything is made from noise and oscillators here (no samples), so the sounds are ours to ship.
Footsteps, impacts and interface clicks come from Kenney's CC0 packs (godot/assets/audio/kenney/).

    python tools/make_sfx.py
"""
from __future__ import annotations

import os
import wave

import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "godot", "assets", "audio", "sfx")
rng = np.random.default_rng(7)


# ------------------------------------------------------------------ building blocks
def t_axis(seconds: float) -> np.ndarray:
    return np.arange(int(SR * seconds)) / SR


def noise(seconds: float) -> np.ndarray:
    return rng.standard_normal(int(SR * seconds))


def spectral(x: np.ndarray, lo: float = 0.0, hi: float = SR / 2, slope: float = 0.0, pad: bool = True) -> np.ndarray:
    """Band-limit x in the frequency domain (soft edges). slope: dB per octave above lo (pink-ish tilt).
    pad=False filters circularly, which keeps a loop seamless."""
    n = len(x)
    m = n * 2 if pad else n
    spec = np.fft.rfft(x, m)
    f = np.fft.rfftfreq(m, 1 / SR)
    gain = np.ones_like(f)
    if lo > 0:
        gain *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    if hi < SR / 2:
        gain *= 1 / (1 + (f / hi) ** 4)
    if slope:
        gain *= (np.maximum(f, 20) / max(lo, 20)) ** (slope / 6.02)
    return np.fft.irfft(spec * gain, m)[:n]


def env(t: np.ndarray, attack: float, decay: float) -> np.ndarray:
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / decay)


def sweep(t: np.ndarray, f0: float, f1: float, shape: str = "sine", curve: float = 1.0) -> np.ndarray:
    k = (t / t[-1]) ** curve if len(t) > 1 else t
    f = f0 + (f1 - f0) * k
    ph = 2 * np.pi * np.cumsum(f) / SR
    if shape == "square":
        return np.sign(np.sin(ph)) * 0.6
    if shape == "saw":
        return 2 * ((ph / (2 * np.pi)) % 1) - 1
    if shape == "tri":
        return 2 * np.abs(2 * ((ph / (2 * np.pi)) % 1) - 1) - 1
    return np.sin(ph)


def tone(seconds: float, freq: float, shape: str = "sine") -> np.ndarray:
    t = t_axis(seconds)
    return sweep(t, freq, freq, shape)


def place(total: np.ndarray, part: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    j = min(len(total), i + len(part))
    total[i:j] += part[: j - i] * gain


def reverb(x: np.ndarray, room: float = 0.35, wet: float = 0.25, seconds: float = 0.6) -> np.ndarray:
    """A short room: a few early reflections and a noise tail shaped by the dry sound's energy."""
    out = np.concatenate([x, np.zeros(int(SR * seconds))])
    for d, g in [(0.011, 0.5), (0.023, 0.38), (0.037, 0.3), (0.053, 0.22), (0.071, 0.16)]:
        place(out, x, d * room / 0.35, g * wet)
    tail = spectral(noise(seconds), 300, 5000) * np.exp(-t_axis(seconds) / (seconds * room))
    ir = tail / (np.abs(tail).max() + 1e-9)
    conv = np.fft.irfft(np.fft.rfft(out, 2 * len(out)) * np.fft.rfft(ir, 2 * len(out)), 2 * len(out))[: len(out)]
    conv /= np.abs(conv).max() + 1e-9
    return out + conv * wet * np.abs(x).max() * 0.35


def finish(x: np.ndarray, peak_db: float = -1.0, fade: float = 0.01, drive: float = 0.0) -> np.ndarray:
    if drive:
        x = np.tanh(x * (1 + drive)) / np.tanh(1 + drive)
    x = x - np.mean(x)
    n = min(len(x), int(fade * SR))
    if n:
        x[-n:] *= np.linspace(1, 0, n)
    peak = np.abs(x).max() + 1e-9
    return x / peak * (10 ** (peak_db / 20))


def save(name: str, x: np.ndarray) -> None:
    os.makedirs(OUT, exist_ok=True)
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print(f"{name:16s} {len(x) / SR:5.2f} s")


# ------------------------------------------------------------------ the sounds
def rifle(variant: int) -> np.ndarray:
    """A 7.62 rifle shot: supersonic crack, muzzle blast, low thump, mechanical clack, room tail."""
    d = 0.9
    t = t_axis(d)
    out = np.zeros(len(t))
    crack = spectral(noise(0.012), 2500, 12000) * env(t_axis(0.012), 0.0003, 0.0025)
    blast = spectral(noise(0.25), 120, 3800 + 400 * variant, slope=-3) * env(t_axis(0.25), 0.001, 0.035 + 0.006 * variant)
    body = spectral(noise(0.5), 60, 900) * env(t_axis(0.5), 0.002, 0.09)
    thump = sweep(t_axis(0.18), 110 - 8 * variant, 42, curve=0.5) * env(t_axis(0.18), 0.001, 0.05)
    clack = spectral(noise(0.02), 1800, 7000) * env(t_axis(0.02), 0.0005, 0.004)
    place(out, crack, 0.0, 0.9)
    place(out, blast, 0.0005, 1.0)
    place(out, body, 0.001, 0.55)
    place(out, thump, 0.0, 1.1)
    place(out, clack, 0.045 + 0.004 * variant, 0.18)
    out = reverb(out, room=0.45, wet=0.35, seconds=0.7)
    return finish(out, -0.8, fade=0.08, drive=1.2)


def click(seconds=0.02, lo=1500, hi=8000, decay=0.003, ping=0.0, ping_f=2400.0) -> np.ndarray:
    t = t_axis(seconds)
    x = spectral(noise(seconds), lo, hi) * env(t, 0.0003, decay)
    if ping:
        x += np.sin(2 * np.pi * ping_f * t) * env(t, 0.0005, decay * 6) * ping
    return x


def reload_sound() -> np.ndarray:
    """1.35 s, the game's reload time: magazine release, magazine out, new magazine in, bolt racked."""
    out = np.zeros(int(SR * 1.4))
    place(out, click(0.03, 1800, 9000, 0.004, 0.4, 3100), 0.08, 0.7)                         # release button
    slide = spectral(noise(0.16), 400, 2500) * env(t_axis(0.16), 0.02, 0.05)
    place(out, slide, 0.18, 0.35)                                                             # mag sliding out
    place(out, click(0.05, 300, 3000, 0.012, 0.3, 900), 0.33, 0.6)                            # mag out
    place(out, spectral(noise(0.12), 300, 2000) * env(t_axis(0.12), 0.03, 0.04), 0.66, 0.3)   # new mag up
    place(out, click(0.06, 200, 4000, 0.01, 0.6, 1300), 0.8, 1.0)                              # mag in: clack
    place(out, click(0.04, 2000, 9000, 0.003), 0.8, 1.0)
    place(out, click(0.04, 1200, 8000, 0.005, 0.5, 2200), 1.08, 0.8)                          # bolt back
    place(out, click(0.05, 600, 7000, 0.006, 0.6, 1700), 1.2, 1.0)                            # bolt forward
    return finish(reverb(out, 0.2, 0.15, 0.3), -3, fade=0.05)


def hitmarker() -> np.ndarray:
    t = t_axis(0.09)
    x = np.sin(2 * np.pi * 3200 * t) * env(t, 0.0008, 0.018) + click(0.09, 4000, 12000, 0.002) * 0.6
    return finish(x, -4)


def kill() -> np.ndarray:
    out = np.zeros(int(SR * 0.5))
    for i, f in enumerate([880, 1320, 1760]):
        t = t_axis(0.22)
        n = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2 * t)) * env(t, 0.004, 0.07)
        place(out, n, i * 0.06, 0.8)
    place(out, sweep(t_axis(0.15), 160, 60) * env(t_axis(0.15), 0.002, 0.05), 0.0, 0.6)
    return finish(reverb(out, 0.3, 0.3, 0.4), -3)


def hurt() -> np.ndarray:
    t = t_axis(0.3)
    x = sweep(t, 140, 55, curve=0.6) * env(t, 0.002, 0.07)
    x += spectral(noise(0.3), 100, 1200) * env(t, 0.001, 0.04) * 0.7
    x += np.sin(2 * np.pi * 2800 * t) * env(t, 0.001, 0.05) * 0.12           # a thin ring: "you were hit"
    return finish(x, -3, drive=0.8)


def death() -> np.ndarray:
    """You were taken down: a falling, glitching synth tone (the machines win this one)."""
    d = 1.4
    t = t_axis(d)
    x = sweep(t, 420, 55, "saw", curve=0.7) * env(t, 0.01, 0.6)
    x = spectral(x, 40, 2500)
    gate = (np.sin(2 * np.pi * (8 + 30 * t) * t) > -0.3).astype(float)        # stutters faster as it falls
    x *= 0.6 + 0.4 * gate
    x += sweep(t, 80, 30) * env(t, 0.005, 0.35) * 0.8
    return finish(reverb(x, 0.6, 0.35, 0.8), -2, fade=0.2)


def powerup() -> np.ndarray:
    d = 0.6
    t = t_axis(d)
    x = sweep(t, 300, 1400, "tri", curve=1.6) * env(t, 0.01, 0.25)
    x *= 1 + 0.3 * np.sin(2 * np.pi * 18 * t)
    x += sweep(t, 600, 2800, curve=1.6) * env(t, 0.05, 0.2) * 0.3
    return finish(reverb(x, 0.4, 0.4, 0.5), -3)


def pickup() -> np.ndarray:
    out = np.zeros(int(SR * 0.35))
    for i, f in enumerate([660, 990]):
        t = t_axis(0.18)
        place(out, np.sin(2 * np.pi * f * t) * env(t, 0.002, 0.05), i * 0.07)
    return finish(out, -4)


def shield_hit() -> np.ndarray:
    t = t_axis(0.45)
    x = sum(np.sin(2 * np.pi * f * t) * env(t, 0.001, 0.12 / (k + 1)) for k, f in enumerate([1250, 1870, 2650, 3900]))
    x += spectral(noise(0.45), 3000, 12000) * env(t, 0.0005, 0.01) * 0.6
    return finish(reverb(x, 0.3, 0.3, 0.4), -4)


def scope(up: bool) -> np.ndarray:
    t = t_axis(0.16)
    x = spectral(noise(0.16), 600, 5000) * env(t, 0.04, 0.03) * 0.35
    x += sweep(t, 300 if up else 900, 900 if up else 300) * env(t, 0.02, 0.05) * 0.2
    place(x, click(0.02, 2000, 9000, 0.002, 0.3, 2600), 0.1 if up else 0.0, 0.8)
    return finish(x, -8)


def dry_fire() -> np.ndarray:
    return finish(click(0.05, 1500, 9000, 0.004, 0.4, 2000), -6)


def beep(freq: float, seconds: float) -> np.ndarray:
    t = t_axis(seconds)
    x = (np.sin(2 * np.pi * freq * t) * 0.7 + np.sign(np.sin(2 * np.pi * freq * t)) * 0.12) * env(t, 0.004, seconds * 0.4)
    return finish(x, -4, fade=0.02)


def go() -> np.ndarray:
    d = 0.7
    out = np.zeros(int(SR * d))
    for f in [440, 660, 880]:
        t = t_axis(d)
        place(out, spectral(sweep(t, f, f, "saw"), 50, 3000) * env(t, 0.005, 0.25), 0.0, 0.5)
    place(out, sweep(t_axis(0.3), 120, 40) * env(t_axis(0.3), 0.002, 0.1), 0.0, 1.0)
    return finish(reverb(out, 0.5, 0.35, 0.6), -2, fade=0.15)


def sting(notes: list[float], step: float, minor: bool) -> np.ndarray:
    d = step * len(notes) + 1.2
    out = np.zeros(int(SR * d))
    for i, f in enumerate(notes):
        t = t_axis(1.2)
        v = spectral(sweep(t, f, f, "saw") + sweep(t, f * 1.005, f * 1.005, "saw"), 60, 2400 if not minor else 1600)
        place(out, v * env(t, 0.01, 0.45), i * step, 0.5)
    return finish(reverb(out, 0.6, 0.45, 1.0), -3, fade=0.3)


def whoosh(seconds=0.3) -> np.ndarray:
    t = t_axis(seconds)
    x = noise(seconds)
    lo = spectral(x, 300, 1500)
    hi = spectral(x, 1500, 7000)
    k = np.sin(np.pi * t / seconds) ** 2
    return finish((lo * (1 - t / seconds) + hi * (t / seconds)) * k, -6)


def comms() -> np.ndarray:
    """An AI fighter speaks: two short radio chirps with a little static."""
    out = np.zeros(int(SR * 0.22))
    for i, f in enumerate([1900, 2500]):
        t = t_axis(0.05)
        place(out, np.sin(2 * np.pi * f * t) * env(t, 0.002, 0.015), i * 0.06)
    out += spectral(noise(0.22), 2000, 6000) * env(t_axis(0.22), 0.01, 0.06) * 0.15
    return finish(out, -8)


def land() -> np.ndarray:
    t = t_axis(0.2)
    return finish(spectral(noise(0.2), 60, 900) * env(t, 0.002, 0.04) + sweep(t, 90, 40) * env(t, 0.001, 0.05), -6)


def intro_boom() -> np.ndarray:
    d = 3.0
    t = t_axis(d)
    swell = spectral(noise(d), 200, 4000) * np.clip(t / 1.0, 0, 1) ** 3 * (t < 1.0)
    out = np.zeros(len(t))
    place(out, swell, 0.0, 0.25)
    hit_t = t_axis(2.0)
    boom = sweep(hit_t, 70, 28, curve=0.5) * env(hit_t, 0.003, 0.7)
    boom += spectral(noise(2.0), 30, 400) * env(hit_t, 0.002, 0.3) * 0.6
    place(out, boom, 1.0, 1.0)
    shimmer = sum(np.sin(2 * np.pi * f * hit_t) for f in [220, 330.5, 441.2]) * env(hit_t, 0.2, 0.8) * 0.12
    place(out, shimmer, 1.0, 1.0)
    return finish(reverb(out, 0.8, 0.4, 1.5), -1, fade=0.5)


def loop_drone(seconds: float = 24.0) -> np.ndarray:
    """Menu ambience: a dark pad that loops without a seam (every component repeats exactly)."""
    n = int(SR * seconds)
    t = np.arange(n) / SR
    out = np.zeros(n)

    def cyc(f):                                      # a frequency with a whole number of cycles in the loop
        return round(f * seconds) / seconds
    for f, g in [(55, 0.5), (82.5, 0.35), (110, 0.25), (164.8, 0.12), (220.5, 0.06)]:
        for det in (-0.25, 0.25):
            ff = cyc(f + det)
            lfo = 0.6 + 0.4 * np.sin(2 * np.pi * cyc(1 / 12 + f / 4000) * t + f)
            out += np.sin(2 * np.pi * ff * t) * g * lfo
    air = spectral(noise(seconds), 300, 2500, pad=False)
    air *= 0.5 + 0.5 * np.sin(2 * np.pi * (2 / seconds) * t)
    out += air / (np.abs(air).max() + 1e-9) * 0.08
    shimmer = np.sin(2 * np.pi * cyc(880) * t) * (np.sin(2 * np.pi * (3 / seconds) * t) ** 8) * 0.03
    return finish(out + shimmer, -6, fade=0.0)


def loop_city(seconds: float = 20.0) -> np.ndarray:
    """Abandoned city ambience: gusting wind and a far-off electrical hum, looping without a seam."""
    n = int(SR * seconds)
    t = np.arange(n) / SR
    wind = spectral(noise(seconds), 80, 900, pad=False)
    gust = 0.45 + 0.35 * np.sin(2 * np.pi * (3 / seconds) * t) + 0.2 * np.sin(2 * np.pi * (7 / seconds) * t + 1.3)
    out = wind / (np.abs(wind).max() + 1e-9) * gust
    whistle = spectral(noise(seconds), 1400, 2200, pad=False)
    out += whistle / (np.abs(whistle).max() + 1e-9) * 0.08 * np.clip(gust - 0.5, 0, 1)
    out += np.sin(2 * np.pi * 50 * t) * 0.03 + np.sin(2 * np.pi * 100 * t) * 0.015
    return finish(out, -10, fade=0.0)


def main() -> None:
    for v in range(3):
        save(f"rifle_{v + 1}", rifle(v))
    save("reload", reload_sound())
    save("dry_fire", dry_fire())
    save("hitmarker", hitmarker())
    save("kill", kill())
    save("hurt", hurt())
    save("death", death())
    save("powerup", powerup())
    save("pickup", pickup())
    save("shield_hit", shield_hit())
    save("scope_in", scope(True))
    save("scope_out", scope(False))
    save("beep", beep(880, 0.16))
    save("go", go())
    save("win", sting([523.3, 659.3, 784.0, 1046.5], 0.12, False))
    save("lose", sting([440.0, 392.0, 349.2, 261.6], 0.18, True))
    save("whoosh", whoosh())
    save("comms", comms())
    save("land", land())
    save("intro_boom", intro_boom())
    save("ambient_menu", loop_drone())
    save("ambient_city", loop_city())


if __name__ == "__main__":
    main()
