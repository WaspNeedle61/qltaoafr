#!/usr/bin/env python3
"""Synthesises every Golf GTI sound (mono, 44.1 kHz, Ogg Vorbis).

Run from the repo root: python tools/gen_sounds.py [name ...]  (needs numpy and ffmpeg/libvorbis; with names,
only those sounds are rendered).

Loops (engine_*, horn, skid, wind, gravel) are built cyclically (whole numbers of cycles,
FFT-shaped noise) so they repeat without a click. CarSounds.java plays engine_low at
pitch rpm/1500 and engine_high at pitch rpm/4000, so the loops are rendered at 1500 and
4000 rpm: a four-stroke four-cylinder fires at rpm/30 Hz (50 Hz and 133.3 Hz).
"""
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

SR = 44100
rng = np.random.default_rng(1987)
OUT = os.path.join("src", "main", "resources", "assets", "golfgti", "sounds")
TAU = 2 * np.pi


def tt(dur):
    return np.arange(int(round(dur * SR))) / SR


def fnoise(n, lo, hi, slope=0.0, seed_rng=None):
    """Cyclic noise band-limited to lo..hi Hz with spectrum ~ f^-slope (unit RMS)."""
    r = seed_rng or rng
    f = np.fft.rfftfreq(n, 1 / SR)
    spec = (r.normal(size=f.size) + 1j * r.normal(size=f.size))
    shape = np.where((f >= lo) & (f <= hi), (np.maximum(f, 20) / 1000.0) ** -slope, 0.0)
    # soft band edges
    shape *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    spec[0] = 0
    x = np.fft.irfft(spec * shape, n)
    return x / (np.sqrt((x ** 2).mean()) + 1e-12)


def lowpass(x, fc, order=2):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / (1 + (f / fc) ** (2 * order)), len(x))


def highpass(x, fc, order=2):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1 / (1 + (fc / np.maximum(f, 1e-3)) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def bandpass(x, lo, hi):
    return highpass(lowpass(x, hi), lo)


def env_fade(x, a=0.004, r=0.01):
    n = len(x)
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
    if nr:
        e[-nr:] *= np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
    return x * e


def ring(t, freqs, decays, amps):
    y = np.zeros_like(t)
    for f, d, a in zip(freqs, decays, amps):
        y += a * np.sin(TAU * f * t + rng.uniform(0, TAU)) * np.exp(-t * d)
    return y


def place(buf, sig, at):
    i = int(at * SR)
    m = min(len(sig), len(buf) - i)
    if m > 0:
        buf[i:i + m] += sig[:m]


def write(name, x, peak_db, loop=False):
    x = x - (x.mean() if loop else 0)
    x = x / (np.abs(x).max() + 1e-12) * 10 ** (peak_db / 20)
    path = os.path.join(OUT, name + ".ogg")
    with tempfile.TemporaryDirectory() as d:
        w = os.path.join(d, "a.wav")
        with wave.open(w, "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(SR)
            f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", w, "-ac", "1", "-ar", str(SR),
                        "-c:a", "libvorbis", "-q:a", "5", path], check=True)


# ---------------------------------------------------------------- engine

# Harmonic amplitudes by half-order k (k=2 is the firing frequency of a four-stroke four).
def engine_loop(rpm, cycles, bright, noise_level, peak):
    n = int(round(cycles / (rpm / 60.0) * SR))
    # exact: `cycles` engine cycles (2 revolutions each) fit in n samples
    base = cycles                       # half-order = `cycles` cycles per loop
    t = np.arange(n) / n
    ph = np.random.default_rng(7).uniform(0, TAU, 64)   # same phases in both loops
    x = np.zeros(n)
    for k in range(1, 41):
        if k % 2 == 0:
            a = 1.0 if k == 2 else 0.75 if k == 4 else 0.42 if k == 6 else 0.3
            a *= (2.0 / k) ** (0.9 - bright)
        else:
            a = 0.30 if k == 1 else 0.17 / (k ** 0.5)      # imperfect cylinder balance
        x += a * np.sin(TAU * k * base * t + ph[k])
    x *= 1 + 0.5 * np.cos(TAU * 2 * base * t + 0.4) * 0.15  # firing pulsation
    # cycle-to-cycle variation: slow cyclic amplitude wander, same on a per-cycle scale
    wander = lowpass(fnoise(n, 1, 400, 0), 1.5 * base / (n / SR) + 40)
    x *= 1 + 0.07 * wander / wander.std()
    # intake/exhaust noise pulsing at the firing rate
    nz = bandpass(fnoise(n, 100, 4500, 0.6), 150, 800 + 3000 * bright)
    nz *= 1 + 0.8 * np.cos(TAU * 2 * base * t + 1.1)
    rumble = lowpass(fnoise(n, 20, 120, 0), 90)
    x = x / x.std() + noise_level * nz + 0.25 * rumble
    return x, peak


