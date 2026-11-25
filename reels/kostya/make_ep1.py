#!/usr/bin/env python3
"""Костя-скелет, серия 1 — «Знакомьтесь, Костя».

Этапы (можно запускать по отдельности):
  python3 make_ep1.py audio     # озвучка (Silero), тайминг, анимация -> build/anim.json
  python3 make_ep1.py preview   # черновой 3D-рендер 270x480 (каждый 3-й кадр) -> build/preview.mp4
  python3 make_ep1.py render    # финальный 3D-рендер 720x1280 (Cycles, ~1 час на CPU)
  python3 make_ep1.py video     # сборка: фон, субтитры, стикеры, музыка -> kostya_ep1.mp4, cover.png
  python3 make_ep1.py all

Нужно: bpy (pip install bpy), torch (CPU) и модель Silero v4_ru
(скачивается сама в build/models или берётся из переменной SILERO_MODEL).
"""
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import poses as P  # noqa: E402

BUILD = os.path.join(HERE, "build")
os.makedirs(BUILD, exist_ok=True)

W, H, FPS, SR = 1080, 1920, 24, 48000
FONT_BLACK = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_XB = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
SILERO_URL = "https://models.silero.ai/models/tts/ru/v4_ru.pt"
SILERO_MODEL = os.environ.get("SILERO_MODEL", os.path.join(BUILD, "models", "v4_ru.pt"))
SPEAKER = "aidar"
VOICE_TEMPO, VOICE_PITCH = 1.10, 1.04

# ----------------------------------------------------------------- сценарий
# say: текст для озвучки ('+' перед ударной гласной), poses: [(доля реплики, поза)],
# after: звук-панч после реплики, stickers: [(начало, конец|None, id)] в долях реплики
LINES = [
    dict(say="Привет! Я Костя. Единственный на потоке, кто знает анат+омию наиз+усть.",
         poses=[(0.0, "wave"), (0.47, "proud")]),
    dict(say="Потому что я и есть анат+омия.", poses=[(0.2, "present")], after="boom"),
    dict(say="Двести шесть кост+ей. Ноль н+ервов. Поэтому на сессии я самый спок+ойный.",
         poses=[(0.0, "rest"), (0.3, "shrug"), (0.6, "chill")], after="boom",
         stickers=[(0.0, 0.62, "s206"), (0.3, 1.0, "nerves")]),
    dict(say="Каждый год первокурсники ищут у меня кость в одном месте.",
         poses=[(0.5, "look_down")]),
    dict(say="Ребят, у человека её там нет. Она есть только у морж+а.",
         poses=[(0.0, "cover"), (0.62, "shrug")], after="bigboom",
         stickers=[(0.62, None, "walrus")]),
    dict(say="Серёга, не хв+астайся.", poses=[(0.0, "point_side")], after="boom"),
    dict(say="Отправь это тому, кто до сих пор её ищет.",
         poses=[(0.0, "point_cam"), (0.93, "wave")]),
]
PAD_AFTER = {"boom": 0.35, "bigboom": 0.6}
GAP = 0.16
HOOK = ("ПОЧЕМУ ОН СДАЛ АНАТОМИЮ,", "А ТЫ — НЕТ?", "💀")


