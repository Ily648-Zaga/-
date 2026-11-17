#!/usr/bin/env python3
"""Soundtrack for «Фруктовый мед», 1 серия: synthesised telenovela score and effects (numpy only, no samples)
   mixed with the voice lines from out/vo/*.wav. All timing comes from cues.js (written by plan.py).
   python3 audio.py out/soundtrack.wav              # with the built-in score
   python3 audio.py out/soundtrack_voice.wav --no-music   # voices + effects only: add your own song on top"""
import sys, wave, json, re, pathlib
import numpy as np

HERE = pathlib.Path(__file__).parent
CUES = json.loads(re.search(r'window\.CUES\s*=\s*(\{.*\});', (HERE / 'cues.js').read_text(), re.S).group(1))
LN, MK = CUES['lines'], CUES['marks']; SHOT = {s['id']: s for s in CUES['shots']}
SR = 48000; DUR = CUES['dur']; N = int(SR * DUR); PAD = SR * 4
rng = np.random.default_rng(11)
L = np.zeros(N + PAD); R = np.zeros(N + PAD); LS = np.zeros(N + PAD); RS = np.zeros(N + PAD)        # bed: dry, reverb send
VL = np.zeros(N + PAD); VR = np.zeros(N + PAD); VLS = np.zeros(N + PAD); VRS = np.zeros(N + PAD)    # voices


def add(sig, t, gain=1.0, pan=0.0, send=0.0, voice=False):
    i = int(round(t * SR))
    if i < 0: sig = sig[-i:]; i = 0
    sig = sig[:max(0, N + PAD - i)]; n = len(sig)
    l = gain * np.cos((pan + 1) * np.pi / 4) * 1.414; r = gain * np.sin((pan + 1) * np.pi / 4) * 1.414
    A, B, AS, BS = (VL, VR, VLS, VRS) if voice else (L, R, LS, RS)
    A[i:i + n] += sig * l; B[i:i + n] += sig * r
    if send: AS[i:i + n] += sig * l * send; BS[i:i + n] += sig * r * send


def tt(d): return np.arange(int(d * SR)) / SR
def noise(d): return rng.standard_normal(int(d * SR))
def decay(d, tau, att=0.002): t = tt(d); return np.minimum(t / att, 1.0) * np.exp(-t / tau)
def fade(x, a=0.005, b=0.01):
    x = x.copy(); na, nb = max(1, int(a * SR)), max(1, int(b * SR)); x[:na] *= np.linspace(0, 1, na); x[-nb:] *= np.linspace(1, 0, nb); return x
def band(x, lo=None, hi=None, order=2):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); H = np.ones_like(f)
    if lo: H *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-6)) ** (2 * order))
    if hi: H *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(X * H, len(x))
def osc(freq, d, kind='sine', nh=14):
    f = np.full(int(d * SR), float(freq)) if np.isscalar(freq) else np.asarray(freq, float); n = len(f)
    ph = 2 * np.pi * np.cumsum(f) / SR
    if kind == 'sine': return np.sin(ph)
    out = np.zeros(n); kmax = max(1, min(nh, int(15000 / f.max())))
    for k in range(1, kmax + 1): out += np.sin(k * ph) / k
    return out * 0.6
def glide(a, b, d, curve=1.0): return a + (b - a) * np.linspace(0, 1, int(d * SR)) ** curve
def convolve(x, ir):
    n = len(x) + len(ir) - 1; m = 1 << (n - 1).bit_length(); return np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:n]
def hz(m): return 440.0 * 2 ** ((m - 69) / 12)


# ----------------------------------------------------------------- instruments
def pizz(m, g=1.0):
    d = 0.5; t = tt(d); f = hz(m); x = np.zeros(len(t))
    for k in range(1, 9): x += np.sin(2 * np.pi * k * f * t) / k * np.exp(-t * (7 + 3.2 * k))
    return (x + band(noise(d), 800, 5000) * decay(d, 0.004, 0.0005) * 0.25) * 0.5 * g


def piano(m, d=1.6, g=1.0):
    t = tt(d); f = hz(m); x = np.zeros(len(t))
    for k in range(1, 8): x += np.sin(2 * np.pi * k * f * (1 + 0.0004 * k * k) * t) / k ** 1.3 * np.exp(-t * (1.6 + 0.9 * k))
    return fade(x * np.minimum(t / 0.004, 1), 0.001, 0.08) * 0.42 * g