# ---------------------------------------------------------------- one shots

def starter():
    t = tt(1.0)
    n = len(t)
    f = 55 + 85 * (1 - np.exp(-t * 6))                      # motor spins up
    ph = np.cumsum(f) / SR
    whir = sum(a * np.sin(TAU * h * ph) for h, a in ((1, 1), (2, .5), (5, .35), (9, .25)))
    whir *= 1 + 0.25 * np.sin(TAU * 12 * t)                 # compression strokes
    gear = np.sin(TAU * np.cumsum(5.5 * f) / SR) * 0.15
    mot = (whir + gear) * np.clip(1 - (t - 0.6) / 0.3, 0, 1) * np.clip(t / 0.05, 0, 1)
    mot += 0.2 * bandpass(fnoise(n, 200, 4000), 300, 3000) * np.clip(1 - (t - 0.6) / 0.3, 0, 1)
    # engine catches around 0.55 s and settles to idle (~850 rpm: 28 Hz firing)
    idle_f = 14 + 0 * t
    pe = np.cumsum(idle_f) / SR
    eng = sum(a * np.sin(TAU * k * pe) for k, a in ((1, .3), (2, 1), (4, .7), (6, .35), (8, .2)))
    eng *= 1 + 0.15 * lowpass(fnoise(n, 1, 200), 60)
    ec = np.clip((t - 0.55) / 0.2, 0, 1) ** 1.5
    eng = eng * ec
    return env_fade(mot * 0.7 + eng * 1.1, 0.01, 0.08)


def horn():
    # Seamless 1 s loop: 400 and 500 whole cycles.
    n = SR
    t = np.arange(n) / n
    x = np.zeros(n)
    for f0, a in ((400.0, 1.0), (500.0, 0.9)):
        w = np.sin(TAU * f0 * t)
        for h in range(2, 9):
            w += (1.0 / h ** 1.2) * np.sin(TAU * f0 * h * t + h)
        x += a * np.tanh(1.6 * w)
    return x


def click(dur, freqs, decays, body=0.0, bodyf=300, noise=0.4, nbw=(1500, 6000), nd=500):
    t = tt(dur)
    y = ring(t, freqs, decays, [1.0 / (i + 1) ** .3 for i in range(len(freqs))])
    y += noise * bandpass(fnoise(len(t), *nbw), *nbw) * np.exp(-t * nd)
    if body:
        y += body * np.sin(TAU * bodyf * t) * np.exp(-t * 120)
    return env_fade(y, 0.0004, 0.006)


def blinker_on():
    return click(0.047, [1800, 2700, 4100], [180, 220, 300], 0.4, 600, 0.5, (1500, 5000), 450)


def blinker_off():
    return click(0.047, [1200, 2000, 3100], [150, 200, 260], 0.7, 450, 0.5, (1000, 4000), 400)


def switch():
    return click(0.067, [2200, 3600], [220, 300], 0.0, 0, 0.5, (1800, 6000), 380)


def shift():
    t = tt(0.2)
    y = np.zeros_like(t)
    place(y, click(0.09, [900, 1500, 2600], [90, 110, 160], 1.5, 160, 0.6, (500, 3500), 200), 0.0)
    place(y, 0.7 * click(0.08, [700, 1900, 2800], [100, 140, 190], 1.0, 130, 0.5, (500, 3000), 250), 0.11)
    return env_fade(y, 0.0004, 0.01)


def door():
    t = tt(0.3)
    y = 1.4 * np.sin(TAU * 78 * t * (1 - 0.2 * t)) * np.exp(-t * 28)
    y += 0.5 * np.sin(TAU * 140 * t) * np.exp(-t * 40)
    y += 0.25 * lowpass(fnoise(len(t), 50, 2500), 1800) * np.exp(-t * 60)
    place(y, 0.45 * click(0.1, [1100, 2400], [70, 120], 0, 0, 0.5, (800, 4000), 200), 0.09)
    return env_fade(y, 0.0006, 0.04)


def air_brake():
    """A bus's air let off as it stops: a thump of the valve, then a long hiss that thins out, and a pneumatic door cylinder's cough."""
    n = int(1.5 * SR)
    t = np.arange(n) / SR
    hiss = bandpass(fnoise(n, 1500, 11000, 0.2), 1800, 10000) * (np.exp(-t * 3.2) * (1 - np.exp(-t * 90)))
    body = lowpass(fnoise(n, 100, 1200, 0.5), 700) * np.exp(-t * 6) * 0.5
    y = hiss + body
    y[:int(0.03 * SR)] += 0.8 * np.sin(TAU * 85 * t[:int(0.03 * SR)]) * np.exp(-t[:int(0.03 * SR)] * 90)
    cough = bandpass(fnoise(int(0.25 * SR), 500, 5000), 600, 4500) * np.exp(-tt(0.25) * 14)
    place(y, 0.7 * cough, 0.55)
    return env_fade(y, 0.001, 0.05)


