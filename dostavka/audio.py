#!/usr/bin/env python3
"""Synthesises the soundtrack for the «ДОСТАВКА» motion comic (numpy only, no samples).
   python3 audio.py out/soundtrack.wav
"""
import sys, wave
import numpy as np

SR, DUR = 48000, 34.5
N = int(SR * DUR)
PAD = SR * 4
rng = np.random.default_rng(7)
L = np.zeros(N + PAD); R = np.zeros(N + PAD)      # dry bus
LS = np.zeros(N + PAD); RS = np.zeros(N + PAD)    # reverb send


def add(sig, t, gain=1.0, pan=0.0, send=0.0):
    i = int(round(t * SR)); n = len(sig)
    l = gain * np.cos((pan + 1) * np.pi / 4) * 1.414; r = gain * np.sin((pan + 1) * np.pi / 4) * 1.414
    L[i:i + n] += sig * l; R[i:i + n] += sig * r
    if send:
        LS[i:i + n] += sig * l * send; RS[i:i + n] += sig * r * send


def tt(d): return np.arange(int(d * SR)) / SR
def noise(d): return rng.standard_normal(int(d * SR))
def decay(d, tau, att=0.002): t = tt(d); return np.minimum(t / att, 1.0) * np.exp(-t / tau)
def fade(x, a=0.005, b=0.01):
    x = x.copy(); na, nb = int(a * SR), int(b * SR)
    x[:na] *= np.linspace(0, 1, na); x[-nb:] *= np.linspace(1, 0, nb); return x


def band(x, lo=None, hi=None, order=2):
    """zero-phase Butterworth-shaped band filter in the frequency domain"""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); H = np.ones_like(f)
    if lo: H *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-6)) ** (2 * order))
    if hi: H *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(X * H, len(x))


def osc(freq, d, kind='sine', nh=14):
    """freq may be a number or an array (Hz per sample)"""
    n = int(d * SR)
    f = np.full(n, float(freq)) if np.isscalar(freq) else np.asarray(freq, float)[:n]
    ph = 2 * np.pi * np.cumsum(f) / SR
    if kind == 'sine': return np.sin(ph)
    out = np.zeros(n); kmax = max(1, min(nh, int(16000 / f.max())))
    for k in range(1, kmax + 1): out += np.sin(k * ph) / k
    return out * 0.6


def glide(a, b, d, curve=1.0): return a + (b - a) * np.linspace(0, 1, int(d * SR)) ** curve


def convolve(x, ir):
    n = len(x) + len(ir) - 1; m = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:n]


# ----------------------------------------------------------------- sound makers
def buzz(d, gain=1.0):
    """phone vibrating on a hard surface"""
    t = tt(d)
    motor = osc(168 + 4 * np.sin(2 * np.pi * 3 * t), d, 'saw', 10)
    am = 0.62 + 0.38 * np.sign(np.sin(2 * np.pi * 27 * t)) * np.abs(np.sin(2 * np.pi * 27 * t)) ** .5
    rattle = band(noise(d), 1400, 5200) * (np.maximum(0, np.sin(2 * np.pi * 168 * t)) ** 4) * 1.6
    x = band(motor * am, 110, 2600) + rattle * 0.5
    return fade(x, 0.012, 0.04) * 0.5 * gain


def ping():
    """notification tri-tone"""
    out = np.zeros(int(0.9 * SR))
    for i, f in enumerate((1318.5, 1760.0)):
        d = 0.75; s = (np.sin(2 * np.pi * f * tt(d)) + 0.35 * np.sin(2 * np.pi * 2 * f * tt(d)) + 0.12 * np.sin(2 * np.pi * 3.01 * f * tt(d))) * decay(d, 0.16)
        j = int(i * 0.095 * SR); out[j:j + len(s)] += s
    return out * 0.32


def chime(freqs=(1046.5, 1318.5, 1568.0), step=0.1):
    out = np.zeros(int((step * len(freqs) + 1.2) * SR))
    for i, f in enumerate(freqs):
        d = 1.1; s = (np.sin(2 * np.pi * f * tt(d)) + 0.4 * np.sin(2 * np.pi * 2.0 * f * tt(d)) + 0.15 * np.sin(2 * np.pi * 4.1 * f * tt(d))) * decay(d, 0.22)
        j = int(i * step * SR); out[j:j + len(s)] += s
    return out * 0.26


def blip(f, tau=0.07): d = 0.4; return (np.sin(2 * np.pi * f * tt(d)) + 0.3 * np.sin(2 * np.pi * 2 * f * tt(d))) * decay(d, tau) * 0.28


