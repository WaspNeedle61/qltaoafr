#!/usr/bin/env python3
"""Synthesises every sound of the car (no samples) and encodes them to OGG Vorbis with ffmpeg.

Run from the repository root:  python3 tools/gen_sounds.py
Loops are built from whole numbers of cycles so they repeat without a click.
"""
import os, subprocess, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "src/main/resources/assets/golfgti/sounds")
SR = 44100
rng = np.random.default_rng(1987)


def t(seconds):
    return np.arange(int(round(seconds * SR))) / SR


def periodic_noise(n, shape):
    """Noise whose spectrum follows shape(freq); periodic over n samples."""
    freqs = np.fft.rfftfreq(n, 1 / SR)
    spec = (rng.normal(size=freqs.size) + 1j * rng.normal(size=freqs.size)) * shape(freqs)
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.abs(x).max() + 1e-9)


def band(freqs, lo, hi, soft=0.25):
    return 1 / (1 + (lo / np.maximum(freqs, 1)) ** (2 / soft)) / (1 + (freqs / hi) ** (2 / soft))


def save(name, x, peak=0.9):
    x = np.asarray(x, float)
    x = x / (np.abs(x).max() + 1e-9) * peak
    os.makedirs(OUT, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        path = f.name
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-c:a", "libvorbis", "-q:a", "5", "-ac", "1",
                    os.path.join(OUT, name + ".ogg")], check=True)
    os.remove(path)


def engine(rpm, seconds, bright):
    """Inline four: firing frequency is twice crank speed; half orders give the uneven, mechanical edge."""
    fire = rpm / 60 * 2
    half = fire / 4                       # one full four-stroke cycle
    tt = t(seconds)
    assert abs(half * seconds - round(half * seconds)) < 1e-6
    x = np.zeros_like(tt)
    for k in range(1, 90):
        f = half * k
        if f > 5200:
            break
        order = k / 4                     # multiples of the firing frequency
        amp = 1.0 / (1 + (f / (260 if not bright else 420)) ** 1.5)
        if k % 4 == 0:
            amp *= 3.2                    # firing harmonics dominate
        elif k % 2 == 0:
            amp *= 1.1
        else:
            amp *= 0.5
        amp *= 1 + 1.6 * np.exp(-((f - 190) / 70) ** 2) + (1.1 if bright else 0.5) * np.exp(-((f - 950) / 260) ** 2)
        x += amp * np.sin(2 * np.pi * f * tt + rng.uniform(0, 2 * np.pi)) / max(order, 0.25) ** 0.15
    x /= np.abs(x).max()
    # combustion pulses gate the intake/exhaust hiss
    hiss = periodic_noise(tt.size, lambda f: band(f, 500, 3800))
    pulse = 0.5 + 0.5 * np.sin(2 * np.pi * fire * tt) ** 2
    x = x + (0.16 if bright else 0.10) * hiss * pulse
    rumble = periodic_noise(tt.size, lambda f: band(f, 30, 140))
    x = x + 0.12 * rumble
    return np.tanh(1.5 * x)


def starter():
    tt = t(1.0)
    crank = 1 + 0.6 * np.sin(2 * np.pi * 7.5 * tt)          # compression strokes load the motor
    f = 105 * (0.8 + 0.2 * crank)
    ph = 2 * np.pi * np.cumsum(f) / SR
    whine = np.sin(ph * 6) * 0.5 + np.sign(np.sin(ph)) * 0.35 + np.sin(ph * 13) * 0.2
    noise = rng.normal(size=tt.size)
    noise = np.convolve(noise, np.ones(12) / 12, "same")
    x = (whine * 0.7 + noise * 0.8) * (0.55 + 0.45 * crank / 1.6)
    env = np.clip(tt / 0.03, 0, 1) * np.clip((0.88 - tt) / 0.06, 0, 1)
    # the engine catches at the end
    catch = np.clip((tt - 0.72) / 0.1, 0, 1) * np.clip((1.0 - tt) / 0.12, 0, 1)
    fr = 40 + 60 * np.clip((tt - 0.72) / 0.28, 0, 1)
    burble = np.tanh(2 * np.sin(2 * np.pi * np.cumsum(fr) / SR) + np.sin(4 * np.pi * np.cumsum(fr) / SR))
    return x * env + burble * catch * 1.3


def horn():
    tt = t(0.5)
    x = np.zeros_like(tt)
    for base in (420, 520):                                  # classic two-tone disc horns
        for k in range(1, 14):
            x += np.sin(2 * np.pi * base * k * tt + rng.uniform(0, 6.28)) / k ** 0.75 * (1 + 2.0 * np.exp(-((base * k - 2600) / 900) ** 2))
    return np.tanh(x / np.abs(x).max() * 2.2)


def click(freq, length, decay, noise_amt=0.5):
    tt = t(length)
    body = np.sin(2 * np.pi * freq * tt) + 0.5 * np.sin(2 * np.pi * freq * 2.7 * tt)
    return (body + noise_amt * rng.normal(size=tt.size)) * np.exp(-tt / decay)


def skid():
    n = SR
    x = periodic_noise(n, lambda f: band(f, 700, 2600, 0.18) * (1 + 3 * np.exp(-((f - 1350) / 180) ** 2) + 2 * np.exp(-((f - 1900) / 140) ** 2)))
    tt = t(1.0)
    return x * (0.8 + 0.2 * np.sin(2 * np.pi * 11 * tt))


def crash():
    tt = t(0.9)
    noise = rng.normal(size=tt.size)
    low = np.convolve(noise, np.ones(40) / 40, "same") * 6
    x = low * np.exp(-tt / 0.12) + noise * np.exp(-tt / 0.05) * 0.8
    for f in (310, 470, 820, 1330, 2150):                    # panels ringing
        x += 0.35 * np.sin(2 * np.pi * f * tt + rng.uniform(0, 6.28)) * np.exp(-tt / rng.uniform(0.08, 0.3))
    tinkle = rng.normal(size=tt.size) * (rng.random(tt.size) > 0.995) * np.clip((tt - 0.15) / 0.1, 0, 1) * np.exp(-(tt - 0.15) / 0.25)
    x += np.convolve(tinkle, np.sin(2 * np.pi * 5200 * t(0.01)) * np.exp(-t(0.01) / 0.002), "same") * 3
    return np.tanh(x)


def door():
    tt = t(0.3)
    thud = np.sin(2 * np.pi * (95 - 60 * tt) * tt) * np.exp(-tt / 0.05)
    latch = np.concatenate([np.zeros(int(0.012 * SR)), click(1900, 0.06, 0.008)])
    x = thud * 1.2
    x[:latch.size] += latch * 0.5
    return x + rng.normal(size=tt.size) * np.exp(-tt / 0.02) * 0.3


def main():
    save("engine_low", engine(1500, 1.6, False), 0.85)
    save("engine_high", engine(4000, 0.6, True), 0.85)
    save("starter", starter())
    save("horn", horn(), 0.8)
    save("blinker_on", click(2300, 0.05, 0.006), 0.6)
    save("blinker_off", click(1650, 0.05, 0.007), 0.5)
    save("switch", click(1200, 0.07, 0.01, 0.8), 0.6)
    shift = np.concatenate([click(520, 0.06, 0.012, 0.6), np.zeros(int(0.05 * SR)), click(380, 0.09, 0.016, 0.6) * 1.2])
    save("shift", shift, 0.6)
    save("skid", skid(), 0.7)
    save("crash", crash())
    save("door", door(), 0.8)
    print(sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