# ----------------------------------------------------------------- utils
def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_wav(path):
    with wave.open(path) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def write_wav(path, a):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def smooth01(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def ease_out_back(x):
    x = min(max(x, 0.0), 1.0)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


# ----------------------------------------------------------------- озвучка
def load_silero():
    import torch
    torch.set_num_threads(os.cpu_count() or 4)
    if not os.path.exists(SILERO_MODEL):
        os.makedirs(os.path.dirname(SILERO_MODEL), exist_ok=True)
        torch.hub.download_url_to_file(SILERO_URL, SILERO_MODEL)
    model = torch.package.PackageImporter(SILERO_MODEL).load_pickle("tts_models", "model")
    model.to("cpu")
    return model


def voice_lines():
    model, out = None, []
    for i, L in enumerate(LINES):
        key = hashlib.md5(f"{SPEAKER}|{L['say']}|{VOICE_TEMPO}|{VOICE_PITCH}".encode()).hexdigest()[:8]
        raw = os.path.join(BUILD, f"voice_{i:02d}_{key}_raw.wav")
        proc = os.path.join(BUILD, f"voice_{i:02d}_{key}.wav")
        if not os.path.exists(raw):
            model = model or load_silero()
            a = model.apply_tts(text=L["say"], speaker=SPEAKER, sample_rate=SR,
                                put_accent=True, put_yo=True).numpy()
            write_wav(raw, a)
        if not os.path.exists(proc):
            af = ("silenceremove=start_periods=1:start_threshold=-42dB,areverse,"
                  "silenceremove=start_periods=1:start_threshold=-42dB,areverse,"
                  f"rubberband=tempo={VOICE_TEMPO}:pitch={VOICE_PITCH}:formant=preserved,"
                  "highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=80")
            run(["ffmpeg", "-y", "-i", raw, "-af", af, "-ar", str(SR), "-ac", "1", proc])
        a = read_wav(proc)
        out.append(a / (np.abs(a).max() + 1e-6) * 0.85)
    return out


# ----------------------------------------------------------------- тайминг
def timeline(voices):
    t, lines, sfx = 0.3, [], [("rattle", 0.0)]
    for L, a in zip(LINES, voices):
        d = len(a) / SR
        lines.append(dict(start=t, end=t + d, shown=L["say"].replace("+", ""), audio=a))
        t += d
        if L.get("after"):
            sfx.append((L["after"], t + 0.02))
            t += PAD_AFTER[L["after"]]
        t += GAP
    total = t + 1.1
    pose_ev, stickers = [], []
    for k, (L, ln) in enumerate(zip(LINES, lines)):
        d = ln["end"] - ln["start"]
        for frac, name in L.get("poses", []):
            pose_ev.append((max(0.0, ln["start"] + frac * d - 0.12), name))
        for f0, f1, sid in L.get("stickers", []):
            s0 = ln["start"] + f0 * d
            s1 = ln["start"] + f1 * d if f1 is not None else lines[min(k + 1, len(lines) - 1)]["end"] + 0.3
            stickers.append(dict(id=sid, start=s0, end=s1))
            sfx.append(("pop", s0))
    pose_ev.sort()
    return lines, sfx, pose_ev, stickers, total


# ----------------------------------------------------------------- анимация
def lip_envelope(voice, n):
    hop = SR // FPS
    m = len(voice) // hop
    rms = np.sqrt(np.mean(voice[: m * hop].reshape(m, hop) ** 2, axis=1))
    rms = np.pad(rms, (0, max(0, n - m)))[:n]
    ref = np.percentile(rms[rms > 0.01], 90) if np.any(rms > 0.01) else 1.0
    e = np.clip((np.clip(rms / ref, 0, 1.3) - 0.12) / 0.75, 0, 1) ** 0.8
    out, a = np.zeros(n), 0.0
    for i, x in enumerate(e):
        a += (x - a) * (0.75 if x > a else 0.42)
        out[i] = a
    return np.concatenate([out[1:], [0.0]])  # на кадр раньше звука — так выглядит синхроннее


def build_anim(pose_ev, sfx, total, voice):
    n = int(math.ceil(total * FPS))
    t = np.arange(n) / FPS
    keys = list(P.resolve("rest").keys())
    arr = lambda name: {k: np.array(v, float) for k, v in P.resolve(name).items()}  # noqa: E731
    TR = 0.28
    vals = {k: np.zeros((n, len(P.resolve("rest")[k]))) for k in keys}
    frm = to = arr(pose_ev[0][1])
    ts, ei = -10.0, 0
    for f in range(n):
        tt = f / FPS
        while ei < len(pose_ev) and pose_ev[ei][0] <= tt:
            te = pose_ev[ei][0]
            w = smooth01((te - ts) / TR)
            frm = {k: frm[k] + (to[k] - frm[k]) * w for k in keys}
            to, ts = arr(pose_ev[ei][1]), te
            ei += 1
        w = smooth01((tt - ts) / TR)
        for k in keys:
            vals[k][f] = frm[k] + (to[k] - frm[k]) * w

    env = lip_envelope(voice, n)
    intro = np.clip(1 - t / 0.5, 0, 1)                      # «стук костей» в начале
    jaw = 0.03 + 0.33 * env + 0.18 * intro * np.abs(np.sin(2 * np.pi * 7 * t))
    elA = vals["elA"].copy()
    elA[:, 1] += vals["wave"][:, 0] * 0.32 * np.sin(2 * np.pi * 2.3 * t)
    head = vals["head"].copy()
    head[:, 0] += -0.045 * env + 0.012 * np.sin(2 * np.pi * 0.31 * t)
    head[:, 1] += 0.025 * np.sin(2 * np.pi * 0.43 * t + 1)
    head[:, 2] += 0.03 * np.sin(2 * np.pi * 0.21 * t) + 0.07 * intro * np.sin(2 * np.pi * 13 * t)
    chest = vals["chest"].copy()
    chest[:, 0] += 0.015 * np.sin(2 * np.pi * 0.27 * t)
    root = np.zeros((n, 3))
    root[:, 2] = 0.04 * np.sin(2 * np.pi * 0.11 * t)
    hips_loc = np.zeros((n, 3))
    hips_loc[:, 2] = 0.006 * np.sin(2 * np.pi * 0.9 * t)
    shrug = np.zeros((n, 3))
    shrug[:, 2] = vals["shrug"][:, 0]

    # моргание + «глаза на лоб» на главном панче
    rng = np.random.default_rng(5)
    blink = np.ones(n)
    tb = 1.3
    while tb < total:
        f0 = int(tb * FPS)
        for j, v in enumerate((0.45, 0.08, 0.08, 0.55)):
            if f0 + j < n:
                blink[f0 + j] = v
        tb += rng.uniform(2.3, 4.0)
    pop = np.ones(n)
    for name, ts_ in sfx:
        if name == "bigboom":
            x = (t - ts_) / 0.9
            m = (x >= 0) & (x <= 1)
            pop[m] = 1 + 0.45 * np.sin(np.pi * x[m]) ** 0.5
    eye_scale = np.stack([pop, pop, pop * blink], 1)

    r = lambda a: np.round(a, 4).tolist()  # noqa: E731
    return {
        "fps": FPS, "frames": n,
        "rot": {"root": r(root), "hips": r(vals["hips"]), "chest": r(chest), "head": r(head),
                "jaw": r(np.stack([jaw, 0 * jaw, 0 * jaw], 1)),
                "shoulder_A": r(vals["shA"]), "elbow_A": r(elA),
                "shoulder_B": r(vals["shB"]), "elbow_B": r(vals["elB"])},
        "loc": {"hips": r(hips_loc), "shoulder_A": r(shrug), "shoulder_B": r(shrug),
                "eye_A": r(vals["eyes"]), "eye_B": r(vals["eyes"])},
        "scale": {"eye_A": r(eye_scale), "eye_B": r(eye_scale)},
    }


# ----------------------------------------------------------------- звук
def tone_env(n, decay):
    return np.exp(-np.arange(n) / SR * decay)


def sfx_sound(name):
    rng = np.random.default_rng(11)
    if name in ("boom", "bigboom"):
        dur = 1.4 if name == "bigboom" else 1.0
        n = int(SR * dur)
        tt = np.arange(n) / SR
        f = 40 + 90 * np.exp(-tt * 9)
        ph = 2 * np.pi * np.cumsum(f) / SR
        s = np.tanh(3 * (np.sin(ph) + 0.4 * np.sin(2 * ph))) * np.exp(-tt / (0.45 if name == "bigboom" else 0.3))
        return s * (0.9 if name == "bigboom" else 0.65)
    if name == "pop":
        n = int(SR * 0.12)
        tt = np.arange(n) / SR
        f = 500 + 1400 * tt / tt[-1]
        return 0.35 * np.sin(2 * np.pi * np.cumsum(f) / SR) * tone_env(n, 35)
    if name == "rattle":
        out = np.zeros(int(SR * 0.6))
        for _ in range(11):
            t0 = int(rng.uniform(0, 0.5) * SR)
            f = rng.uniform(900, 2400)
            n = int(SR * 0.05)
            tt = np.arange(n) / SR
            click = (np.sin(2 * np.pi * f * tt) * tone_env(n, 90)
                     + 0.3 * rng.standard_normal(n) * tone_env(n, 600))
            out[t0:t0 + n] += click[: len(out) - t0] * rng.uniform(0.25, 0.5)
        return out
    raise ValueError(name)


def xylo(freq, dur=0.5, amp=0.3):
    n = int(SR * dur)
    tt = np.arange(n) / SR
    s = (np.sin(2 * np.pi * freq * tt) * np.exp(-tt * 9)
         + 0.35 * np.sin(2 * np.pi * 3.0 * freq * tt) * np.exp(-tt * 28)
         + 0.12 * np.sin(2 * np.pi * 6.1 * freq * tt) * np.exp(-tt * 55))
    return amp * s * np.minimum(1, tt / 0.002)


def music(total):
    """Оригинальный «костяной» луп: ксилофон + пиццикато-бас, 112 BPM."""
    beat = 60 / 112
    e8 = beat / 2
    mel = [0, 7, 0, 7, 8, 7, 3, 7, -1, 7, -1, 7, 8, 7, 5, 2,
           0, 7, 0, 7, 15, 14, 12, 7, 8, 7, 5, 3, 2, -1, 0, None]
    bass = [0, -5, 0, -5, -5, -10, -5, -1, 0, -5, 0, -5, -7, -5, 0, None]
    n = int(SR * total)
    out = np.zeros(n)

    def add(sig, at):
        i = int(at * SR)
        if i < n:
            j = min(n, i + len(sig))
            out[i:j] += sig[: j - i]

    loop = 32 * e8
    k = 0
    while k * loop < total:
        t0 = k * loop
        for i, s in enumerate(mel):
            if s is not None:
                add(xylo(440 * 2 ** (s / 12), 0.45, 0.22), t0 + i * e8)
        for i, s in enumerate(bass):
            if s is not None:
                add(xylo(110 * 2 ** (s / 12), 0.6, 0.5) * 0.8, t0 + i * beat)
        for i in range(16):  # шейкер на слабые доли
            m = int(SR * 0.04)
            noise = np.random.default_rng(i).standard_normal(m)
            add(np.diff(noise, prepend=0) * tone_env(m, 120) * (0.05 if i % 2 else 0.03), t0 + i * beat + e8)
        k += 1
    fade = int(SR * 1.2)
    out[-fade:] *= np.linspace(1, 0, fade)
    return np.tanh(out * 1.3) * 0.14


def mix_audio(lines, sfx, total, path):
    n = int(SR * total)
    voice = np.zeros(n)
    for ln in lines:
        s = int(ln["start"] * SR)
        voice[s:s + len(ln["audio"])] += ln["audio"][: n - s]
    fx = np.zeros(n)
    for name, ts in sfx:
        s = int(ts * SR)
        sig = sfx_sound(name)
        fx[s:s + len(sig)] += sig[: n - s]
    env = np.convolve(np.abs(voice), np.ones(int(SR * 0.12)) / int(SR * 0.12), mode="same")
    duck = 1 - 0.6 * np.clip(env * 10, 0, 1)
    out = np.tanh((voice + fx + music(total) * duck) * 1.05) * 0.92
    write_wav(path, out)
    return voice


# ----------------------------------------------------------------- графика
_fonts, _emoji = {}, {}


def font(path, size):
    if (path, size) not in _fonts:
        _fonts[(path, size)] = ImageFont.truetype(path, size)
    return _fonts[(path, size)]


def emoji_img(ch, size):
    if (ch, size) not in _emoji:
        f = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
        im = im.crop(im.getbbox())
        r = size / max(im.size)
        _emoji[(ch, size)] = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    return _emoji[(ch, size)]


def make_background():
    """Аудитория: меловая доска + деревянный пол, мел-каракули по краям."""
    horizon = 1240
    y = np.arange(H)[:, None, None].astype(np.float32)
    wall = np.array([36, 66, 56]) * (1 - y / horizon) + np.array([20, 44, 37]) * (y / horizon)
    fy = np.clip((y - horizon) / (H - horizon), 0, 1)
    floor = np.array([52, 38, 30]) * (1 - fy) + np.array([18, 13, 11]) * fy
    img = np.where(y < horizon, wall, floor) * np.ones((1, W, 1))
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.45) / H) ** 2)
    img *= np.clip(1.2 - d * 0.9, 0.45, 1)[..., None]
    img += np.random.default_rng(3).normal(0, 3.0, img.shape)
    bg = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    chalk = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(chalk)
    wc = (255, 255, 255, 255)
    d.text((55, 420), "Anatomia", font=font(FONT_BLACK, 62), fill=wc)
    d.line((80, 650, 250, 610), fill=wc, width=10)
    for cx, cy in ((80, 650), (250, 610)):
        d.ellipse((cx - 22, cy - 30, cx + 6, cy - 2), outline=wc, width=6)
        d.ellipse((cx - 6, cy + 2, cx + 22, cy + 30), outline=wc, width=6)
    d.text((60, 760), "Os femoris", font=font(FONT_XB, 40), fill=wc)
    hx, hy = 150, 960
    d.arc((hx - 60, hy - 50, hx, hy + 10), 150, 360, fill=wc, width=6)
    d.arc((hx, hy - 50, hx + 60, hy + 10), 180, 30, fill=wc, width=6)
    d.line((hx - 57, hy - 6, hx, hy + 70, hx + 57, hy - 6), fill=wc, width=6)
    d.text((820, 380), "Цикл", font=font(FONT_XB, 46), fill=wc)
    d.text((820, 430), "Кребса", font=font(FONT_XB, 46), fill=wc)
    d.arc((790, 350, 1010, 520), 200, 520, fill=wc, width=5)
    d.polygon([(1003, 470), (1020, 440), (985, 448)], fill=wc)
    d.text((800, 660), "Fe2+ + O2", font=font(FONT_XB, 40), fill=wc)
    d.text((800, 760), "C6H12O6", font=font(FONT_XB, 40), fill=wc)
    d.text((840, 930), "z z z", font=font(FONT_BLACK, 56), fill=wc)
    a = np.array(chalk)
    a[..., 3] = (a[..., 3] * 0.17).astype(np.uint8)
    chalk = Image.fromarray(a).filter(ImageFilter.GaussianBlur(1.1))
    bg.alpha_composite(chalk)

    d = ImageDraw.Draw(bg)
    d.rectangle((0, horizon - 14, W, horizon + 10), fill=(28, 20, 16, 255))
    d.line((0, horizon - 14, W, horizon - 14), fill=(70, 55, 45, 255), width=3)
    for py in (1330, 1450, 1610, 1800):
        d.line((0, py, W, py), fill=(0, 0, 0, 60), width=3)
    return bg