def strings(ms, d, g=1.0, att=0.35, rel=0.5, trem=0.0, bright=3200):
    t = tt(d); x = np.zeros(len(t))
    for i, m in enumerate(ms):
        for det in (-0.07, 0.0, 0.08):
            f = hz(m + det) * (1 + 0.004 * np.sin(2 * np.pi * (5.2 + 0.3 * i) * t + i + det * 30)); x += osc(f, d, 'saw', 12)
    e = np.minimum(t / att, 1) * np.minimum((d - t) / rel, 1)
    if trem: e = e * (0.55 + 0.45 * np.sin(2 * np.pi * trem * t) ** 2)
    return band(x, 150, bright) * np.clip(e, 0, 1) * 0.06 * g / max(1, len(ms)) ** .5


def hit(ms, d=1.2, g=1.0, long=False):
    """orchestral stab: brass + strings + timpani"""
    t = tt(d); x = np.zeros(len(t))
    for m in ms:
        for det in (-0.06, 0.05): x += osc(hz(m + det), d, 'saw', 16)
    e = np.minimum(t / 0.006, 1) * (np.exp(-t / (0.9 if long else 0.28)) * (0.75 + (0.25 * np.sin(2 * np.pi * 9 * t) ** 2 if long else 0.25)))
    x = band(x, 120, 4200) * e * 0.11 / len(ms) ** .5
    x += osc(glide(hz(min(ms) - 12) * 1.25, hz(min(ms) - 12), d, .3), d) * decay(d, 0.35, 0.003) * 0.7      # timpani
    x += band(noise(d), 2500, 9000) * decay(d, 0.5 if long else 0.18, 0.002) * 0.12                          # cymbal
    return fade(x, 0.001, 0.15) * g


def lead(seq, g=1.0, vib=0.012, lo=260, hi=5200, kind='saw'):
    """monophonic line with portamento; seq = [(midi, beats_in_seconds), ...]"""
    f = []
    for i, (m, d) in enumerate(seq):
        n = int(d * SR); cur = np.full(n, hz(m))
        if i: k = min(n, int(0.07 * SR)); cur[:k] = np.linspace(f[-1], hz(m), k)
        f.extend(cur)
    f = np.array(f); d = len(f) / SR; t = np.arange(len(f)) / SR
    x = osc(f * (1 + vib * np.sin(2 * np.pi * 5.6 * t) * np.minimum(t / 0.3, 1)), d, kind, 14)
    return fade(band(x, lo, hi), 0.06, 0.25) * 0.16 * g


def trombone():
    """wah-wah-wah-waaah"""
    out = []
    for i, (m, d) in enumerate(((58, .42), (57, .42), (56, .42), (55, 1.25))):
        t = tt(d); f = hz(m) * (1 - (0.05 * (t / d) ** 2 if i == 3 else 0)) * (1 + (0.012 * np.sin(2 * np.pi * 5.5 * t) if i == 3 else 0))
        x = osc(f, d, 'saw', 18); wah = 0.5 + 0.5 * np.sin(np.pi * np.minimum(t / (d * .9), 1)) ** .7
        y = band(x, 180, 700) * (1 - wah) + band(x, 180, 2200) * wah
        out.append(fade(y * np.minimum(t / 0.03, 1), 0.01, 0.06 if i < 3 else 0.3))
    return np.concatenate(out) * 0.3


def bell(d=0.9):
    t = tt(d); x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / tau) for f, a, tau in ((2093, 1, .5), (2637, .7, .4), (3136, .6, .35), (4186, .4, .25), (5274, .25, .2)))
    return x * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 22 * t))) * np.minimum((d - t) / 0.2, 1) * 0.07


def chimes(d=1.4, up=True):
    out = np.zeros(int((d + 1.0) * SR)); ms = [84, 86, 88, 91, 93, 96, 98, 100, 103]
    for i, m in enumerate(ms if up else ms[::-1]):
        s = np.sin(2 * np.pi * hz(m) * tt(.9)) * decay(.9, 0.3) + 0.3 * np.sin(2 * np.pi * hz(m) * 2.76 * tt(.9)) * decay(.9, 0.12)
        j = int(i * d / len(ms) * SR); out[j:j + len(s)] += s
    return out * 0.07