def knock(g=1.0):
    d = 0.5; x = np.zeros(int(d * SR))
    for f, tau, a in ((96, .075, 1.0), (188, .05, .8), (332, .03, .55), (540, .02, .35), (910, .012, .2)):
        x += a * np.sin(2 * np.pi * f * tt(d) + rng.uniform(0, 1)) * decay(d, tau, 0.0008)
    x += band(noise(d), 700, 4500) * decay(d, 0.006, 0.0004) * 0.9
    x += np.sin(2 * np.pi * glide(74, 48, d)*tt(d)) * decay(d, 0.11) * 0.9
    return x * 0.55 * g


def thud(g=1.0, d=0.9):
    x = osc(glide(92, 34, d, .5), d) * decay(d, 0.24, 0.003) * 1.0
    x += band(noise(d), None, 320) * decay(d, 0.09) * 1.2 + osc(glide(210, 120, d, .5), d) * decay(d, 0.07, 0.002) * 0.6
    x += band(noise(d), 1500, 6000) * decay(d, 0.012, 0.0005) * 0.35
    return x * 0.75 * g


def pop(f=420): d = 0.2; return osc(glide(f, f * 1.9, d, .4), d) * decay(d, 0.035) * 0.3


def whoosh(d=0.35, lo=350, hi=3200, g=1.0):
    x = band(noise(d), lo, hi); e = np.sin(np.pi * np.linspace(0, 1, len(x))) ** 2
    return x * e * 0.16 * g


def heart(g=1.0):
    d = 0.45; x = np.zeros(int(d * SR))
    a = osc(glide(66, 40, .2, .6), .2) * decay(.2, .05, .004)
    b = osc(glide(78, 46, .18, .6), .18) * decay(.18, .04, .004) * .7
    x[:len(a)] += a; j = int(0.2 * SR); x[j:j + len(b)] += b
    x = band(x, None, 180)
    x = 0.55 * x + 0.8 * band(np.tanh(x * 6), 120, 420)       # harmonics so it survives phone speakers
    return x * 1.1 * g


def stinger(d=2.2, g=1.0, base=(311.1, 329.6, 466.2, 493.9, 622.3, 659.3, 932.3, 987.8)):
    t = tt(d); x = np.zeros(len(t))
    for i, f in enumerate(base):
        vib = 1 + 0.006 * np.sin(2 * np.pi * (5.5 + i * .37) * t + i) + rng.uniform(-.004, .004)
        x += osc(f * vib, d, 'saw', 12) * (0.8 if i % 2 else 1.0)
    x = band(x, 260, 5200) * np.minimum(t / 0.004, 1) * (0.25 + 0.75 * np.exp(-t / 0.55)) * np.exp(-t / 1.4) * 0.3
    x += band(noise(d), 2200, 9000) * decay(d, 0.22, 0.001) * 0.3
    x += osc(glide(70, 30, d, .4), d) * decay(d, 0.6, 0.004) * 0.9
    return fade(x, 0.001, 0.2) * g


def tremolo_bed(d, g=1.0, freqs=(233.1, 246.9, 349.2, 370.0, 554.4)):
    t = tt(d); x = np.zeros(len(t))
    for i, f in enumerate(freqs):
        x += osc(f * (1 + 0.004 * np.sin(2 * np.pi * (4.7 + i) * t)), d, 'saw', 10) * (0.55 + 0.45 * np.sin(2 * np.pi * (10.5 + i * .6) * t + i))
    return band(x, 200, 3400) * 0.11 * g


def creak(d=1.0, g=1.0):
    """stick-slip pulses through a few wooden resonances"""
    n = int(d * SR); imp = np.zeros(n); t = 0.0
    while t < d:
        k = t / d; rate = 13 + 30 * k ** 1.5 + rng.uniform(-2, 2)
        imp[int(t * SR)] = (0.5 + 0.5 * np.sin(np.pi * k)) * rng.uniform(.7, 1.0)
        t += 1 / rate
    ird = 0.08; ir = np.zeros(int(ird * SR))
    for f, tau, a in ((430, .012, 1.0), (880, .009, .8), (1390, .007, .6), (2260, .005, .35)):
        ir += a * np.sin(2 * np.pi * f * tt(ird)) * np.exp(-tt(ird) / tau)
    return band(convolve(imp, ir)[:n], 250, 5000) * 0.3 * g