def sticker(text, emoji=None, size=48, bg=(255, 225, 40), fg=(0, 0, 0), rot=0.0):
    f = font(FONT_BLACK, size)
    lines = text.split("\n")
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = max(tmp.textlength(t, font=f) for t in lines)
    em = emoji_img(emoji, int(size * 1.25)) if emoji else None
    pad_x, pad_y, lh = 30, 18, int(size * 1.18)
    w = int(tw + 2 * pad_x + (em.width + 14 if em else 0))
    h = int(lh * len(lines) + 2 * pad_y)
    im = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, w + 8, h + 8), 26, fill=bg + (255,), outline=(0, 0, 0, 255), width=6)
    for i, t in enumerate(lines):
        d.text((8 + pad_x, 8 + pad_y + i * lh + lh / 2), t, font=f, fill=fg, anchor="lm")
    if em:
        im.alpha_composite(em, (int(8 + pad_x + tw + 14), int(8 + h / 2 - em.height / 2)))
    return im.rotate(rot, resample=Image.BICUBIC, expand=True) if rot else im


STICKERS = {
    "s206": dict(img=lambda: sticker("206", "🦴", 58, rot=8), pos=(175, 560)),
    "nerves": dict(img=lambda: sticker("0 НЕРВОВ", "😌", 38, bg=(120, 230, 255), rot=-7), pos=(905, 560)),
    "walrus": dict(img=lambda: sticker("ФАКТ: у моржа там\nправда есть кость", "🦭", 40, bg=(20, 20, 28),
                                     fg=(255, 255, 255)),
                   pos=(540, 215)),
}