def crash():
    t = tt(0.9)
    n = len(t)
    crunch = bandpass(fnoise(n, 100, 9000, 0.3), 150, 8000)
    crunch *= np.exp(-t * 7) * (1 + 0.8 * lowpass(fnoise(n, 20, 300), 200))
    crunch *= np.clip(t / 0.002, 0, 1)
    thud = np.sin(TAU * 55 * t) * np.exp(-t * 14) * 1.3
    metal = ring(t, [410, 690, 1130, 1790, 2610, 3470], [9, 11, 14, 18, 22, 26], [.5, .4, .35, .3, .2, .15])
    y = 1.4 * crunch + thud + 0.5 * metal
    for _ in range(40):                                    # glass tinkle
        at = 0.04 + rng.exponential(0.2)
        if at < 0.8:
            tg = tt(0.12)
            place(y, ring(tg, [rng.uniform(3500, 9000)], [rng.uniform(40, 90)], [rng.uniform(.04, .12)]), at)
    y = np.tanh(2.6 * y / np.abs(y).max())
    return env_fade(y, 0.0005, 0.12)


def skid():
    n = SR
    t = np.arange(n) / SR
    bed = bandpass(fnoise(n, 700, 3500, 0.2), 900, 3200)
    sq = np.zeros(n)
    for f0, a in ((1250, 1.0), (1870, .6), (2490, .3)):    # whole cycles in 1 s
        sq += a * np.sin(TAU * f0 * t + TAU * 3 * np.sin(TAU * 3 * t + f0) / f0 * 20)
    wob = 1 + 0.25 * np.sin(TAU * 7 * t) + 0.15 * np.sin(TAU * 13 * t + 1)
    return (0.6 * bed + 0.55 * sq) * wob


def stall():
    t = tt(0.8)
    n = len(t)
    y = np.zeros(n)
    at, gap, amp = 0.0, 0.034, 1.0
    while at < 0.72:
        tp = tt(0.12)
        f = 60 + 60 * amp
        p = sum(a * np.sin(TAU * f * h * tp + h) for h, a in ((1, 1), (2, .6), (3, .35), (4, .2)))
        p *= np.exp(-tp * (40 - 10 * amp)) * amp * (0.8 + 0.4 * rng.random())
        place(y, p, at)
        at += gap * (0.9 + 0.2 * rng.random())
        gap *= 1.28
        amp *= 0.93
    y += 0.1 * lowpass(fnoise(n, 20, 300), 200) * np.exp(-t * 3)
    place(y, 0.6 * click(0.1, [220, 540, 1400], [60, 90, 150], 1.2, 90, 0.3, (300, 2500), 150), 0.7 - 0.0)
    return env_fade(y, 0.01, 0.05)


def grind():
    t = tt(0.5)
    n = len(t)
    nz = bandpass(fnoise(n, 600, 5000, 0.2), 800, 4500)
    rat = np.clip(np.sin(TAU * 62 * t + 0.8 * np.sin(TAU * 5 * t)), 0, 1) ** 1.5   # teeth ratcheting
    env = np.clip(t / 0.01, 0, 1) * (1 - 0.3 * (t > 0.3)) * np.exp(-np.maximum(t - 0.2, 0) * 4)
    y = nz * (0.3 + rat) * env
    y += 0.35 * ring(t, [830, 1480, 2210, 3050], [6, 8, 10, 12], [1, .8, .6, .4]) * rat * env
    y += 0.5 * np.sin(TAU * 95 * t) * env * (0.5 + rat)
    place(y, 0.7 * click(0.1, [900, 1700], [60, 90], 1.0, 140, 0.5, (500, 3500), 150), 0.38)
    return env_fade(y, 0.005, 0.06)


def belt():
    t = tt(0.2)
    y = np.zeros_like(t)
    place(y, click(0.1, [2800, 4300, 5600], [110, 160, 220], 0.0, 0, 0.9, (1500, 7000), 350), 0.0)
    place(y, 0.8 * click(0.1, [1300, 2100], [70, 100], 0.9, 300, 0.4, (600, 3500), 250), 0.055)
    return env_fade(y, 0.0004, 0.03)


def scrape():
    t = tt(1.0)
    n = len(t)
    bed = bandpass(fnoise(n, 800, 7000, 0.5), 1000, 6500)
    grain = bandpass(fnoise(n, 20, 400), 20, 300)
    am = np.clip(0.55 + 0.55 * grain / grain.std() * 0.8, 0.05, 1.6)   # stick-slip
    tone = ring(t * 0 + t, [], [], []) if False else 0
    tone = (np.sin(TAU * 930 * t + 4 * np.sin(TAU * 4 * t)) + 0.6 * np.sin(TAU * 2140 * t + 3 * np.sin(TAU * 6 * t))) * 0.25
    y = (bed * am + tone * am + 0.3 * lowpass(fnoise(n, 60, 500), 400))
    return y * np.sin(np.pi * np.clip(t / 1.0, 0, 1)) ** 2


