"""Озвучка: генерирует реплики (edge-tts), собирает таймлайн и звуковую дорожку."""
import certifi, asyncio, json, os, subprocess, wave, sys
if os.path.exists("/root/.ccr/ca-bundle.crt"):
    certifi.where = lambda: "/root/.ccr/ca-bundle.crt"
import aiohttp
_o = aiohttp.ClientSession.__init__
def _i(self, *a, **k):
    k.setdefault("trust_env", True); _o(self, *a, **k)
aiohttp.ClientSession.__init__ = _i
import edge_tts
import numpy as np

SR, FPS = 44100, 25
B = "build"
RU_M, RU_F, KZ_M = "ru-RU-DmitryNeural", "ru-RU-SvetlanaNeural", "kk-KZ-DauletNeural"
# Кто говорит по-казахски — меняется одной строкой (ключ "kz" -> персонаж в cartoon.html: KZ_CHAR)
V = {
    "narr":  (RU_M, "+1%", "-8Hz"),
    "star":  (RU_F, "+13%", "+0Hz"),
    "ginger":(RU_F, "+15%", "+25Hz"),
    "brown": (RU_F, "+15%", "+42Hz"),
    "cat":   (RU_F, "+11%", "-14Hz"),
    "wavy":  (RU_F, "+19%", "+58Hz"),
    "blond": (RU_M, "+17%", "+18Hz"),
    "glass": (RU_M, "+21%", "+48Hz"),
    "kz":    (KZ_M, "+7%", "+0Hz"),
    "prof":  (RU_M, "+3%", "-30Hz"),
    "hyg":   (RU_F, "+5%", "-30Hz"),
}
# (scene, id, speaker, text, subtitle|None, gap_before)
S = [
 ("title", 1.6, 0.5, [
  ("n1","narr","В некотором царстве, в медицинском государстве, жили-были студенты. И был у них... обычный вторник.",None,0),
 ]),
 ("stairs", 0.5, 0.4, [
  ("n2","narr","Вот они. Серьёзные. Красивые. Невыспавшиеся.",None,0),
  ("a1","star","Так, все на месте? Первая пара — медицина катастроф.",None,.3),
  ("a2","blond","Катастрофа — это моя зачётка.",None,.25),
  ("a3","kz","Мен ұйықтағым келеді.","Я хочу спать.",.3),
  ("a5","glass","Он говорит, что тянется к знаниям.",None,.2),
 ]),
 ("cat", 0.7, 0.5, [
  ("p1","prof","Медицина катастроф. Массовое поступление пострадавших. Кого спасаем первым?",None,0),
  ("p2","blond","Себя!",None,.3),
  ("p3","prof","Формально — верно. Личная безопасность превыше всего.",None,.4),
  ("p4","prof","Практика. Наложите товарищу жгут.",None,.3),
  ("p5","cat","Готово!",None,1.5),
  ("p6","prof","Я просил жгут! Время наложения записали?",None,2.2),
  ("p7","cat","Записали. Вторник.",None,.25),
  ("p8","prof","Газы! Надеть противогазы!",None,.4),
  ("p11","kz","Керегі қотақ...","(непереводимый казахский фольклор)",1.2),
 ]),
 ("buffet", 0.5, 0.5, [
  ("n3","narr","Перемена. Главная зона чрезвычайной ситуации — буфет.",None,0),
  ("b1","wavy","Сосиска в тесте — сто восемьдесят рублей?!",None,.3),
  ("b2","blond","Вот она. Настоящая катастрофа.",None,.3),
  ("b3","kz","Қотақ!","«Дороговато».",.3),
 ]),
 ("hyg", 0.6, 0.5, [
  ("h1","hyg","Гигиена труда. Назовите вредные производственные факторы.",None,0),
  ("h2","ginger","Шум, вибрация, пыль...",None,.25),
  ("h3","glass","...и пары с восьми утра.",None,.15),
  ("h4","hyg","Норма освещённости рабочего места?",None,.4),
  ("h5","brown","Триста люкс!",None,.2),
  ("h6","blond","А у нас в общаге одна лампочка на этаж. Это люкс?",None,.25),
  ("h7","hyg","Это не люкс. Это эконом.",None,.3),
  ("h8","hyg","Теперь измерим шум в аудитории.",None,.4),
  ("h9","hyg","Девяносто пять децибел! Вредные условия труда!",None,1.9),
  ("h12","hyg","Молодой человек! Что такое профессиональное выгорание?",None,.4),
  ("h13","kz","Бұл — мен.","Это — я.",.7),
  ("h14","hyg","Пять.",None,.5),
 ]),
 ("final", 0.8, 3.4, [
  ("n4","narr","Так закончился обычный день. Никто не пострадал. Кроме сосиски.",None,0),
  ("f1","star","Завтра к восьми. Фармакология.",None,.4),
  ("f2","all","Не-е-ет!",None,.3),
  ("f3","kz","Қотақ.","(занавес)",.4),
  ("n5","narr","И жили они долго и счастливо. До самой сессии.",None,.6),
 ]),
]