def split_words(text):
    words = text.split()
    weights = [len(w) + 2 for w in words]
    tot, acc, timings = sum(weights), 0, []
    for w, wt in zip(words, weights):
        timings.append((w, acc / tot, (acc + wt) / tot))
        acc += wt
    chunks, cur = [], []
    for item in timings:
        cur.append(item)
        if len(cur) >= 4 or sum(len(x[0]) for x in cur) > 16 or item[0][-1] in ".?!,:—":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    # предлог/частицу в конце куска переносим в следующий («только / у моржа»)
    for i in range(len(chunks) - 1):
        while (len(chunks[i]) > 1 and len(chunks[i][-1][0]) <= 2
               and chunks[i][-1][0][-1] not in ".?!,:—"):
            chunks[i + 1].insert(0, chunks[i].pop())
    # одинокое короткое слово с точкой забирает слово из предыдущего куска
    # («у человека её там / нет.» -> «у человека её / там нет.»)
    for i in range(1, len(chunks)):
        prev, ch = chunks[i - 1], chunks[i]
        if (len(ch) == 1 and len(ch[0][0]) <= 5 and ch[0][0][-1] in ".?!"
                and len(prev) > 2 and prev[-1][0][-1] not in ".?!,:—"):
            ch.insert(0, prev.pop())
    return chunks


