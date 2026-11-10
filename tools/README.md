# Инструменты сборки

Скрипты, которыми собраны оформленные файлы. Нужны, чтобы следующие предметы выглядели так же.

| Файл | Что делает |
|---|---|
| `diagrams_ventilyaciya.js` | рисует схемы (SVG → PNG через Playwright/Chromium) в `Гигиена_труда/img/` |
| `build_docx.js` | собирает оформленный Word из Markdown-файла с ответами (библиотека `docx`) |
| `fix_docx.py` | постобработка .docx: уникальные id закладок и явный межстрочный интервал |

```bash
node tools/diagrams_ventilyaciya.js "Гигиена_труда/img"
node tools/build_docx.js "Гигиена_труда/Ответы_55-66_Вентиляция.md" "Гигиена_труда/img" /tmp/out.docx
python3 tools/fix_docx.py /tmp/out.docx "Гигиена_труда/Ответы_55-66_Вентиляция.docx"
```