def babble(d, g=1.0):
    """muffled TV voice: pitched source + noise, syllable-gated, squeezed through a small speaker band"""
    t = tt(d); n = len(t)
    ctrl = band(rng.standard_normal(n), None, 3.2, 2); ctrl /= np.abs(ctrl).max() + 1e-9
    syl = np.clip(band(rng.standard_normal(n), 1.5, 6.5, 2), 0, None); syl /= syl.max() + 1e-9
    src = osc(128 + 30 * ctrl, d, 'saw', 24)
    x = band(src, 420, 1000) * 1.0 + band(src, 1300, 2500) * 0.7 + band(noise(d), 1800, 3800) * 0.12
    return fade(band(x * syl ** .7, 300, 3000), 0.03, 0.01) * 0.13 * g


def moan(d=1.3, g=1.0):
    """the voice behind the door: «достааавка-а-а…» as a muffled vowel"""
    t = tt(d); f = 98 * (1 + 0.05 * np.sin(2 * np.pi * 5.2 * t)) * (1 - 0.22 * (t / d) ** 2)
    src = osc(f, d, 'saw', 30)
    x = band(src, 520, 900, 3) * 1.0 + band(src, 1000, 1400, 3) * 0.55 + band(noise(d), 300, 900) * 0.05
    e = np.minimum(t / 0.12, 1) * np.minimum((d - t) / 0.5, 1)
    return band(x * e, 150, 1100) * 0.36 * g


def scream(d=0.8, g=1.0):
    t = tt(d); x = np.zeros(len(t))
    contour = 760 + 520 * np.minimum(t / 0.09, 1) - 160 * (t / d) ** 2
    jit = band(rng.standard_normal(len(t)), None, 40, 2); jit /= np.abs(jit).max()
    for m, a in ((1.0, 1.0), (1.06, .7), (1.5, .5)):
        x += a * osc(contour * m * (1 + 0.03 * np.sin(2 * np.pi * 7.5 * t) + 0.025 * jit), d, 'saw', 14)
    x = band(x, 700, 4200) * 0.3 + band(noise(d), 1500, 7000) * 0.16
    return fade(x * (0.8 + 0.2 * np.sin(2 * np.pi * 31 * t)), 0.004, 0.03) * g


def riser(d, g=1.0):
    t = tt(d); k = t / d
    x = osc(glide(70, 420, d, 2.2), d, 'saw', 12) * 0.22 + osc(glide(74, 447, d, 2.2), d, 'saw', 12) * 0.2
    nz = noise(d); x += (band(nz, 300, 1200) * (1 - k) + band(nz, 2500, 9000) * k) * 0.3
    return fade(band(x, 60, 9000) * k ** 2.2, 0.01, 0.004) * 0.6 * g


def step(): d = 0.25; return (band(noise(d), 70, 420) * decay(d, 0.035) + np.sin(2 * np.pi * 82 * tt(d)) * decay(d, 0.05) * .6) * 0.22


def click():
    d = 0.3; x = band(noise(d), 1200, 9000) * decay(d, 0.0025, 0.0002) * 1.2 + np.sin(2 * np.pi * 2300 * tt(d)) * decay(d, 0.007, 0.0003) * .5
    x += osc(glide(9000, 250, d, .35), d) * decay(d, 0.06) * 0.07
    return x * 0.6


def zap(d=0.22):
    t = tt(d); return band(noise(d), 900, 7000) * (np.abs(np.sin(2 * np.pi * 50 * t)) ** 6) * np.exp(-t / .12) * 0.3


# ----------------------------------------------------------------- score
def automate(points):
    ts, vs = zip(*points); return np.interp(np.arange(N) / SR, ts, vs)


# drone: beating low cluster + rumble
t = np.arange(N) / SR
drone = (np.sin(2 * np.pi * 55 * t) + 0.8 * np.sin(2 * np.pi * 58.3 * t) + 0.5 * np.sin(2 * np.pi * 82.4 * t + 1) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.21 * t))
         + 0.25 * np.sin(2 * np.pi * 110.9 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.13 * t + 2)))