def wrap(words, f, maxw, d):
    lines, cur = [], []
    for w in words:
        if cur and d.textlength(" ".join(x[0] for x in cur + [w]).upper(), font=f) > maxw:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def outlined(d, xy, text, f, fill, stroke=9, anchor="mm"):
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def draw_top(img, t, lines, stickers_on):
    d = ImageDraw.Draw(img)
    if t < lines[1]["end"] + 0.25:
        outlined(d, (W // 2, 175), HOOK[0], font(FONT_BLACK, 54), (255, 255, 255), 9)
        f = font(FONT_BLACK, 68)
        tw = d.textlength(HOOK[1], font=f)
        em = emoji_img(HOOK[2], 72)
        x0 = W / 2 - (tw + 16 + em.width) / 2
        outlined(d, (x0, 262), HOOK[1], f, (255, 225, 40), 10, anchor="lm")
        img.alpha_composite(em, (int(x0 + tw + 16), 262 - em.height // 2))
        return
    if "walrus" in stickers_on:
        return
    if t >= lines[-1]["start"] - 0.1:
        s = sticker("ОТПРАВЬ ТОМУ, КТО ИЩЕТ", "📩", 38)
    else:
        s = sticker("КОСТЯ-СКЕЛЕТ · СЕРИЯ 1", None, 34, bg=(20, 20, 28), fg=(255, 255, 255))
    img.alpha_composite(s, (W // 2 - s.width // 2, 215 - s.height // 2))


def draw_captions(img, t, lines):
    cur = None
    for ln in lines:
        if ln["start"] - 0.05 <= t <= ln["end"] + 0.3:
            cur = ln
    if not cur:
        return
    d = ImageDraw.Draw(img)
    dur = cur["end"] - cur["start"]
    p = (t - cur["start"]) / dur
    chunks = cur.setdefault("chunks", split_words(cur["shown"]))
    chunk = chunks[-1]
    for ch in chunks:
        if p <= ch[-1][2]:
            chunk = ch
            break
    pop = ease_out_back((p - chunk[0][1]) * dur / 0.15) if p >= chunk[0][1] else 0.0
    size = int(86 * (0.86 + 0.14 * min(pop, 1.1)))
    f = font(FONT_BLACK, size)
    rows = wrap(chunk, f, 860, d)
    y0 = 1490 - (len(rows) - 1) * size * 0.59
    for ri, row in enumerate(rows):
        words = [w[0].upper() for w in row]
        x = W / 2 - d.textlength(" ".join(words), font=f) / 2
        y = y0 + ri * size * 1.18
        for (w, ws, we), wu in zip(row, words):
            active = ws <= p < we or (p >= 1 and (w, ws, we) == chunk[-1])
            d.text((x, y), wu, font=f, fill=(255, 225, 40) if active else (255, 255, 255),
                   stroke_width=10, stroke_fill=(0, 0, 0), anchor="lm")
            x += d.textlength(wu + " ", font=f)


def char_frame(dirs, idx, cache):
    """Кадр персонажа: финальный, если уже отрендерен, иначе ближайший черновой."""
    for d, step in dirs:
        fi = ((idx - 1) // step) * step + 1
        path = os.path.join(d, f"f_{fi:04d}.png")
        if os.path.exists(path):
            if cache.get("path") != path:
                im = Image.open(path).convert("RGBA")
                cache["img"] = im.resize((W, H), Image.LANCZOS) if im.size != (W, H) else im
                cache["path"] = path
            return cache["img"]
    return cache.get("img")


def render_video(lines, sfx, stickers, total, audio_path, out_path, frame_dirs, cover_path=None):
    bg = make_background()
    n = int(math.ceil(total * FPS))
    punches = [(ts, name) for name, ts in sfx if name in ("boom", "bigboom")]
    for s in stickers:
        s.setdefault("img", STICKERS[s["id"]]["img"]())
    tmp = out_path + ".tmp.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", audio_path, "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
         "-shortest", tmp], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    cache = {}
    for i in range(n):
        t = i / FPS
        img = bg.copy()
        ch = char_frame(frame_dirs, i + 1, cache)
        if ch is not None:
            img.alpha_composite(ch)
        # панч: зум + тряска сцены
        zoom, shake, flash = 1.0, (0, 0), 0.0
        for pt, kind in punches:
            dt = t - pt
            if 0 <= dt < 0.5:
                k = 1 - dt / 0.5
                amp = (30 if kind == "bigboom" else 16) * k
                shake = (int(amp * math.sin(dt * 85)), int(amp * math.cos(dt * 67)))
                zoom = max(zoom, 1 + (0.07 if kind == "bigboom" else 0.035) * k)
                flash = max(flash, k * (0.45 if kind == "bigboom" else 0.22))
        if zoom > 1.0 or shake != (0, 0):
            zw, zh = int(W * zoom), int(H * zoom)
            big = img.resize((zw, zh), Image.BILINEAR)
            x0 = (zw - W) // 2 - shake[0]
            y0 = int((zh - H) * 0.4) - shake[1]
            img = big.crop((x0, y0, x0 + W, y0 + H))
        on = set()
        for s in stickers:
            if s["start"] <= t <= s["end"]:
                on.add(s["id"])
                sc = ease_out_back((t - s["start"]) / 0.25)
                fade = min(1.0, (s["end"] - t) / 0.15)
                sim = s["img"]
                if sc < 0.999:
                    sim = sim.resize((max(1, int(sim.width * sc)), max(1, int(sim.height * sc))), Image.BICUBIC)
                if fade < 1:
                    a = np.array(sim)
                    a[..., 3] = (a[..., 3] * fade).astype(np.uint8)
                    sim = Image.fromarray(a)
                cx, cy = STICKERS[s["id"]]["pos"]
                img.alpha_composite(sim, (int(cx - sim.width / 2), int(cy - sim.height / 2)))
        draw_top(img, t, lines, on)
        draw_captions(img, t, lines)
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, int(W * t / total), 10), fill=(255, 225, 40, 255))
        if flash:
            img = Image.blend(img, Image.new("RGBA", (W, H), (255, 255, 255, 255)), flash)
        if cover_path and abs(t - COVER_T) < 0.5 / FPS:
            make_cover(bg, ch, cover_path)
        ff.stdin.write(img.convert("RGB").tobytes())
        if i % 120 == 0:
            print(f"  video frame {i}/{n}", flush=True)
    ff.stdin.close()
    ff.wait()
    run(["ffmpeg", "-y", "-i", tmp, "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", out_path])
    os.remove(tmp)


COVER_T = 1.0      # с какого момента ролика берётся поза для обложки
COVER_SAFE = (240, 1680)  # сетка профиля Instagram показывает обложку 3:4 — центр 1080×1440


def make_cover(bg, ch, path):
    """Обложка 1080×1920. Весь текст — внутри COVER_SAFE, чтобы его не обрезала сетка профиля."""
    img = bg.copy()
    if ch is not None:
        # чуть уменьшаем Костю относительно ступней, чтобы заголовок встал над головой
        k, foot = 0.92, 1375
        small = ch.resize((int(W * k), int(H * k)), Image.LANCZOS)
        img.alpha_composite(small, (int(W / 2 * (1 - k)), int(foot * (1 - k))))
    d = ImageDraw.Draw(img)
    f = font(FONT_BLACK, 84)
    outlined(d, (W // 2, 300), "ПОЧЕМУ ОН СДАЛ", f, (255, 255, 255), 12)
    outlined(d, (W // 2, 395), "АНАТОМИЮ,", f, (255, 255, 255), 12)
    fb = font(FONT_BLACK, 100)
    tw = d.textlength("А ТЫ — НЕТ?", font=fb)
    em = emoji_img("💀", 110)
    x0 = W / 2 - (tw + 18 + em.width) / 2
    outlined(d, (x0, 1478), "А ТЫ — НЕТ?", fb, (255, 225, 40), 12, anchor="lm")
    img.alpha_composite(em, (int(x0 + tw + 18), 1478 - em.height // 2))
    s = sticker("КОСТЯ-СКЕЛЕТ · СЕРИЯ 1", None, 40, bg=(20, 20, 28), fg=(255, 255, 255))
    img.alpha_composite(s, (W // 2 - s.width // 2, 1556))
    img.convert("RGB").save(path)


# ----------------------------------------------------------------- этапы
def stage_audio():
    voices = voice_lines()
    lines, sfx, pose_ev, stickers, total = timeline(voices)
    voice = mix_audio(lines, sfx, total, os.path.join(BUILD, "mix.wav"))
    anim = build_anim(pose_ev, sfx, total, voice)
    with open(os.path.join(BUILD, "anim.json"), "w") as f:
        json.dump(anim, f)
    meta = dict(total=total, sfx=sfx, stickers=stickers,
                lines=[{k: v for k, v in ln.items() if k != "audio"} for ln in lines])
    with open(os.path.join(BUILD, "timeline.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"duration {total:.1f}s, {anim['frames']} frames")
    for ln in meta["lines"]:
        print(f"  {ln['start']:5.2f}-{ln['end']:5.2f}  {ln['shown']}")


def load_meta():
    meta = json.load(open(os.path.join(BUILD, "timeline.json")))
    return meta["lines"], [tuple(s) for s in meta["sfx"]], meta["stickers"], meta["total"]


def stage_render(preview=False):
    anim = os.path.join(BUILD, "anim.json")
    out = os.path.join(BUILD, "preview_frames" if preview else "frames")
    h = hashlib.md5(open(anim, "rb").read()).hexdigest()
    stamp = os.path.join(out, "anim.md5")
    if os.path.exists(stamp) and open(stamp).read() != h:
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)
    open(stamp, "w").write(h)
    args = (["--res", "270x480", "--samples", "4", "--step", "3"] if preview else
            ["--res", "720x1280", "--samples", "10", "--blend", os.path.join(BUILD, "kostya_ep1.blend")])
    subprocess.run([sys.executable, os.path.join(HERE, "render_kostya.py"), anim, out] + args, check=True)


def stage_video(preview=False):
    lines, sfx, stickers, total = load_meta()
    dirs = [(os.path.join(BUILD, "preview_frames"), 3)] if preview else \
           [(os.path.join(BUILD, "frames"), 1), (os.path.join(BUILD, "preview_frames"), 3)]
    out = os.path.join(BUILD, "preview.mp4") if preview else os.path.join(HERE, "kostya_ep1.mp4")
    render_video(lines, sfx, stickers, total, os.path.join(BUILD, "mix.wav"), out, dirs,
                 None if preview else os.path.join(HERE, "cover.png"))
    print("done:", out)


def stage_cover():
    """Только обложка — без пересборки видео."""
    dirs = [(os.path.join(BUILD, "frames"), 1), (os.path.join(BUILD, "preview_frames"), 3)]
    ch = char_frame(dirs, int(round(COVER_T * FPS)) + 1, {})
    make_cover(make_background(), ch, os.path.join(HERE, "cover.png"))
    print("done:", os.path.join(HERE, "cover.png"))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("audio", "all"):
        stage_audio()
    if what == "preview":
        stage_render(preview=True)
        stage_video(preview=True)
    if what in ("render", "all"):
        stage_render()
    if what in ("video", "all"):
        stage_video()
    if what == "cover":
        stage_cover()