def tick(f=1800): d = 0.12; return (np.sin(2 * np.pi * f * tt(d)) * decay(d, 0.012, 0.0005) + band(noise(d), 2000, 8000) * decay(d, 0.004, 0.0003) * .6) * 0.3
def pop(f=420): d = 0.2; return osc(glide(f, f * 1.9, d, .4), d) * decay(d, 0.035) * 0.3
def whoosh(d=0.3, lo=400, hi=3500, g=1.0): x = band(noise(d), lo, hi); return x * np.sin(np.pi * np.linspace(0, 1, len(x))) ** 2 * 0.12 * g
def thud(g=1.0, d=0.7):
    x = osc(glide(110, 42, d, .5), d) * decay(d, 0.2, 0.003) + band(noise(d), None, 400) * decay(d, 0.07) * 1.1 + osc(glide(230, 130, d, .5), d) * decay(d, 0.06, 0.002) * 0.6
    return x * 0.7 * g
def thunder(d=2.2):
    x = band(noise(d), 40, 900) * (decay(d, 0.7, 0.01) + 0.4 * np.abs(band(noise(d), None, 6)) * np.exp(-tt(d) / 1.0)) + band(noise(d), 1500, 8000) * decay(d, 0.05, 0.001) * 0.5
    return x * 0.5
def scratch():
    d = 0.42; t = tt(d); f = 900 * np.exp(-t * 4.5) * (1 + 0.6 * np.sin(2 * np.pi * 9 * t)) + 120
    return (osc(f, d, 'saw', 10) * 0.5 + band(noise(d), 800, 5000) * 0.5) * np.minimum((d - t) / 0.08, 1) * np.minimum(t / 0.01, 1) * 0.3
def drum(f0, tau, nz=0.0, d=0.5): return (osc(glide(f0 * 1.5, f0, d, .3), d) * decay(d, tau, 0.002) + band(noise(d), 1500, 8000) * decay(d, tau * .6, 0.001) * nz) * 0.6
def cymbal(d=1.2): return band(noise(d), 3500, 12000) * decay(d, 0.35, 0.002) * 0.25
def creak(d=0.5):
    n = int(d * SR); imp = np.zeros(n); t = 0.0
    while t < d: imp[int(t * SR)] = rng.uniform(.6, 1); t += 1 / (16 + 30 * (t / d) + rng.uniform(-2, 2))
    ir = sum(a * np.sin(2 * np.pi * f * tt(.06)) * np.exp(-tt(.06) / tau) for f, tau, a in ((520, .01, 1), (960, .008, .7), (1500, .006, .5)))
    return band(convolve(imp, ir)[:n], 300, 5000) * 0.16