async def tts(text, voice, out):
    if os.path.exists(out) and os.path.getsize(out) > 0: return
    v, r, p = V[voice]
    for k in range(4):
        try:
            await edge_tts.Communicate(text, v, rate=r, pitch=p).save(out + ".mp3"); break
        except Exception as e:
            print("retry", e); await asyncio.sleep(2)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",out+".mp3","-ac","1","-ar",str(SR),
                    "-af","silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse",
                    out], check=True)

def rd(path):
    w = wave.open(path); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)/32768
    return a

async def main():
    jobs = []
    for sc, lead, tail, lines in S:
        for lid, sp, text, sub, gap in lines:
            if sp == "all":
                for v in ("blond","ginger","wavy","glass","cat"):
                    jobs.append(tts(text, v, f"{B}/{lid}_{v}.wav"))
            else:
                jobs.append(tts(text, sp, f"{B}/{lid}.wav"))
    await asyncio.gather(*jobs)
    t = 0.0; scenes = []; out_lines = []; clips = []
    for sc, lead, tail, lines in S:
        st = t; t += lead
        for lid, sp, text, sub, gap in lines:
            t += gap
            if sp == "all":
                parts = [rd(f"{B}/{lid}_{v}.wav") for v in ("blond","ginger","wavy","glass","cat")]
                n = max(map(len, parts)); a = np.zeros(n, np.float32)
                for i, p in enumerate(parts):
                    o = int(i*0.03*SR) ; m = min(n-o, len(p)); a[o:o+m] += p[:m]*0.55
            else:
                a = rd(f"{B}/{lid}.wav")
            a = a / max(0.3, np.abs(a).max()) * 0.85
            d = len(a)/SR
            nf = int(np.ceil(d*FPS)); hop = SR//FPS
            env = [float(np.sqrt(np.mean(a[i*hop:(i+1)*hop]**2))) if len(a[i*hop:(i+1)*hop]) else 0 for i in range(nf)]
            mx = max(env) or 1
            env = [round(min(1, e/mx*1.3), 2) for e in env]
            out_lines.append(dict(id=lid, sp=sp, text=text, sub=sub, start=round(t,3), end=round(t+d,3), env=env, scene=sc))
            clips.append((t, a)); t += d
        t += tail
        scenes.append(dict(name=sc, start=round(st,3), end=round(t,3)))
    total = t
    voice = np.zeros(int(total*SR)+SR, np.float32)
    for st, a in clips:
        i = int(st*SR); voice[i:i+len(a)] += a
    json.dump(dict(total=round(total,3), fps=FPS, scenes=scenes, lines=out_lines), open(f"{B}/timeline.json","w"), ensure_ascii=False)
    open(f"{B}/timeline.js","w").write("window.TL=" + json.dumps(dict(total=round(total,3), fps=FPS, scenes=scenes, lines=out_lines), ensure_ascii=False) + ";")
    np.save(f"{B}/voice.npy", voice)
    print("total", total); [print(s) for s in scenes]

asyncio.run(main())