def burst():
    t = tt(0.7)
    n = len(t)
    bang = bandpass(fnoise(n, 100, 9000, 0.2), 120, 8000) * np.exp(-t * 55)
    boom = np.sin(TAU * 70 * t * (1 - 0.3 * t)) * np.exp(-t * 18) * 1.3
    hiss = highpass(fnoise(n, 2500, 14000, -0.3), 3000) * np.exp(-t * 5.5) * (0.35 + 0.15 * np.sin(TAU * 31 * t))
    flap = lowpass(fnoise(n, 20, 600), 400) * np.exp(-t * 9) * 0.3
    y = 1.5 * bang * np.clip(t / 0.0008, 0, 1) + boom + hiss + flap
    y = np.tanh(2.0 * y / np.abs(y).max())
    return env_fade(y, 0.0004, 0.08)


def wind():
    n = 2 * SR
    t = np.arange(n) / n
    air = bandpass(fnoise(n, 150, 9000, 0.9), 200, 8000)
    gust = 1 + 0.25 * np.sin(TAU * 2 * t) + 0.12 * np.sin(TAU * 5 * t + 1)
    road = lowpass(fnoise(n, 30, 500, 0.4), 350)
    return (air * gust + 0.55 * road)


def cabin():
    """Inside the car at speed: tyre roar through the floor and the boom of the body shell, nothing above 400 Hz."""
    n = 3 * SR
    own = np.random.default_rng(1987_2)                 # its own generator, so that it can be rendered alone
    t = np.arange(n) / n
    roar = lowpass(fnoise(n, 25, 420, 1.1, own), 240, order=3)
    boom = 0.9 * bandpass(fnoise(n, 30, 70, 0.0, own), 38, 55) + 0.6 * bandpass(fnoise(n, 70, 130, 0.0, own), 82, 104)
    swell = 1 + 0.15 * np.sin(TAU * 2 * t) + 0.1 * np.sin(TAU * 3 * t + 2)
    return roar * swell + boom


def gravel():
    n = 2 * SR
    bed = bandpass(fnoise(n, 400, 8000, 0.3), 500, 7000)
    grains = np.zeros(n)
    k = 900
    pos = rng.integers(0, n, k)
    amp = rng.exponential(1.0, k) ** 1.2
    grains[pos] = amp * rng.choice([-1, 1], k)
    grains = bandpass(grains, 1500, 9000)
    mod = 1 + 0.5 * lowpass(fnoise(n, 1, 60), 40)
    rumble = lowpass(fnoise(n, 40, 300), 250)
    y = 0.5 * bed * np.abs(mod) + grains / grains.std() * np.abs(mod) + 0.4 * rumble
    return np.tanh(0.7 * y / y.std())


def main(only=()):
    os.makedirs(OUT, exist_ok=True)
    for name, rpm, cyc, br, nl, pk in (("engine_low", 1500, 40, 0.0, 0.35, -2.0),
                                       ("engine_high", 4000, 80, 0.25, 0.55, -2.0)):
        x, pk = engine_loop(rpm, cyc, br, nl, pk)
        if not only or name in only:
            write(name, x, pk, loop=True)
        # The same engine heard through the bulkhead: the firing boom, with only a trace of the mechanical noise
        if not only or name + "_in" in only:
            write(name + "_in", lowpass(x, 520, order=2) + 0.07 * x, pk - 1.0, loop=True)
    # (generator, peak dBFS, loop)
    sounds = {
        "starter": (starter, -3, 0), "horn": (horn, -3, 1), "blinker_on": (blinker_on, -14, 0),
        "blinker_off": (blinker_off, -14, 0), "switch": (switch, -16, 0), "shift": (shift, -8, 0),
        "skid": (skid, -5, 1), "crash": (crash, -2.5, 0), "door": (door, -5, 0),
        "stall": (stall, -4, 0), "grind": (grind, -5, 0), "belt": (belt, -10, 0),
        "scrape": (scrape, -6, 0), "burst": (burst, -3, 0), "wind": (wind, -8, 1),
        "gravel": (gravel, -7, 1), "cabin": (cabin, -5, 1),
        "air_brake": (air_brake, -4, 0),
    }
    for name, (fn, pk, lp) in sounds.items():
        if not only or name in only:
            write(name, fn(), pk, loop=bool(lp))


if __name__ == "__main__":
    main(set(sys.argv[1:]))