# ----------------------------------------------------------------- voices
def load_vo(name):
    with wave.open(str(HERE / 'out' / 'vo' / f'{name}.wav')) as w:
        sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float) / 32768
    env = np.convolve(np.abs(x), np.ones(int(.02 * sr)) / int(.02 * sr), 'same'); on = np.where(env > env.max() * 0.03)[0]
    x = x[max(0, on[0] - int(.03 * sr)):on[-1] + int(.06 * sr)]
    X = np.fft.rfft(x); m = int(round(len(x) * SR / sr)); y = np.fft.irfft(np.concatenate([X, np.zeros(m // 2 + 1 - len(X), complex)]), m) * (m / len(x))
    fr = y[:len(y) // 480 * 480].reshape(-1, 480); e = np.sqrt((fr ** 2).mean(1)); return fade(y * (0.1 / e[e > e.max() * 0.25].mean()), 0.004, 0.03)


VOICE = {'banana': dict(fx=lambda x: band(x, 110, 9000) + 0.2 * band(x, 1800, 4500), gain=1.25, pan=-.12, send=.1),
         'strawberry': dict(fx=lambda x: band(x, 170, 11000), gain=1.3, pan=.12, send=.1),
         'kiwi': dict(fx=lambda x: band(x, 70, 9000), gain=1.35, pan=0, send=.22),
         'narrator': dict(fx=lambda x: band(x, 85, 11000) + 0.25 * band(x, 2500, 6000), gain=1.35, pan=0, send=.14)}
for name, l in LN.items():
    if not (HERE / 'out' / 'vo' / f'{name}.wav').exists(): print('  (no take yet for', name + ')'); continue
    v = VOICE[l['role']]; add(v['fx'](load_vo(name)), l['t0'], gain=v['gain'], pan=v['pan'], send=v['send'], voice=True)

# ----------------------------------------------------------------- score
MUSIC = '--no-music' not in sys.argv
def mus(*a, **k):
    """pitched/musical material: left out with --no-music so a licensed track can be laid over in the app"""
    if MUSIC: add(*a, **k)
mus(bell(), 0.0, send=.3)
# 1) exam: sneaky pizzicato in A minor until the «Два!»
beat = 60 / 108; bars = [(45, 52, (57, 60, 64)), (45, 52, (57, 60, 64)), (50, 45, (57, 62, 65)), (40, 47, (56, 59, 62, 64))]
def pizz_bed(t0, t1, g=1.0):
    t = t0; i = 0
    while t < t1 - beat:
        root, fifth, chord = bars[(i // 4) % 4]; b = i % 4
        if b in (0, 2): mus(pizz(root if b == 0 else fifth, 1.0), t, gain=.8 * g, pan=-.2, send=.25)
        else:
            for m in chord: mus(pizz(m + 12, .5), t, gain=.42 * g, pan=.25, send=.3)
            if b == 3:
                for m in chord[:2]: mus(pizz(m + 12, .4), t + beat / 2, gain=.32 * g, pan=.3, send=.3)
        t += beat; i += 1
pizz_bed(0.5, MK['two'] + .1)
for t in MK['words']: add(tick(1500 + 300 * MK['words'].index(t)), t + .05, pan=.3, send=.3)
# 2) «Два!»
mus(hit((45, 52, 57, 60), 1.3, 1.0, long=True), MK['two'] + .14, send=.35); add(thud(1.1), MK['two'] + .14, send=.2)
# 3) tears: the saddest violin
c3 = SHOT['C3']; mus(lead([(76, .34), (74, .3), (72, .3), (71, .5)], 1.0), c3['t0'] + .1, pan=.15, send=.5)
# 4) Kiwi rises: tremolo strings swell into thunder on «сынок»
d1 = SHOT['D1']; add(creak(), MK['stand'], pan=-.2, send=.4); d = MK['son'] - d1['t0']
sw = strings((45, 52, 57, 60, 63), d + .05, 1.3, att=d * .9, rel=.03, trem=11); mus(sw, d1['t0'], send=.3)
add(thunder(), MK['son'], send=.3); mus(hit((38, 45, 50, 53), 1.4, 1.1, long=True), MK['son'], send=.35)
# 5) everybody gasps: dun, dun, DUUUN
for i, (ms, lng) in enumerate((((50, 57, 62, 65), False), ((46, 53, 58, 62), False), ((45, 52, 56, 61), True))):
    mus(hit(ms, 1.6 if lng else .6, 1.05, long=lng), MK['dun'] + i * .36 + .16, send=.35); add(whoosh(.2), MK['dun'] + i * .36); add(thud(.55, .4), MK['dun'] + i * .36 + .16, send=.2)
# 6) «Я твой отец»: the big telenovela theme, through the old photo, until the record scratch
t0 = SHOT['D2']['t0']; t1 = SHOT['D3']['t0']; bt = 60 / 76
prog = [((45, 52), (57, 60, 64), 76), ((41, 48), (57, 60, 65), 77), ((48, 55), (55, 60, 64), 79), ((43, 50), (55, 59, 62), 74)]
t = t0; i = 0; mel = []
mus(chimes(1.2), t0 - .1, send=.5)
while t < t1 - .2:
    bass, chord, top = prog[i % 4]; d = min(2 * bt, t1 - t)
    mus(strings(bass + chord, d + .25, .8, att=.25, rel=.35), t, send=.4)
    arp = [bass[0] + 12, chord[0], chord[1], chord[2], chord[1] + 12, chord[2], chord[1], chord[0]]
    for k, m in enumerate(arp):
        if t + k * bt / 4 < t1 - .1: mus(piano(m, 1.4, .5), t + k * bt / 4, pan=.2 if k % 2 else -.2, send=.4)
    mel.append((top, d)); t += 2 * bt; i += 1
mus(lead(mel, .55, vib=.014), t0, pan=.1, send=.5)
fs = SHOT['F']; add(whoosh(.35, 600, 5000, 1.2), fs['t0'] - .05); add(tick(2600), fs['t0'] + .28, send=.3)
add(thud(1.2), MK['stamp'] + .15, send=.25); add(cymbal(), MK['stamp'] + .15, send=.3)
# 7) «…тридцать лет»: the music trips over itself
mus(scratch(), t1 - .12, send=.15)
add(pop(520), MK['book'], send=.2)
add(drum(170, .09, .5), MK['rim'], pan=-.2, send=.2); add(drum(120, .11, .5), MK['rim'] + .16, pan=.2, send=.2); add(cymbal(.9), MK['rim'] + .36, send=.3); add(drum(60, .12, .2), MK['rim'] + .36)
# 8) hope, then «Пересдача»
pizz_bed(SHOT['C4']['t0'] + .1, LN['b6']['t0'] - .1, .8)
mus(hit((45, 52, 57), .5, .6), LN['b6']['t0'] + .05, send=.3)
mus(trombone(), MK['womp'], pan=-.1, send=.3); add(tick(2800) * .8, SHOT['C5']['t1'] - .25, send=.5)
# 9) to be continued
g = SHOT['G']; add(drum(70, .3, .1, 1.0), g['t0'] + .02); mus(hit((45, 51, 57, 60, 66), 2.2, 1.2, long=True), g['t0'] + .45, send=.4); add(thud(1.2), g['t0'] + .45)
d = DUR - g['t0'] - .9; mus(strings((45, 51, 57, 60, 66), d, 1.5, att=d * .8, rel=.05, trem=10), g['t0'] + .5, send=.35)
tb = g['t0'] + 1.2
while tb < DUR - 1.2: mus(drum(58, .16, .0, .5) * .9, tb); mus(drum(58, .12, .0, .5) * .5, tb + .24); tb += .78
mus(hit((33, 45, 52, 57, 61, 64), 1.6, 1.2, long=True), DUR - .95, send=.4); add(cymbal(1.0), DUR - .95, send=.3)
for s in CUES['shots'][1:]: add(whoosh(.16, 700, 4000, .5), s['t0'] - .06)

# ----------------------------------------------------------------- reverb, ducking, master
ird = 1.4; ti = tt(ird)
for Sd, D, gg in ((LS, L, .05), (RS, R, .05), (VLS, VL, .04), (VRS, VR, .04)):
    ir = band(rng.standard_normal(len(ti)), 200, 6000) * np.exp(-ti / 0.3); ir[:int(.01 * SR)] *= 0.2
    w = convolve(Sd[:N + PAD - len(ir)], ir * gg); D[:len(w)] += w[:len(D)]
act = np.abs(VL) + np.abs(VR); k = int(.03 * SR); e = np.clip(np.convolve(act, np.ones(k) / k, 'same') / 0.06, 0, 1)
rel = int(.25 * SR); e = np.maximum(e, np.convolve(e, np.ones(rel) / rel, 'same')) ** .7
duck = 1 - 0.55 * np.clip(np.convolve(e, np.ones(int(.06 * SR)) / int(.06 * SR), 'same'), 0, 1)
L *= duck; R *= duck
L += VL * 2.6; R += VR * 2.6
def tame(x): return band(x - 0.6 * band(x, None, 90, 2), 38, None, 2)
mix = np.stack([tame(L[:N]), tame(R[:N])], 1)
fo = int(.25 * SR); mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
print('raw peak', np.abs(mix).max().round(2))
mix = np.tanh(mix) / np.tanh(1.0); mix *= 0.8 / np.abs(mix).max()
args = [a for a in sys.argv[1:] if not a.startswith('--')]; out = args[0] if args else 'out/soundtrack.wav'
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype('<i2').tobytes())
rms = lambda a, b: 20 * np.log10(np.sqrt((mix[int(a * SR):int(b * SR)] ** 2).mean()) + 1e-9)
print(out, 'dur %.2fs' % DUR)
print('  ' + '  '.join('%s %.0f' % (s['id'], rms(s['t0'], s['t1'])) for s in CUES['shots']))
