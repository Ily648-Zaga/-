"""Музыка + звуковые эффекты + голос -> build/audio.wav"""
import json, wave, numpy as np
SR = 44100
TL = json.load(open("build/timeline.json")); L = {l["id"]: l for l in TL["lines"]}; SC = {s["name"]: s for s in TL["scenes"]}
voice = np.load("build/voice.npy"); N = int(TL["total"]*SR); voice = voice[:N]
rng = np.random.default_rng(7)
def note(f, d, kind="bell", vol=1.0):
    t = np.arange(int(d*SR))/SR
    if kind == "bell": w = (np.sin(2*np.pi*f*t) + .4*np.sin(2*np.pi*2*f*t) + .15*np.sin(2*np.pi*4.02*f*t)) * np.exp(-t*4.5)
    elif kind == "pad": w = (np.sin(2*np.pi*f*t) + .3*np.sin(2*np.pi*2*f*t)) * np.minimum(1, t*30) * np.exp(-t*3)
    else: w = np.sin(2*np.pi*f*t) * np.minimum(1, t*40) * np.exp(-t*2.5)
    return w*vol
def put(buf, t, w):
    i = int(t*SR)
    if i >= len(buf) or i < 0: return
    m = min(len(w), len(buf)-i); buf[i:i+m] += w[:m]
hz = lambda m: 440*2**((m-69)/12)
music = np.zeros(N, np.float32)
chords = [[60,64,67],[57,60,64],[65,69,72],[67,71,74],[60,64,67],[64,67,71],[65,69,72],[67,71,62]]
mel = [[76,79,84],[72,76,81],[77,81,84],[79,83,86],[84,79,76],[83,79,76],[81,77,84],[79,86,83]]
beat = 0.4; t = 0.0; bar = 0
while t < TL["total"]-3:
    c = chords[bar % 8]; m = mel[bar % 8]
    put(music, t, note(hz(c[0]-12), 1.0, "bass", .5))
    for b in (1, 2):
        for n in c: put(music, t+b*beat, note(hz(n), .5, "pad", .13))
    for b in range(3):
        if (bar*3+b) % 7 != 5: put(music, t+b*beat, note(hz(m[b]), 1.2, "bell", .22))
    t += 3*beat; bar += 1
for i, n in enumerate([72,76,79,84]): put(music, TL["total"]-3+i*.18, note(hz(n), 2.5, "bell", .3))
# громче на титрах/финале, тише под речь
gain = np.full(N, 0.20, np.float32)
env = np.abs(voice); k = int(.25*SR); env = np.convolve(env, np.ones(k)/k, "same")
gain *= np.where(env > .01, .5, 1.0); k2 = int(.2*SR); gain = np.convolve(gain, np.ones(k2)/k2, "same")
sfx = np.zeros(N, np.float32)
def whoosh(d=.9):
    n = rng.standard_normal(int(d*SR)); t = np.linspace(0,1,len(n)); n = np.convolve(n, np.ones(30)/30, "same")
    return n*np.sin(np.pi*t)**2*2.2*(1+.5*np.sin(2*np.pi*14*t*d))
def snore(d=.9):
    t = np.arange(int(d*SR))/SR; n = rng.standard_normal(len(t)); n = np.convolve(n, np.ones(60)/60, "same")*6
    return (n*.6 + .5*np.sign(np.sin(2*np.pi*38*t)))*np.sin(np.pi*t/d)**1.5*(.6+.4*np.sin(2*np.pi*24*t))*.5
def whistle(d=.5):
    t = np.arange(int(d*SR))/SR; f = 900 - 500*t/d
    return np.sin(2*np.pi*np.cumsum(f)/SR)*np.sin(np.pi*t/d)*.12
def ding(f=1568): return note(f, 1.2, "bell", .5) + note(f*1.5, 1.2, "bell", .3)
def boom():
    t = np.arange(int(.6*SR))/SR; n = rng.standard_normal(len(t)); n = np.convolve(n, np.ones(80)/80, "same")*5
    return (n*np.exp(-t*7) + np.sin(2*np.pi*70*t)*np.exp(-t*9))*.5
def alarm():
    t = np.arange(int(.22*SR))/SR; return np.sign(np.sin(2*np.pi*880*t))*.12*np.minimum(1,(.22-t)*40)
put(sfx, 1.2, whoosh(2.4)*.35); put(sfx, 3.6, ding(2093)*.6)
for i, fr in enumerate([0, .34, .62]): put(sfx, L["n2"]["start"]+(L["n2"]["end"]-L["n2"]["start"])*fr+.25, boom()*.5)
put(sfx, L["p4"]["end"]+.15, whoosh(1.0)); put(sfx, L["p5"]["end"]+.15, ding(1318)); put(sfx, L["p5"]["end"]+.15, boom()*.6)
for i in range(5): put(sfx, L["p8"]["start"]-.35+i*.6, alarm())
put(sfx, L["p8"]["end"]+.85, snore(1.0)); put(sfx, L["p11"]["end"]+.1, snore(.5)*.7)
put(sfx, L["b1"]["start"]-.3, ding(1760)*.5)
s0 = L["h8"]["end"]+.15; put(sfx, s0, snore(.95)*1.3); put(sfx, s0+.95, whistle(.45)); put(sfx, s0+1.4, snore(.55)*1.3)
put(sfx, L["h14"]["start"]+.25, boom()); put(sfx, L["h14"]["start"]+.3, ding(2093))
for i in range(14):
    tt = L["n5"]["start"]+.2+i*.42
    if tt < TL["total"]-1.2: put(sfx, tt, boom()*.55)
mix = voice*1.0 + music*gain + sfx*.5
fade = np.ones(N, np.float32); k = int(1.0*SR); fade[-k:] = np.linspace(1, 0, k); mix *= fade
mix = np.tanh(mix*1.1)*.92
w = wave.open("build/audio.wav", "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix*32767).astype(np.int16).tobytes()); w.close()
print("ok", N/SR)