drone *= 0.3
drone += 0.8 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.17 * t)) + 0.7 * np.sin(2 * np.pi * 233.1 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * t + 1))
drone += 0.4 * np.sin(2 * np.pi * 329.6 * t + 2) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.07 * t)) + 0.1 * np.sin(2 * np.pi * 1318.5 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.31 * t)) ** 3
drone += band(rng.standard_normal(N), 30, 140, 2) * 0.5 + band(rng.standard_normal(N), 150, 600, 2) * 0.45
drone += band(rng.standard_normal(N), 2500, 9000) * 0.02          # air
dvol = automate([(0, .30), (2.8, .36), (7, .5), (10.8, .55), (12.58, .58), (12.62, .08), (12.8, .1), (12.85, .8), (15.4, .6), (15.85, .6), (16.0, .2),
                 (17.8, .26), (19.9, .3), (20.6, .34), (22.6, .4), (22.78, .9), (24.4, .7), (24.45, .45), (27.6, .55), (29.18, 1.0), (29.2, 0), (32.4, 0),
                 (32.6, .75), (34.0, .4), (34.5, .30)])
add(drone * dvol * 0.2, 0)

# --- S0 hook
add(buzz(.5), .15); add(buzz(.5), .75)
add(ping(), .45, send=.25)
add(thud(.8), 1.68, send=.2)
# --- S1 news + knock
add(whoosh(), 2.75); add(babble(4.3), 2.8, pan=.25, send=.15); add(whoosh(), 4.35)
for tk, g in ((5.0, .8), (5.45, .9), (5.9, 1.15)): add(knock(g), tk, pan=-.35, send=.55)
add(pop(), 6.3)
# --- S2 hallway
add(whoosh(.5, 200, 1500), 6.95)
for k in range(5): add(step(), 7.0 + (k + .5) * np.pi / 4.2, pan=(-.15 if k % 2 else .15), send=.3)
add(pop(360), 7.25)
add(moan(1.5), 8.5, pan=.1, send=.5)
add(whoosh(.25, 500, 2500, .7), 9.6); add(whoosh(.2, 500, 2500, .6), 10.15)
# heartbeat: accelerates through the film
tb = 7.2
while tb < 29.1:
    if not (15.85 < tb < 16.5):
        bpm = np.interp(tb, [7, 12.5, 13, 15.4, 17.8, 20.6, 22.6, 22.8, 24.4, 27.6, 29.2], [72, 86, 118, 112, 84, 92, 96, 136, 124, 132, 176])
        g = np.interp(tb, [7, 10.8, 12.8, 15.4, 17.8, 20.6, 22.8, 24.4, 29.2], [.45, .6, .9, .7, .55, .6, .95, 1.0, 1.15])
        add(heart(g), tb)
    tb += 60 / np.interp(tb, [7, 12.5, 13, 15.4, 17.8, 20.6, 22.6, 22.8, 24.4, 27.6, 29.2], [72, 86, 118, 112, 84, 92, 96, 136, 124, 132, 176])
