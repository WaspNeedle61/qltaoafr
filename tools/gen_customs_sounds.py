#!/usr/bin/env python3
"""Synthesises the tuning-workshop ("customs") and tuning-part sounds (mono, 44.1 kHz, Ogg Vorbis).

Run from the repo root: python3 tools/gen_customs_sounds.py [name ...]  (numpy + ffmpeg/libvorbis; with names, only
those sounds are rendered). Reuses the helpers of gen_sounds.py.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_sounds as G
from gen_sounds import SR, TAU, tt, fnoise, lowpass, highpass, bandpass, env_fade, place, write

R = None  # per-sound generator, reseeded for each sound so that sounds render alone or together identically


def seed(name):
    global R
    R = np.random.default_rng(abs(hash_name(name)))
    G.rng = R                                   # ring() and fnoise() draw from gen_sounds.rng


def hash_name(s):
    return sum((i + 1) * ord(c) for i, c in enumerate(s)) * 7919 + 2024


def noise(n, lo, hi, slope=0.0):
    return bandpass(fnoise(n, lo, hi, slope, R), lo, hi)


def ringing(t, freqs, decays, amps):
    y = np.zeros_like(t)
    for f, d, a in zip(freqs, decays, amps):
        y += a * np.sin(TAU * f * t + R.uniform(0, TAU)) * np.exp(-t * d)
    return y


def cplace(buf, sig, at):
    """Place with wrap-around, for loops."""
    i = int(at * SR) % len(buf)
    idx = (np.arange(len(sig)) + i) % len(buf)
    np.add.at(buf, idx, sig)


def tick(dur=0.03, f=(2500, 4200), d=(160, 220), nbw=(1500, 7000), nd=300, noisea=0.4, body=0.0, bodyf=200, bd=120):
    t = tt(dur)
    y = ringing(t, f, d, [1.0 / (i + 1) ** 0.4 for i in range(len(f))])
    y += noisea * noise(len(t), *nbw) * np.exp(-t * nd)
    if body:
        y += body * np.sin(TAU * bodyf * t) * np.exp(-t * bd)
    return env_fade(y, 0.0003, 0.004)


def impact(dur=0.08, fmin=1500, fmax=4500, hard=1.0):
    """Metallic slat/steel hit with a random pitch."""
    f0 = R.uniform(fmin, fmax)
    t = tt(dur)
    y = ringing(t, [f0, f0 * 1.58, f0 * 2.31], [90, 130, 190], [1, 0.6, 0.35])
    y += 0.6 * noise(len(t), 800, 8000) * np.exp(-t * 400)
    return env_fade(y, 0.0002, 0.004) * hard


def hiss(n, lo, hi, slope=0.0):
    return noise(n, lo, hi, slope)


def smooth_env(n, knots):
    """Piecewise-linear envelope through (time_s, level) knots, then smoothed."""
    ts, ls = zip(*knots)
    e = np.interp(np.arange(n) / SR, ts, ls)
    k = int(0.012 * SR)
    return np.convolve(e, np.hanning(2 * k + 1) / np.hanning(2 * k + 1).sum(), mode="same")


def phase_of(freq):
    return TAU * np.cumsum(freq) / SR


def harmonic(freq, n_h=10, slope=1.0, drive=0.0):
    ph = phase_of(freq)
    y = sum(np.sin(h * ph + h * 1.3) / h ** slope for h in range(1, n_h + 1))
    return np.tanh(drive * y) if drive else y


def rattle_train(n, times, fmin, fmax, amp_fn=None):
    buf = np.zeros(n)
    for i, at in enumerate(times):
        a = R.uniform(0.4, 1.0) * (amp_fn(at) if amp_fn else 1)
        place(buf, impact(0.07, fmin, fmax, a), at)
    return buf


def fade(x, a=0.004, r=0.02):
    return env_fade(x, a, r)


# ------------------------------------------------------------------ UI / workshop

def customs_open():
    n = int(1.7 * SR)
    t = np.arange(n) / SR
    # Shutter: slats clatter at a steady rate, motor drone, rail rumble
    times = np.cumsum(R.normal(0.034, 0.004, 40)) + 0.03
    times = times[times < 1.15]
    slats = rattle_train(n, times, 1200, 3800, lambda at: 0.7 + 0.3 * np.sin(at * 11))
    gate = smooth_env(n, [(0, 0), (0.05, 1), (1.05, 1), (1.2, 0.0), (1.7, 0)])
    rumble = lowpass(noise(n, 60, 700, 0.3), 600) * gate * (1 + 0.5 * np.sin(TAU * 29 * t))
    motor = np.sin(TAU * 118 * t + 2 * np.sin(TAU * 3 * t)) * gate * 0.25
    scrape = highpass(noise(n, 2000, 9000), 2000) * gate * 0.18
    x = slats + 0.55 * rumble + motor + scrape
    # final top-stop clunk
    place(x, 0.9 * tick(0.12, (160, 420, 1900), (45, 60, 120), (300, 3000), 100, 0.5, 0.8, 90, 50), 1.12)
    # shop door-bell: two bell partials sets
    bt = tt(0.5)
    ding = ringing(bt, [2637, 2637 * 2.76, 2637 * 5.4, 3520], [5.5, 9, 18, 7], [1, 0.35, 0.12, 0.5])
    place(x, 0.8 * env_fade(ding, 0.0005, 0.05), 1.2)
    ding2 = ringing(bt, [3135, 3135 * 2.76], [7, 12], [0.7, 0.2])
    place(x, 0.5 * env_fade(ding2, 0.0005, 0.05), 1.3)
    return fade(x, 0.01, 0.1)


def customs_close():
    n = int(1.05 * SR)
    t = np.arange(n) / SR
    times = np.cumsum(R.normal(0.028, 0.003, 40)) + 0.02
    times = times[times < 0.66]
    slats = rattle_train(n, times, 1000, 3400, lambda at: 0.6 + 0.6 * at)
    gate = smooth_env(n, [(0, 0), (0.04, 1), (0.64, 1), (0.74, 0), (1.05, 0)])
    rumble = lowpass(noise(n, 60, 700, 0.3), 600) * gate * (1 + 0.5 * np.sin(TAU * 31 * t))
    x = slats + 0.5 * rumble
    tt_ = tt(0.35)
    thud = 1.6 * np.sin(TAU * (62 + 40 * np.exp(-tt_ * 30)) * tt_) * np.exp(-tt_ * 11)
    thud += 0.7 * ringing(tt_, [120, 190, 410], [20, 30, 45], [1, 0.6, 0.4])
    thud += 0.8 * noise(len(tt_), 200, 3500) * np.exp(-tt_ * 40)
    place(x, thud, 0.67)
    place(x, 0.5 * tick(0.1, (2300, 3300), (90, 140), (1000, 6000), 100, 0.6), 0.72)   # latch rattle
    return fade(x, 0.01, 0.08)


def customs_nav():
    return 0.9 * tick(0.06, (1900, 2850), (110, 180), (2000, 6000), 400, 0.15)


def customs_select():
    x = tick(0.15, (1250, 2100), (60, 100), (800, 4500), 150, 0.4, body=1.0, bodyf=170, bd=55)
    place(x, 0.5 * tick(0.05, (2600, 3900), (140, 220), (2000, 7000), 300, 0.3), 0.035)
    return x


def customs_back():
    return tick(0.15, (700, 1250), (55, 90), (400, 2500), 120, 0.25, body=0.9, bodyf=130, bd=50)


def customs_buy():
    n = int(0.95 * SR)
    x = np.zeros(n)
    t = tt(0.16)
    ka = np.sin(TAU * (95 + 70 * np.exp(-t * 40)) * t) * np.exp(-t * 28) * 1.3
    ka += ringing(t, [310, 780, 1650], [40, 60, 90], [0.7, 0.5, 0.35])
    ka += 0.8 * noise(len(t), 600, 6000) * np.exp(-t * 90)
    place(x, env_fade(ka, 0.0004, 0.01), 0.0)
    place(x, 0.5 * tick(0.04, (1800, 3400), (200, 300), (1500, 7000), 400), 0.075)   # drawer latch
    bt = tt(0.8)
    ching = ringing(bt, [2349, 2349 * 2.76, 2349 * 5.4, 3136, 4698], [4.5, 7, 15, 6, 9], [1, 0.4, 0.15, 0.55, 0.3])
    place(x, 0.9 * env_fade(ching, 0.0005, 0.08), 0.13)
    for at, f in ((0.30, 5200), (0.36, 6100), (0.43, 4700), (0.50, 5600)):
        ct = tt(0.12)
        coin = ringing(ct, [f, f * 1.51], [35, 55], [1, 0.5]) + 0.2 * noise(len(ct), 3000, 9000) * np.exp(-ct * 200)
        place(x, 0.28 * env_fade(coin, 0.0003, 0.02), at + R.uniform(-0.01, 0.01))
    return fade(x, 0.001, 0.05)


def customs_deny():
    n = int(0.32 * SR)
    x = np.zeros(n)
    for at in (0.0, 0.15):
        t = tt(0.13)
        w = harmonic(np.full(len(t), 118.0) * (1 - 0.06 * t / 0.13), 6, 1.2, 1.4)
        w = lowpass(w, 900, 2) + 0.4 * np.sin(TAU * 59 * t)
        e = np.minimum(1, t / 0.008) * np.exp(-t * 14)
        place(x, env_fade(w * e, 0.003, 0.02), at)
    return fade(x, 0.002, 0.03)


def customs_spray():
    n = int(1.45 * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    # shake: ball rattles inside the can
    for at in np.cumsum(R.uniform(0.018, 0.045, 14)) + 0.02:
        if at < 0.42:
            ct = tt(0.04)
            hit = ringing(ct, [R.uniform(2800, 4200), R.uniform(5000, 7000)], [160, 260], [1, 0.5])
            hit += 0.5 * noise(len(ct), 2000, 9000) * np.exp(-ct * 400)
            place(x, R.uniform(0.35, 0.8) * env_fade(hit, 0.0003, 0.008), at)
    # passes: uneven hiss with sputter
    e = smooth_env(n, [(0, 0), (0.5, 0), (0.55, 0.8), (0.75, 1), (0.9, 0.55), (0.98, 0.1), (1.04, 0.85),
                       (1.22, 1), (1.35, 0.3), (1.45, 0)])
    sput = 1 + 0.25 * lowpass(fnoise(n, 3, 40, 0, R), 30)
    air = hiss(n, 2500, 14000) * 0.8 + hiss(n, 900, 3000) * 0.5
    nozzle = np.sin(TAU * (7600 + 300 * np.sin(TAU * 1.3 * t)) * t) * 0.03
    pass_pan = 1 + 0.2 * np.sin(TAU * 2.2 * t)
    x += (air + nozzle * 8) * e * sput * pass_pan
    place(x, 0.5 * tick(0.04, (2400, 3500), (150, 250), (1500, 6000), 300), 0.47)      # nozzle press click
    return fade(x, 0.003, 0.08)


def customs_wrench():
    n = int(1.25 * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    bursts = [(0.02, 0.36), (0.44, 0.68), (0.78, 0.99)]
    for a, b in bursts:
        dur = b - a
        rate = R.uniform(38, 46)
        times = np.arange(0, dur, 1 / rate) + R.normal(0, 0.0008, int(dur * rate) + 1)[:len(np.arange(0, dur, 1 / rate))]
        for k, at in enumerate(times):
            amp = (0.8 + 0.2 * (k % 2)) * (1.0 if k else 1.3)
            h = 0.7 * tick(0.045, (R.uniform(1500, 1700), R.uniform(3100, 3500), 5200), (120, 180, 250),
                           (1000, 7000), 350, 0.7, body=0.6, bodyf=420, bd=140)
            place(x, h * amp, a + max(at, 0))
        gate = smooth_env(n, [(0, 0), (a - 0.001, 0), (a + 0.01, 1), (b - 0.02, 0.8), (b + 0.03, 0), (n / SR, 0)])
        motor = harmonic(np.full(n, 330.0) * (1 + 0.02 * np.sin(TAU * rate * t)), 5, 1.0, 1.0)
        x += 0.22 * motor * gate + 0.3 * noise(n, 300, 2500) * gate * (1 + 0.5 * np.sin(TAU * rate * t))
    air = hiss(n, 3000, 12000) * smooth_env(n, [(0, 0), (0.02, 0.5), (0.36, 0.4), (0.4, 0.35), (0.7, 0.3),
                                               (0.8, 0.3), (1.0, 0.35), (1.1, 0.12), (1.25, 0)])
    x += 0.35 * air
    return fade(x, 0.003, 0.06)


def customs_ratchet():
    n = int(0.95 * SR)
    x = np.zeros(n)
    at, gap = 0.02, 0.026
    k = 0
    while at < 0.7:
        pitch = 1.0 + 0.05 * R.normal()
        c = tick(0.04, (2900 * pitch, 4400 * pitch, 6300), (170, 230, 320), (2500, 9000), 450, 0.4,
                 body=0.35, bodyf=900, bd=200)
        place(x, c * (0.55 + 0.35 * (k % 2) + R.uniform(0, 0.1)), at)
        gap *= 1.0 + (0.025 if at < 0.45 else 0.13)
        at += gap
        k += 1
    # final tighten: groaning creak with a hard stop
    ct = tt(0.22)
    f = 520 + 260 * (ct / 0.22) ** 0.7 + 25 * lowpass(fnoise(len(ct), 5, 60, 0, R), 40)
    creak = harmonic(f, 6, 1.0, 0.9) * np.minimum(1, ct / 0.03) * np.exp(-((ct - 0.11) / 0.1) ** 2 * 1.5)
    creak *= 1 + 0.5 * np.sin(TAU * 38 * ct)
    place(x, 0.28 * creak + 0.15 * noise(len(ct), 1500, 5000) * np.abs(creak) / (np.abs(creak).max() + 1e-9), at + 0.02)
    place(x, 0.9 * tick(0.1, (180, 2200, 3600), (60, 140, 220), (500, 5000), 120, 0.4, 0.6, 160, 60), at + 0.25)
    return fade(x, 0.002, 0.08)


def customs_weld():
    n = int(1.25 * SR)
    t = np.arange(n) / SR
    arc_gate = smooth_env(n, [(0, 0), (0.03, 1), (0.28, 0.7), (0.34, 1), (0.9, 0.9), (1.0, 0.35), (1.1, 0.1), (1.25, 0)])
    jitter = np.clip(1 + 0.6 * lowpass(fnoise(n, 5, 60, 0, R), 40), 0.2, 2) * arc_gate
    # crackle: dense random impulses of random strength
    imp = np.zeros(n)
    k = 1300
    pos = R.integers(0, n, k)
    imp[pos] = R.exponential(1.0, k) ** 1.5 * R.choice([-1, 1], k)
    crack = bandpass(imp, 1500, 9000)
    crack /= crack.std() + 1e-9
    buzz = harmonic(np.full(n, 100.0) * (1 + 0.003 * np.sin(TAU * 7 * t)), 24, 0.6, 1.2)
    buzz = bandpass(buzz, 150, 5000)
    buzz /= buzz.std() + 1e-9
    hissy = hiss(n, 3000, 12000)
    x = np.tanh(0.5 * (0.9 * crack + 0.45 * buzz + 0.35 * hissy)) * jitter
    place(x, 1.5 * tick(0.05, (1800, 3300), (150, 250), (1500, 8000), 200, 1.0), 0.0)        # arc strike
    return fade(x, 0.002, 0.05)


def customs_lift():
    n = int(1.55 * SR)
    t = np.arange(n) / SR
    run = smooth_env(n, [(0, 0), (0.06, 0.8), (1.0, 1), (1.08, 0.1), (1.12, 0), (1.55, 0)])
    f = 170 + 280 * np.clip(t / 1.05, 0, 1) ** 1.3
    whine = harmonic(f, 8, 1.1, 1.2)
    whine = bandpass(whine, 150, 5000)
    whine /= whine.std()
    gear = hiss(n, 400, 3000) * (1 + 0.4 * np.sin(phase_of(f / 4)))
    x = (0.8 * whine + 0.5 * gear) * run
    sh = hiss(n, 2500, 11000) * smooth_env(n, [(0, 0), (1.04, 0), (1.1, 1), (1.3, 0.5), (1.55, 0)])
    x += 0.7 * sh
    ct = tt(0.3)
    clunk = 1.4 * np.sin(TAU * (80 + 40 * np.exp(-ct * 35)) * ct) * np.exp(-ct * 14)
    clunk += ringing(ct, [230, 520, 1300], [30, 45, 70], [0.8, 0.5, 0.3]) + 0.6 * noise(len(ct), 300, 4000) * np.exp(-ct * 60)
    place(x, clunk, 1.18)
    return fade(x, 0.02, 0.1)


def customs_dyno():
    n = int(1.65 * SR)
    t = np.arange(n) / SR
    rpm = np.interp(t, [0, 0.12, 0.8, 1.0, 1.65], [1100, 1100, 5500, 5300, 1300])
    rpm = lowpass(rpm, 12, 1)          # inertia
    rpm = np.maximum(rpm, 800)
    fire = rpm / 30.0
    ph = phase_of(fire)
    # four-stroke inline four: firing harmonics, odd cylinder-to-cylinder irregularity via half-order
    eng = np.zeros(n)
    for h in range(1, 14):
        eng += np.sin(h * ph + h * 0.9) / h ** 0.95
    eng = np.tanh(1.3 * eng)
    eng += 0.25 * np.sin(0.5 * ph + 1.0) * (1 + np.sin(ph))
    mech = noise(n, 300, 5000) * (rpm / 5500) ** 1.5 * 0.35
    intake = hiss(n, 500, 4000) * ((rpm - 1000) / 4500).clip(0) ** 1.6 * 0.5
    load = np.interp(t, [0, 0.12, 0.8, 1.0, 1.65], [0.35, 0.4, 1, 0.3, 0.25])
    x = (eng * (0.35 + 0.65 * load) + mech + intake)
    x = lowpass(x, 4200, 2)
    # turbo whistle on top
    wf = 2200 + 2200 * ((rpm - 1000) / 4500).clip(0, 1) ** 1.2
    boost = np.interp(t, [0, 0.2, 0.85, 1.05, 1.5], [0, 0.0, 1, 0.5, 0]) ** 1.5
    wh = (np.sin(phase_of(wf)) + 0.25 * np.sin(2 * phase_of(wf) + 1)) * boost
    wh += 0.5 * noise(n, 2500, 8000) * boost
    x = x / np.abs(x).max() + 0.22 * wh
    # blow-off on the lift
    bo = hiss(n, 2000, 9000) * smooth_env(n, [(0, 0), (1.0, 0), (1.04, 0.8), (1.25, 0.4), (1.45, 0)])
    x += 0.35 * bo
    return fade(x, 0.02, 0.15)


def customs_neon():
    n = int(0.75 * SR)
    t = np.arange(n) / SR
    # on/off flicker pattern
    gate = np.zeros(n)
    for a, b in ((0.02, 0.05), (0.09, 0.115), (0.16, 0.26), (0.30, 0.325), (0.36, 0.75)):
        gate[int(a * SR):int(b * SR)] = 1
    gate = np.convolve(gate, np.ones(40) / 40, mode="same")
    steady = np.interp(t, [0, 0.36, 0.45, 0.75], [0, 0, 1, 0.8]) * (t > 0.36)
    amp = np.where(t < 0.36, 1.0, 0.18 + 0.3 * steady)
    hum = harmonic(np.full(n, 100.0) * (1 + 0.001 * np.sin(TAU * 5 * t)), 18, 0.8, 0.8)
    hum = bandpass(hum, 100, 4500)
    hum /= hum.std()
    elec = highpass(noise(n, 1500, 10000), 1500)
    x = gate * amp * (0.7 * hum + 0.45 * elec * (1 + 0.5 * np.sin(TAU * 100 * t)))
    for at in (0.02, 0.09, 0.16, 0.30, 0.36):                  # ignition ticks
        place(x, 0.9 * tick(0.03, (3200, 5200), (250, 350), (2000, 9000), 300, 0.7), at)
    return fade(x, 0.003, 0.2)


# ------------------------------------------------------------------ loops

def customs_ambience():
    secs = 8
    n = secs * SR
    t = np.arange(n) / SR
    hum = np.zeros(n)
    for f, a in ((50.0, 1.0), (100.125, 0.8), (150.0, 0.35), (200.25, 0.25), (300.0, 0.12)):    # whole cycles over 8 s
        hum += a * np.sin(TAU * f * t + R.uniform(0, TAU))
    hum *= 1 + 0.25 * np.sin(TAU * 0.25 * t) + 0.1 * np.sin(TAU * 0.625 * t + 1)             # slow beating / pump load
    comp = lowpass(noise(n, 40, 500, 0.5), 400) * (1 + 0.4 * np.sin(TAU * 0.125 * t + 2))
    vent = bandpass(fnoise(n, 400, 9000, 0.9, R), 500, 8000) * (1 + 0.15 * np.sin(TAU * 0.375 * t))
    x = 0.55 * hum + 0.35 * comp + 0.4 * vent
    for at, f in ((1.7, 4200), (3.9, 3300), (6.2, 5000), (7.1, 3700)):                      # far-off tinks
        ct = tt(0.5)
        tink = ringing(ct, [f, f * 1.59, f * 2.4], [14, 22, 35], [1, 0.4, 0.2]) * 0.05
        cplace(x, env_fade(tink, 0.0004, 0.03), at)
    return x


def turbo_spool():
    secs = 2
    n = secs * SR
    t = np.arange(n) / SR
    f0 = 3000.0
    ph = TAU * f0 * t + 0.8 * np.sin(TAU * 3 * t) + 0.25 * np.sin(TAU * 11 * t)
    wh = np.sin(ph) + 0.3 * np.sin(2 * ph + 0.7) + 0.08 * np.sin(3 * ph)
    wh *= 1 + 0.15 * np.sin(TAU * 4 * t + 1)
    air = bandpass(fnoise(n, 1800, 7500, 0, R), 2000, 7000) * (1 + 0.3 * np.sin(TAU * 2 * t))
    low = lowpass(fnoise(n, 80, 600, 0.5, R), 500)
    return wh + 0.45 * air + 0.12 * low


# ------------------------------------------------------------------ car one-shots

def turbo_blowoff():
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    pss = hiss(n, 1800, 11000) * smooth_env(n, [(0, 0), (0.01, 1), (0.2, 0.7), (0.3, 0.2), (0.55, 0)])
    pss += 0.5 * hiss(n, 600, 2500) * smooth_env(n, [(0, 0), (0.01, 1), (0.18, 0.5), (0.3, 0)])
    # flutter: surge cycling, falling pitch whistle
    fl = np.clip(0.5 + 0.5 * np.sin(TAU * (17 - 6 * t) * t - 0.5), 0, 1) ** 1.5
    fl *= smooth_env(n, [(0, 0), (0.16, 0), (0.2, 1), (0.36, 0.7), (0.5, 0.1), (0.55, 0)])
    flt = hiss(n, 900, 6000) * fl
    wf = 3400 - 1300 * t / 0.55
    flt += 0.25 * np.sin(phase_of(wf)) * fl
    x = pss + 0.9 * flt
    place(x, 0.5 * tick(0.03, (1400, 2600), (200, 300), (500, 4000), 300, 0.6, 0.6, 250, 150), 0.0)
    return fade(x, 0.002, 0.05)


def exhaust_pop():
    n = int(0.27 * SR)
    x = np.zeros(n)
    t = tt(0.25)
    thump = np.sin(TAU * (50 + 85 * np.exp(-t * 55)) * t) * np.exp(-t * 28) * 1.3
    crack = noise(len(t), 600, 7000) * np.exp(-t * 110)
    body = ringing(t, [210, 420, 640], [38, 50, 70], [0.6, 0.35, 0.2])
    place(x, env_fade(thump + 0.9 * crack + body, 0.0003, 0.03), 0.0)
    t2 = tt(0.1)
    place(x, 0.4 * env_fade(np.sin(TAU * 90 * t2) * np.exp(-t2 * 50) + 0.8 * noise(len(t2), 800, 6000) * np.exp(-t2 * 130), 0.0003, 0.02), 0.085)
    return fade(x, 0.0003, 0.04)


def _horn_loop(chords, n_h, slope, drive, trem=None, grit=0.0, seed_phase=1.0):
    n = SR
    t = np.arange(n) / n
    x = np.zeros(n)
    for f0, a in chords:
        ph = TAU * f0 * t
        w = np.sin(ph)
        for h in range(2, n_h + 1):
            w += (1.0 / h ** slope) * np.sin(h * ph + h * seed_phase)
        x += a * np.tanh(drive * w)
    if trem:
        f, d = trem
        x *= 1 + d * np.sin(TAU * f * t)
    if grit:
        x += grit * bandpass(fnoise(n, 800, 5000, 0, R), 800, 5000)
    return x


def horn_sport():
    x = _horn_loop([(523.0, 1.0), (659.0, 0.9), (784.0, 0.5)], 14, 0.9, 1.7, grit=0.05)
    return x + 0.12 * lowpass(_horn_loop([(262.0, 1.0)], 6, 1.0, 1.2), 900)


def horn_truck():
    x = _horn_loop([(165.0, 1.0), (207.0, 0.85), (330.0, 0.25)], 10, 1.1, 2.0, trem=(3.0, 0.02), grit=0.07)
    return lowpass(x, 3500, 2) + 0.15 * _horn_loop([(83.0, 1.0)], 5, 1.0, 1.0)


def horn_classic():
    # Rubber-bulb / klaxon: narrow reed pulses buzzing at 175 Hz, formant-coloured, with a gentle wobble
    n = SR
    t = np.arange(n) / n
    ph = TAU * 175 * t + 0.35 * np.sin(TAU * 5 * t)
    reed = sum(np.sin(h * ph + 0.5 * h) / h ** 0.7 for h in range(1, 32))
    reed = np.tanh(1.5 * reed)
    x = bandpass(reed, 250, 3200) + 0.6 * lowpass(reed, 450)
    mel = sum(a * np.sin(TAU * f * t) for f, a in ((350.0, 0.5), (525.0, 0.35), (700.0, 0.25)))
    x = x * (1 + 0.15 * np.sin(TAU * 7 * t)) + 0.7 * mel
    return x + 0.05 * bandpass(fnoise(n, 600, 4000, 0, R), 600, 4000)


SOUNDS = {
    "customs_open": (customs_open, -5, 0), "customs_close": (customs_close, -5, 0),
    "customs_nav": (customs_nav, -13, 0), "customs_select": (customs_select, -8, 0),
    "customs_back": (customs_back, -11, 0), "customs_buy": (customs_buy, -6, 0),
    "customs_deny": (customs_deny, -9, 0), "customs_spray": (customs_spray, -8, 0),
    "customs_wrench": (customs_wrench, -6, 0), "customs_ratchet": (customs_ratchet, -8, 0),
    "customs_weld": (customs_weld, -8, 0), "customs_lift": (customs_lift, -6, 0),
    "customs_dyno": (customs_dyno, -4, 0), "customs_neon": (customs_neon, -9, 0),
    "customs_ambience": (customs_ambience, -20, 1), "turbo_spool": (turbo_spool, -12, 1),
    "turbo_blowoff": (turbo_blowoff, -6, 0), "exhaust_pop": (exhaust_pop, -4, 0),
    "horn_sport": (horn_sport, -3, 1), "horn_truck": (horn_truck, -3, 1), "horn_classic": (horn_classic, -3, 1),
}


def main(only=()):
    os.makedirs(G.OUT, exist_ok=True)
    for name, (fn, pk, lp) in SOUNDS.items():
        if not only or name in only:
            seed(name)
            write(name, fn(), pk, loop=bool(lp))


if __name__ == "__main__":
    main(set(sys.argv[1:]))
