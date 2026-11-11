# Инструменты сборки

Скрипты, которыми собраны оформленные файлы. Нужны, чтобы следующие предметы выглядели так же.

| Файл | Что делает |
|---|---|
| `diagrams_ventilyaciya.js` | рисует схемы (SVG → PNG через Playwright/Chromium) в `Гигиена_труда/img/` |
| `build_docx.js` | собирает оформленный Word из Markdown-файла с ответами (библиотека `docx`) |
| `fix_docx.py` | постобработка .docx: уникальные id закладок и явный межстрочный интервал |

```bash
# схемы
NODE_PATH=/opt/node-tools/node_modules node tools/diagrams_ventilyaciya.js "Гигиена_труда/img"
# Word по конфигу (+ PDF через LibreOffice)
tools/build.sh tools/configs/ventilyaciya_full.json
tools/build.sh tools/configs/ventilyaciya_P1-P8.json --pdf
```

Конфиг задаёт: исходный Markdown, обложку, плитки, карту темы, диапазон разделов (`start` / `end`) и, при необходимости, вопросы самопроверки (`selfCheck`).
