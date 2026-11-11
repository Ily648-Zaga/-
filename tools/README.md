# Инструменты сборки

Скрипты, которыми собраны оформленные файлы. Нужны, чтобы следующие предметы выглядели так же.

| Файл | Что делает |
|---|---|
| `diagrams_ventilyaciya.js` | рисует схемы (SVG → PNG через Playwright/Chromium) в `Гигиена_труда/img/` |
| `build_docx.js` | собирает оформленный Word из Markdown-файла с ответами (библиотека `docx`) |
| `build_clean_docx.js` | «чистый» Word без оформления: только вопросы и ответы (источник — `tools/sources/*.md`) |
| `fix_docx.py` | постобработка .docx: уникальные id закладок и явный межстрочный интервал |

```bash
# схемы
NODE_PATH=/opt/node-tools/node_modules node tools/diagrams_ventilyaciya.js "Гигиена_труда/img"
# Word по конфигу (+ PDF через LibreOffice)
tools/build.sh tools/configs/ventilyaciya_full.json
# чистый файл ответов (Word + PDF)
NODE_PATH=/opt/node-tools/node_modules node tools/build_clean_docx.js tools/sources/Экспертиза_проекта_вентиляции.md /tmp/raw.docx
python3 tools/fix_docx.py /tmp/raw.docx Гигиена_труда/Экспертиза_проекта_вентиляции_ответы.docx
soffice --headless --convert-to pdf --outdir Гигиена_труда Гигиена_труда/Экспертиза_проекта_вентиляции_ответы.docx
```

Конфиг задаёт: исходный Markdown, обложку, плитки, карту темы, диапазон разделов (`start` / `end`) и, при необходимости, вопросы самопроверки (`selfCheck`).