# --- S3 peephole
add(whoosh(.4, 300, 2000), 10.78)
hum = (np.sin(2 * np.pi * 100 * tt(4.6)) + .5 * np.sin(2 * np.pi * 200 * tt(4.6)) + .3 * np.sin(2 * np.pi * 300 * tt(4.6)) + .2 * np.sin(2 * np.pi * 500 * tt(4.6)))
add(fade(hum, .2, .02)[:int(1.8 * SR)] * 0.035, 10.8); add(zap(), 12.58, send=.3)
add(stinger(2.6, 1.0), 12.8, send=.35); add(thud(1.0), 12.8)
add(fade(hum, .05, .3)[:int(2.5 * SR)] * 0.03, 12.85)
add(ping(), 13.4, send=.25); add(buzz(.22, .6), 13.42); add(ping(), 14.3, send=.25); add(buzz(.22, .6), 14.32)
# --- S4 TV off
add(babble(.5, .9), 15.4, pan=.25); add(whoosh(.25, 400, 2500, .7), 15.5)
add(click(), 15.85, send=.4)
add(ping(), 16.7, send=.3); add(buzz(.22, .6), 16.72)
# --- S5 silence
add(whoosh(.4, 300, 2000, .8), 17.78)
hum5 = fade(hum, .3, .3)[:int(2.7 * SR)] * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 3.3 * tt(2.7)) + .4))
add(hum5 * 0.03, 17.9)
for tz in (18.35, 18.9, 19.45): add(zap(.12), tz, send=.3, gain=.6)
add(pop(360), 18.1); add(pop(400), 19.0)
add(buzz(.65, 1.15), 19.9)
# --- S6 delivered
add(whoosh(.35), 20.58); add(chime(), 20.82, send=.3); add(pop(), 21.0); add(pop(380), 21.8)
rv = band(noise(.5), 1800, 9000) * np.linspace(0, 1, int(.5 * SR)) ** 3 * 0.2
add(rv, 22.12)
add(thud(1.25), 22.76, send=.3); add(stinger(2.4, 1.1, (277.2, 293.7, 415.3, 440.0, 554.4, 587.3, 830.6, 880.0)), 22.76, send=.35)
tb6 = tremolo_bed(1.7); add(fade(tb6 * np.linspace(.5, 1, len(tb6)), .3, .02), 22.9, send=.2)
# --- S7 behind you
br = band(noise(3.2), 700, 3200) * (np.maximum(0, np.sin(2 * np.pi * 1.7 * tt(3.2))) ** 1.5) * (0.7 + 0.3 * np.sin(2 * np.pi * 19 * tt(3.2)))
add(fade(br, .2, .3) * 0.05, 24.5, pan=-.1)
add(creak(1.0), 25.0, pan=.4, send=.6); add(creak(.55, .7), 25.95, pan=.3, send=.6)
add(blip(2093, .2) * .5, 26.45, send=.5); add(blip(1568, .05), 26.8, pan=-.2); add(blip(1568, .05), 26.95, pan=.2)
add(ping(), 27.25, send=.3); add(buzz(.22, .6), 27.27)
add(riser(1.6), 27.6, send=.2)
tb7 = tremolo_bed(1.6, 1.2, (311.1, 329.6, 466.2, 493.9, 740.0)); add(fade(tb7 * np.linspace(.2, 1, len(tb7)) ** 2, .2, .004), 27.6, send=.2)
add(whoosh(.3, 600, 3000, .9), 28.3, pan=.5)
# --- S8 end card
add(scream(.8), 29.2, send=.3); add(thud(1.3), 29.2, send=.3); add(stinger(1.0, .7), 29.2, send=.2)
add(chime((1318.5, 1046.5, 1568.0), .09), 30.2, send=.3)
for i, f in enumerate((659.3, 784.0, 880.0, 1046.5, 1318.5)): add(blip(f), 30.7 + i * .13, send=.2)
add(pop(360), 31.45)
rv2 = band(noise(.45), 1500, 9000) * np.linspace(0, 1, int(.45 * SR)) ** 3 * 0.2
add(rv2, 31.97)
add(thud(1.3, 1.4), 32.58, send=.35); add(stinger(1.9, .8, (207.7, 220.0, 311.1, 329.6, 440.0, 466.2)), 32.58, send=.35)
add(pop(), 32.95); add(pop(480), 33.2)

# ----------------------------------------------------------------- reverb, loop wrap, master
ird = 1.6; ti = tt(ird)
for S, D in ((LS, L), (RS, R)):
    ir = band(rng.standard_normal(len(ti)), 180, 5200) * np.exp(-ti / 0.34); ir[:int(.012 * SR)] *= 0.2
    w = convolve(S[:N + PAD - len(ir)], ir * 0.045); D[:len(w)] += w[:len(D)]
for B in (L, R): B[:PAD] += B[N:N + PAD]            # tails wrap round so the reel loops seamlessly
def tame(x):
    low = band(x, None, 95, 2)
    return band(x - 0.68 * low, 38, None, 2)
mix = np.stack([tame(L[:N]), tame(R[:N])], 1)
print('raw peak', np.abs(mix).max().round(2), ' per scene:', [float(np.abs(mix[int(a*SR):int(b*SR)]).max().round(2)) for a, b in ((0,2.8),(2.8,7),(7,10.8),(10.8,15.4),(15.4,17.8),(17.8,20.6),(20.6,24.4),(24.4,29.2),(29.2,34.5))])
mix = np.tanh(mix * 1.0) / np.tanh(1.0)
mix *= 0.89 / np.abs(mix).max()
out = sys.argv[1] if len(sys.argv) > 1 else 'out/soundtrack.wav'
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype('<i2').tobytes())
rms = lambda a, b: 20 * np.log10(np.sqrt((mix[int(a * SR):int(b * SR)] ** 2).mean()) + 1e-9)
print(out, 'peak', np.abs(mix).max().round(3))
for name, a, b in (('s0', 0, 2.8), ('s1', 2.8, 7), ('s2', 7, 10.8), ('s3', 10.8, 15.4), ('s4', 15.4, 17.8), ('s5', 17.8, 20.6), ('s6', 20.6, 24.4), ('s7', 24.4, 29.2), ('s8', 29.2, 34), ('tail', 34, 34.5)):
    print(f'  {name:5s} rms {rms(a, b):6.1f} dBFS')
