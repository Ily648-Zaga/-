#!/usr/bin/env python3
"""Генератор рилса «Как проходит день студента-медика».

Озвучка: gTTS (ru) + rubberband (сдвиг тона/темпа — разные персонажи).
Музыка и SFX синтезируются в numpy. Видео 1080x1920, 30 fps.
Запуск: python3 make_reel.py  ->  reel.mp4, cover.png
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
os.makedirs(BUILD, exist_ok=True)

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT_BLACK = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_XB = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"

# Голоса: (pitch, tempo)
VOICES = {
    "narr":    (0.80, 1.55),   # рассказчик
    "prof":    (0.66, 1.28),   # препод — низкий, медленный
    "me":      (0.98, 1.50),   # я
    "serega":  (0.88, 1.50),   # Серёга
    "granny":  (1.18, 1.30),   # бабуля
    "mirror":  (0.55, 1.10),   # отражение — демонический
}
LABELS = {"prof": "ПРЕПОД", "me": "Я", "serega": "СЕРЁГА",
          "granny": "БАБУЛЯ", "mirror": "ОТРАЖЕНИЕ"}
LABEL_COLORS = {"prof": (255, 70, 70), "me": (60, 200, 255), "serega": (140, 255, 120),
                "granny": (255, 150, 220), "mirror": (190, 120, 255)}

# Сцены: id -> (время на часах, эмодзи, градиент top, bottom)
SCENES = {
    "hook":   ("",      "🩺", (20, 20, 40),   (120, 0, 40)),
    "alarm":  ("06:00", "⏰", (30, 10, 60),   (200, 40, 60)),
    "mirror": ("07:00", "🪞", (10, 40, 70),   (40, 120, 160)),
    "anat":   ("08:30", "🦴", (40, 30, 20),   (160, 110, 60)),
    "pair2":  ("10:00", "😴", (25, 25, 60),   (90, 60, 160)),
    "morgue": ("12:00", "💀", (10, 10, 15),   (60, 70, 80)),
    "lunch":  ("13:30", "🍜", (60, 20, 10),   (220, 120, 30)),
    "bio":    ("15:00", "🧪", (5, 50, 40),    (20, 170, 120)),
    "granny": ("18:00", "👵", (60, 20, 50),   (230, 90, 150)),
    "night":  ("23:00", "📚", (5, 5, 25),     (30, 30, 90)),
    "alarm2": ("06:00", "⏰", (60, 0, 0),     (220, 30, 30)),
    "mirror2": ("06:05", "🪞", (20, 0, 40),   (110, 0, 140)),
    "cta":    ("",      "👇", (20, 20, 40),   (0, 110, 160)),
}

# Сценарий: (сцена, голос, текст для озвучки, текст на экране | None, sfx после, sfx до)
# На экране мат слегка зацензурен, чтобы Instagram не резал охват.
SCRIPT = [
    ("hook",   "narr",   "День студента медицинского. Досмотри до конца, там самое больное.", None, None, "whoosh"),
    ("alarm",  "narr",   "Шесть утра. Спал три часа. Два из них тебе снилась латынь.", None, "boom", "alarm"),
    ("mirror", "narr",   "В зеркале такие синяки, что гистологию можно сдавать по лицу.", None, "boom", "whoosh"),
    ("anat",   "prof",   "Назовите все отверстия клиновидной кости.", None, None, "whoosh"),
    ("anat",   "me",     "Я знаю только одно отверстие. В моём бюджете.", None, "boom", None),
    ("pair2",  "narr",   "Вторая пара. Серёга еле дышит.", None, None, "whoosh"),
    ("pair2",  "prof",   "Чё вялый такой? Хер сосал невкусный?", "Чё вялый такой? Х*р сосал невкусный?", "bigboom", None),
    ("pair2",  "serega", "Нет! Я к коллоквиуму всю ночь готовился!", None, None, None),
    ("pair2",  "prof",   "Одно другому не мешает. Садись, два.", None, "boom", None),
    ("morgue", "narr",   "Морг. Пациент спокойнее тебя перед сессией. И не задаёт тупых вопросов.", None, "boom", "whoosh"),
    ("lunch",  "narr",   "Обед: энергетик, доширак и чувство вины. Механизм вреда знаешь. Всё равно жрёшь.", None, "boom", "whoosh"),
    ("bio",    "narr",   "Цикл Кребса учил пять раз. Он тебя — ни разу.", None, "boom", "whoosh"),
    ("granny", "granny", "Внучек, а что это у меня в боку колет?", None, None, "ring"),
    ("granny", "me",     "Бабуль, я на втором курсе, я только кости знаю.", None, None, None),
    ("granny", "granny", "Ну и какой ты тогда врач?!", None, "boom", None),
    ("night",  "narr",   "Ночь. Открыл учебник. Закрыл глаза на секунду...", None, None, "whoosh"),
    ("alarm2", "narr",   "Шесть утра.", None, None, "alarm"),
    ("mirror2", "mirror", "Чё вялый такой?", None, None, "whoosh"),
    ("mirror2", "me",    "Сессия, брат. Сессия невкусная.", None, "bigboom", None),
    ("cta",    "narr",   "И так шесть лет. Отправь другу-медику, пусть знает, что он не один.", None, None, "whoosh"),
]

GAP_AFTER = 0.12          # пауза между репликами
SFX_PAD = {"boom": 0.35, "bigboom": 0.6}  # доп. пауза после панчлайна


# ---------------------------------------------------------------- audio utils
def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_wav(path):
    with wave.open(path) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        return data.astype(np.float32) / 32768.0


def tts(i, voice, text):
    raw = os.path.join(BUILD, f"line{i:02d}_raw.mp3")
    out = os.path.join(BUILD, f"line{i:02d}_{voice}.wav")
    if not os.path.exists(raw):
        from gtts import gTTS
        gTTS(text, lang="ru").save(raw)
    if not os.path.exists(out):
        pitch, tempo = VOICES[voice]
        af = (f"silenceremove=start_periods=1:start_threshold=-45dB,"
              f"areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
              f"rubberband=pitch={pitch}:tempo={tempo}:formant=preserved,"
              f"highpass=f=80,acompressor=threshold=-18dB:ratio=3,volume=1.6")
        if voice == "mirror":
            af += ",aecho=0.8:0.7:60|120:0.4|0.25"
        if voice == "granny":
            af += ",highpass=f=300,lowpass=f=3400"   # «телефонный» голос
        run(["ffmpeg", "-y", "-i", raw, "-af", af, "-ac", "1", "-ar", str(SR), out])
    return read_wav(out)


def env(n, attack=0.005, release=None):
    t = np.arange(n) / SR
    e = np.minimum(1, t / attack)
    if release:
        e *= np.exp(-t / release)
    return e


def sfx(name):
    rng = np.random.default_rng(7)
    if name in ("boom", "bigboom"):
        dur = 1.4 if name == "bigboom" else 1.0
        n = int(SR * dur); t = np.arange(n) / SR
        f = 40 + 90 * np.exp(-t * 9)
        ph = 2 * np.pi * np.cumsum(f) / SR
        s = np.sin(ph) + 0.4 * np.sin(2 * ph)
        s = np.tanh(3 * s) * env(n, 0.002, 0.45 if name == "bigboom" else 0.3)
        return s * (0.95 if name == "bigboom" else 0.7)
    if name == "whoosh":
        n = int(SR * 0.45); t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        # «прокатывающийся» band-pass через скользящее среднее разной длины
        k = 12
        s = np.convolve(noise, np.ones(k) / k, mode="same")
        e = np.sin(np.pi * t / t[-1]) ** 2
        return 0.35 * s * e
    if name == "alarm":
        n = int(SR * 1.0); t = np.arange(n) / SR
        gate = (np.floor(t * 8) % 2 == 0).astype(np.float32)
        s = np.sign(np.sin(2 * np.pi * 1900 * t)) * 0.18 * gate
        return s * np.exp(-t * 0.8)
    if name == "ring":
        n = int(SR * 1.1); t = np.arange(n) / SR
        trem = (np.sin(2 * np.pi * 20 * t) > 0).astype(np.float32)
        s = (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 480 * t)) * 0.12 * trem
        return s * (t < 0.9)
    raise ValueError(name)


def music(total):
    """Простой лоу-фай луп 92 BPM: бочка, снейр, хэты, бас."""
    bpm = 92; beat = 60 / bpm
    n = int(SR * total); out = np.zeros(n, np.float32)
    rng = np.random.default_rng(1)

    def add(sig, at):
        i = int(at * SR)
        if i >= n: return
        j = min(n, i + len(sig)); out[i:j] += sig[: j - i]

    kn = int(SR * 0.35); kt = np.arange(kn) / SR
    kick = np.sin(2 * np.pi * np.cumsum(50 + 110 * np.exp(-kt * 30)) / SR) * np.exp(-kt * 9)
    sn = int(SR * 0.2); st = np.arange(sn) / SR
    snare = rng.standard_normal(sn) * np.exp(-st * 22) * 0.5
    hn = int(SR * 0.05); hat = rng.standard_normal(hn) * np.exp(-np.arange(hn) / SR * 90) * 0.18
    hat = np.diff(hat, prepend=0)
    bass_notes = [55.0, 55.0, 65.41, 49.0]  # A1 A1 C2 G1
    bar = 4 * beat
    b = 0
    while b * bar < total:
        t0 = b * bar
        for k in range(4):
            if k in (0, 2): add(kick * 0.9, t0 + k * beat)
            if k == 2 and b % 2: add(kick * 0.6, t0 + k * beat + beat / 2)
            if k in (1, 3): add(snare, t0 + k * beat)
            for h in range(2): add(hat, t0 + k * beat + h * beat / 2)
        f = bass_notes[b % 4]
        bn = int(SR * bar); bt = np.arange(bn) / SR
        bass = (np.sin(2 * np.pi * f * bt) + 0.3 * np.sin(4 * np.pi * f * bt)) * 0.28
        bass *= np.minimum(1, bt / 0.02) * np.exp(-bt * 0.6)
        add(bass, t0)
        b += 1
    out = np.tanh(out * 1.2) * 0.16
    fade = int(SR * 1.5)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


# ---------------------------------------------------------------- timeline
def build_timeline():
    items, t = [], 0.35
    prev_scene = None
    for i, (scene, voice, text, shown, after, before) in enumerate(SCRIPT):
        audio = tts(i, voice, text)
        if before:
            items.append(("sfx", before, t))
            t += 0.15 if before == "whoosh" else (0.5 if before in ("alarm", "ring") else 0)
        d = len(audio) / SR
        items.append(("line", dict(i=i, scene=scene, voice=voice, text=shown or text,
                                   start=t, end=t + d, audio=audio,
                                   new_scene=scene != prev_scene, punch=after)))
        t += d
        if after:
            items.append(("sfx", after, t + 0.02))
            t += SFX_PAD[after]
        t += GAP_AFTER
        prev_scene = scene
    return items, t + 1.2


def mix(items, total):
    n = int(SR * total)
    voice = np.zeros(n, np.float32); fx = np.zeros(n, np.float32)
    for kind, a, *rest in items:
        if kind == "line":
            s, sig = int(a["start"] * SR), a["audio"]
            voice[s:s + len(sig)] += sig[: n - s]
        else:
            s = int(rest[0] * SR); sig = sfx(a)
            fx[s:s + len(sig)] += sig[: n - s]
    m = music(total)
    # сайдчейн: музыка тише под голосом
    e = np.abs(voice)
    k = int(SR * 0.15)
    e = np.convolve(e, np.ones(k) / k, mode="same")
    duck = 1 - 0.55 * np.clip(e * 12, 0, 1)
    out = voice * 0.95 + fx + m * duck
    out = np.tanh(out * 1.05) * 0.92
    path = os.path.join(BUILD, "mix.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


# ---------------------------------------------------------------- visuals
_font_cache, _emoji_cache, _bg_cache = {}, {}, {}


def font(path, size):
    key = (path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]


def emoji_img(ch, size):
    key = (ch, size)
    if key not in _emoji_cache:
        f = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
        im = im.crop(im.getbbox())
        r = size / max(im.size)
        _emoji_cache[key] = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    return _emoji_cache[key]


def gradient(scene):
    if scene not in _bg_cache:
        _, _, top, bot = SCENES[scene]
        y = np.linspace(0, 1, H)[:, None, None]
        arr = (np.array(top)[None, None, :] * (1 - y) + np.array(bot)[None, None, :] * y)
        arr = np.repeat(arr, W, axis=1).astype(np.uint8)
        # виньетка
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2)
        arr = (arr * np.clip(1.25 - d * 1.1, 0.35, 1)[..., None]).astype(np.uint8)
        _bg_cache[scene] = Image.fromarray(arr, "RGB")
    return _bg_cache[scene]


def ease_out_back(x):
    x = min(max(x, 0), 1); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def split_words(text):
    """Разбить реплику на «чанки» по 1-4 слова с таймингом слов внутри реплики."""
    words = text.split()
    weights = [len(w) + 2 for w in words]
    tot = sum(weights)
    timings, acc = [], 0
    for w, wt in zip(words, weights):
        timings.append((w, acc / tot, (acc + wt) / tot)); acc += wt
    chunks, cur = [], []
    for item in timings:
        cur.append(item)
        if len(cur) >= 4 or sum(len(x[0]) for x in cur) > 16 or item[0][-1] in ".?!,:—…":
            chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    return chunks


def draw_text_outline(d, xy, text, f, fill, stroke=10, anchor="mm"):
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def wrap_chunk(words, f, maxw, d):
    lines, cur = [], []
    for w in words:
        test = " ".join([x[0] for x in cur + [w]])
        if cur and d.textlength(test, font=f) > maxw:
            lines.append(cur); cur = [w]
        else:
            cur.append(w)
    if cur: lines.append(cur)
    return lines


def render(items, total, audio_path, out_path):
    lines = [a for k, a, *_ in items if k == "line"]
    punches = [(a["end"], a["punch"]) for a in lines if a["punch"]]
    for a in lines:
        a["chunks"] = split_words(a["text"])
    scene_starts = [(a["start"] - 0.25, a["scene"]) for a in lines if a["new_scene"]]

    ff = subprocess.Popen([
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-i", audio_path, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest", "-movflags", "+faststart", out_path],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    nframes = int(total * FPS)
    f_cap = font(FONT_BLACK, 92)
    f_clock = font(FONT_BLACK, 74)
    f_label = font(FONT_XB, 50)
    f_title = font(FONT_BLACK, 84)
    f_small = font(FONT_XB, 40)
    cover = None

    for fi in range(nframes):
        t = fi / FPS
        # текущая сцена
        scene, s_start = scene_starts[0][1], 0
        for st, sc in scene_starts:
            if t >= st: scene, s_start = sc, st
        clock, emo, _, _ = SCENES[scene]
        img = gradient(scene).copy()
        d = ImageDraw.Draw(img)

        # удар/панч: тряска + вспышка
        shake, flash = (0, 0), 0.0
        for pt, kind in punches:
            dt = t - pt
            if 0 <= dt < 0.45:
                amp = (34 if kind == "bigboom" else 18) * (1 - dt / 0.45)
                shake = (int(amp * math.sin(dt * 90)), int(amp * math.cos(dt * 70)))
                flash = max(flash, (1 - dt / 0.45) * (0.5 if kind == "bigboom" else 0.28))

        # эмодзи сцены
        ps = ease_out_back((t - s_start) / 0.35)
        bob = math.sin(t * 3) * 14
        size = int(430 * max(ps, 0.01) * (1.08 if flash else 1))
        em = emoji_img(emo, max(size, 4))
        cx, cy = W // 2 + shake[0], int(H * 0.36 + bob) + shake[1]
        img.paste(em, (cx - em.width // 2, cy - em.height // 2), em)
        if scene in ("pair2", "night", "alarm2"):   # «Zzz» / паника
            zt = (t * 1.2) % 1
            txt = "Z z z" if scene != "alarm2" else "!!!"
            draw_text_outline(d, (W // 2 + 230, int(H * 0.25 - zt * 60)), txt, f_label,
                              (255, 255, 255), 6)

        # часы
        if clock:
            pill_w = 330
            d.rounded_rectangle((W // 2 - pill_w // 2, 150, W // 2 + pill_w // 2, 260), 55,
                                fill=(0, 0, 0))
            d.text((W // 2, 205), clock, font=f_clock, fill=(255, 230, 60), anchor="mm")

        # заголовок в хуке / CTA
        if scene == "hook":
            draw_text_outline(d, (W // 2, 210), "ДЕНЬ СТУДЕНТА", f_title, (255, 255, 255), 10)
            draw_text_outline(d, (W // 2, 310), "МЕДИЦИНСКОГО", f_title, (255, 60, 90), 10)
        if scene == "cta":
            draw_text_outline(d, (W // 2, 200), "ОТПРАВЬ ДРУГУ-", f_title, (255, 255, 255), 10)
            draw_text_outline(d, (W // 2, 300), "МЕДИКУ", f_title,
                              (60, 220, 255), 10)
            draw_text_outline(d, (W // 2, H - 250), "подпишись, пока я ещё живой", f_small,
                              (255, 255, 255), 6)

        # субтитры
        cur = None
        for a in lines:
            if a["start"] - 0.05 <= t <= a["end"] + 0.25:
                cur = a
        if cur:
            dur = cur["end"] - cur["start"]
            p = (t - cur["start"]) / dur if dur > 0 else 1
            chunk = cur["chunks"][-1]
            for ch in cur["chunks"]:
                if p <= ch[-1][2]:
                    chunk = ch; break
            ch_start = chunk[0][1]
            pop = ease_out_back((p - ch_start) * dur / 0.15) if p >= ch_start else 0
            base_y = int(H * 0.64)
            if cur["voice"] in LABELS:
                lab = LABELS[cur["voice"]]
                lw = d.textlength(lab, font=f_label) + 60
                col = LABEL_COLORS[cur["voice"]]
                d.rounded_rectangle((W // 2 - lw / 2, base_y - 150, W // 2 + lw / 2, base_y - 75),
                                    22, fill=col)
                d.text((W // 2, base_y - 112), lab, font=f_label, fill=(0, 0, 0), anchor="mm")
            fsize = int(92 * (0.85 + 0.15 * min(pop, 1.1)))
            fc = font(FONT_BLACK, fsize)
            wl = wrap_chunk(chunk, fc, W - 140, d)
            for li, line in enumerate(wl):
                y = base_y + li * int(fsize * 1.18)
                words = [w[0].upper() for w in line]
                total_w = d.textlength(" ".join(words), font=fc)
                x = W / 2 - total_w / 2
                for (w, ws, we), wu in zip(line, words):
                    active = ws <= p < we or (p >= 1 and (w, ws, we) == chunk[-1])
                    col = (255, 225, 40) if active else (255, 255, 255)
                    d.text((x + shake[0], y + shake[1]), wu, font=fc, fill=col,
                           stroke_width=11, stroke_fill=(0, 0, 0), anchor="lm")
                    x += d.textlength(wu + " ", font=fc)

        # прогресс-бар (удержание)
        d.rectangle((0, 0, int(W * t / total), 12), fill=(255, 225, 40))

        if flash:
            ov = Image.new("RGB", (W, H), (255, 255, 255))
            img = Image.blend(img, ov, flash)

        if cover is None and t >= 0.9:
            cover = img.copy()
        ff.stdin.write(img.tobytes())
        if fi % 150 == 0:
            print(f"  frame {fi}/{nframes}", flush=True)

    ff.stdin.close(); ff.wait()
    return cover


def make_cover():
    img = gradient("pair2").copy(); d = ImageDraw.Draw(img)
    em = emoji_img("🩺", 520)
    img.paste(em, (W // 2 - em.width // 2, int(H * 0.42) - em.height // 2), em)
    f = font(FONT_BLACK, 110)
    draw_text_outline(d, (W // 2, 330), "ДЕНЬ", f, (255, 255, 255), 12)
    draw_text_outline(d, (W // 2, 460), "СТУДЕНТА-МЕДИКА", font(FONT_BLACK, 92), (255, 225, 40), 12)
    draw_text_outline(d, (W // 2, int(H * 0.68)), "«ЧЁ ВЯЛЫЙ ТАКОЙ?»", font(FONT_BLACK, 90),
                      (255, 70, 90), 12)
    draw_text_outline(d, (W // 2, int(H * 0.68) + 120), "досмотри до конца", font(FONT_XB, 56),
                      (255, 255, 255), 8)
    return img


def main():
    print("1/4 TTS + timeline"); items, total = build_timeline()
    print(f"    duration: {total:.1f}s")
    print("2/4 mixing audio"); audio = mix(items, total)
    print("3/4 rendering video")
    out = os.path.join(HERE, "reel.mp4")
    tmp = os.path.join(BUILD, "reel_raw.mp4")
    render(items, total, audio, tmp)
    # громкость под стандарт соцсетей (~-14 LUFS)
    run(["ffmpeg", "-y", "-i", tmp, "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", out])
    print("4/4 cover")
    make_cover().save(os.path.join(HERE, "cover.png"))
    print("done:", out)


if __name__ == "__main__":
    main()
