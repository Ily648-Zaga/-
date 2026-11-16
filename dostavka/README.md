# ДОСТАВКА — хоррор-комикс для Instagram Reels

Короткометражный мультфильм-ужастик в стиле комикса: 34,5 с, вертикальный 1080×1920, 30 fps, со звуком.
Концовка стыкуется с началом, поэтому ролик зацикливается без шва.

| Файл | Что это |
| --- | --- |
| `out/dostavka_reel.mp4` | готовый ролик (H.264 + AAC), можно сразу загружать в Reels |
| `out/cover.jpg` | обложка для Reels |
| `index.html`, `film.js` | рисунок (SVG/HTML) и таймлайн анимации; открой `index.html` в браузере для предпросмотра |
| `audio.py` | синтез звуковой дорожки (только numpy, без сэмплов) |
| `render.mjs` | покадровый рендер через headless Chromium (Playwright) |

## Сюжет

03:07 ночи. Ане приходит уведомление: «Курьер: Я у двери. Откройте». Она ничего не заказывала —
а по телевизору как раз говорят о маньяке-«курьере». Стук. В глазке — фигура с термосумкой и улыбкой.
Он пишет, что видит свет телевизора; Аня выключает его. В глазке пусто. Новое уведомление:
«Заказ доставлен. Курьер оставил заказ: ВНУТРИ КВАРТИРЫ».

## Пересборка

```bash
python3 audio.py out/soundtrack.wav
node render.mjs --out /tmp/frames            # 1035 кадров, ~2 мин
node render.mjs --cover --out out
ffmpeg -framerate 30 -i /tmp/frames/f%05d.jpg -i out/soundtrack.wav \
  -c:v libx264 -profile:v high -pix_fmt yuv420p -crf 23 -preset slow \
  -c:a aac -b:a 192k -movflags +faststart -shortest out/dostavka_reel.mp4
```

Нужны Node.js с Playwright (Chromium), Python 3 с numpy и ffmpeg.
Тайминги сцен задаются в `film.js` (функция `timeline`), звуковые события — в `audio.py` (раздел `score`).

Шрифты (Dela Gothic One, Balsamiq Sans, Rubik Wet Paint) распространяются по лицензии SIL OFL 1.1.
