// Builds a designed Word version of the ventilation answers from the Markdown file.
// Usage: node build_docx.js <answers.md> <imgDir> <out.docx>
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  BorderStyle, AlignmentType, HeadingLevel, ImageRun, Header, Footer, PageNumber,
  ExternalHyperlink, InternalHyperlink, Bookmark, LevelFormat, TableLayoutType, VerticalAlign, HeightRule,
} = require('docx');

const [mdPath, imgDir, outPath] = process.argv.slice(2);
const md = fs.readFileSync(mdPath, 'utf8');

// ---------- design tokens ----------
const COL = {
  P: '1D5F7A', PL: 'E6F2F7', A: '2A9D8F', AL: 'E8F6F4', W: 'E76F51', WL: 'FDEEE9',
  V: '6C5CE7', VL: 'F0EEFC', G: '5F6B73', GL: 'F4F6F7', T: '22313A', Y: 'D98E04', YL: 'FFF6E5',
  R: 'C0392B', RL: 'FDECEA', GR: '2E8B57', GRL: 'EAF6EE', LINK: '1D6FA5', GRID: 'D3DEE4', ZEBRA: 'F5F9FB',
};
const FONT = 'Calibri';
const MONO = 'Consolas';
const EMOJI_FONT = 'Segoe UI Emoji';
const CW = 9638; // content width, DXA (A4, 2 cm margins)
const PX_W = 640; // content width in px for images

const NONE = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const noBorders = { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE };
const shade = (fill) => ({ type: ShadingType.CLEAR, fill, color: 'auto' });

// ---------- inline markdown → runs ----------
const EMOJI_RE = /(\p{Extended_Pictographic}️?)/u;
function textRuns(text, o = {}) {
  // splits off emoji so they get an emoji font
  const parts = text.split(new RegExp(EMOJI_RE.source, 'gu')).filter((x) => x !== '');
  return parts.map((part) => {
    const isEmoji = EMOJI_RE.test(part) && part.length <= 3;
    return new TextRun({
      text: part,
      bold: o.bold, italics: o.italics, color: o.color, size: o.size, underline: o.underline,
      font: isEmoji ? EMOJI_FONT : (o.font || undefined),
      shading: o.shading, characterSpacing: o.characterSpacing,
    });
  });
}
const INLINE_RE = /(\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)|(?<![*\p{L}\d])\*(?!\s)([^*]+?)\*(?![*\p{L}\d]))/gu;
function runs(text, base = {}) {
  const out = [];
  let last = 0;
  for (const m of text.matchAll(INLINE_RE)) {
    if (m.index > last) out.push(...textRuns(text.slice(last, m.index), base));
    if (m[2] !== undefined) out.push(...runs(m[2], { ...base, bold: true, color: base.boldColor || base.color }));
    else if (m[3] !== undefined) out.push(...textRuns(m[3], { ...base, font: MONO, color: '0F4C5C', size: base.size ? base.size - 1 : 21, shading: shade('EAF2F5') }));
    else if (m[4] !== undefined) {
      const label = m[4], url = m[5];
      const child = textRuns(label.replace(/\*\*/g, ''), { ...base, color: COL.LINK, underline: {} });
      if (url.startsWith('#')) out.push(new InternalHyperlink({ anchor: 'q' + url.slice(1), children: child }));
      else out.push(new ExternalHyperlink({ link: url, children: child }));
    } else if (m[6] !== undefined) out.push(...runs(m[6], { ...base, italics: true }));
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(...textRuns(text.slice(last), base));
  return out;
}
const plain = (s) => s.replace(/\*\*|`|\*/g, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');

// ---------- block builders ----------
function para(text, o = {}) {
  return new Paragraph({
    children: runs(text, o.run || {}),
    alignment: o.align, indent: o.indent, shading: o.shading, keepNext: o.keepNext,
    spacing: o.spacing || { after: 120, line: 276 },
    numbering: o.numbering, border: o.border, pageBreakBefore: o.pageBreakBefore,
  });
}
const spacer = (after = 80) => new Paragraph({ spacing: { before: 0, after }, children: [new TextRun({ text: '', size: 4 })] });
const isNumbers = (s) => s.includes('🔢');

function bullet(text, level = 0, inCard = false) {
  return para(text.replace(/^🔢\s*/, '🔢 '), {
    numbering: { reference: 'bul', level },
    spacing: { after: inCard ? 60 : 70, line: 268 },
    shading: isNumbers(text) ? shade(COL.VL) : undefined,
  });
}
function numbered(text, instance) {
  return para(text, {
    numbering: { reference: 'num', level: 0, instance },
    spacing: { after: 70, line: 268 },
    shading: isNumbers(text) ? shade(COL.VL) : undefined,
  });
}
function h2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    keepNext: true,
    spacing: { before: 320, after: 140 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: 'BFE0DA', space: 4 } },
    children: runs(text, { color: COL.P, size: 26, bold: true }),
  });
}
function subhead(text) {
  return para(text, { run: { color: COL.T, boldColor: COL.A, size: 23 }, keepNext: true, spacing: { before: 160, after: 80 } });
}

const CALLOUT = {
  sut: { fill: COL.PL, bar: COL.P, title: '📌  СУТЬ ЗА 30 СЕКУНД', tc: COL.P },
  warn: { fill: COL.YL, bar: COL.Y, title: '⚠️  ВАЖНО', tc: 'A86B00' },
  note: { fill: COL.RL, bar: COL.R, title: '❗  ОБРАТИ ВНИМАНИЕ', tc: COL.R },
  tip: { fill: COL.GRL, bar: COL.GR, title: '💡  ЗАПОМИНАЛКА', tc: COL.GR },
  trap: { fill: COL.VL, bar: COL.V, title: '🎯  ПОДВОХ НА ЭКЗАМЕНЕ', tc: '5A4BD6' },
  formula: { fill: 'F2F7F9', bar: COL.A, title: null },
  info: { fill: COL.GL, bar: COL.G, title: null },
};
function card(kind, lines, opts = {}) {
  const k = CALLOUT[kind];
  const children = [];
  const title = opts.title !== undefined ? opts.title : k.title;
  if (title) children.push(new Paragraph({ spacing: { after: 80 }, keepNext: true, children: textRuns(title, { bold: true, color: k.tc, size: 18, characterSpacing: 20 }) }));
  for (const line of lines) {
    if (kind === 'formula') {
      children.push(new Paragraph({ spacing: { after: 40, line: 260 }, children: [new TextRun({ text: line || ' ', font: MONO, size: 21, color: '0F3D4C' })] }));
    } else if (/^- /.test(line)) children.push(bullet(line.slice(2), 0, true));
    else if (line.trim()) children.push(para(line, { spacing: { after: 60, line: 268 }, run: opts.run || {} }));
  }
  return [new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: [CW], layout: TableLayoutType.FIXED, borders: noBorders,
    rows: [new TableRow({ cantSplit: lines.length < 8, children: [new TableCell({
      width: { size: CW, type: WidthType.DXA }, shading: shade(k.fill),
      margins: { top: 140, bottom: 100, left: 260, right: 220 },
      borders: { top: NONE, bottom: NONE, right: NONE, left: { style: BorderStyle.SINGLE, size: 36, color: k.bar } },
      children,
    })] })],
  }), spacer(100)];
}

function mdTable(rowsRaw) {
  const cells = (l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
  const header = cells(rowsRaw[0]);
  const body = rowsRaw.slice(2).map(cells);
  const n = header.length;
  const lens = header.map((_, k) => Math.max(...[header, ...body].map((r) => plain(r[k] || '').length)));
  const weights = lens.map((x) => Math.pow(Math.min(Math.max(x, 5), 70), 0.8));
  const tot = weights.reduce((a, b) => a + b, 0);
  let widths = weights.map((w) => (CW * w) / tot);
  const h0 = plain(header[0]);
  const boldFirst = n >= 2 && !['№', 'Достоинства', 'Местная вытяжная'].includes(h0);
  const size = n >= 3 ? 19 : 20;
  // minimum width = longest unbreakable word, so words are never split mid-word
  const charW = (size / 2) * 0.56 * 20;
  const mins = header.map((_, k) => {
    const words = [header, ...body].flatMap((r) => plain(r[k] || '').split(/[\s/]+/));
    const longest = Math.max(...words.map((w) => w.length), 2);
    return Math.min(longest * charW * (k === 0 && boldFirst ? 1.1 : 1.0) + 260, CW * 0.45);
  });
  for (let pass = 0; pass < 5; pass++) {
    widths = widths.map((w, k) => Math.max(w, mins[k]));
    const excess = widths.reduce((a, b) => a + b, 0) - CW;
    if (excess <= 0.5) break;
    const slack = widths.map((w, k) => Math.max(w - mins[k], 0));
    const totSlack = slack.reduce((a, b) => a + b, 0);
    if (!totSlack) break;
    widths = widths.map((w, k) => w - (excess * slack[k]) / totSlack);
  }
  widths = widths.map((w) => Math.round(w));
  widths[n - 1] += CW - widths.reduce((a, b) => a + b, 0);
  const border = { style: BorderStyle.SINGLE, size: 4, color: COL.GRID };
  const borders = { top: border, bottom: border, left: border, right: border };
  const mkCell = (txt, k, isHead, zebra) => new TableCell({
    width: { size: widths[k], type: WidthType.DXA },
    shading: shade(isHead ? COL.P : (zebra ? COL.ZEBRA : 'FFFFFF')),
    margins: { top: 70, bottom: 70, left: 110, right: 110 },
    verticalAlign: isHead ? VerticalAlign.CENTER : VerticalAlign.TOP,
    borders,
    children: [new Paragraph({
      spacing: { after: 0, line: 252 },
      children: isHead
        ? textRuns(plain(txt), { bold: true, color: 'FFFFFF', size })
        : runs(txt, { size, bold: boldFirst && k === 0 ? true : undefined, color: boldFirst && k === 0 ? COL.P : undefined }),
    })],
  });
  const rows = [new TableRow({ tableHeader: true, cantSplit: true, children: header.map((h, k) => mkCell(h, k, true, false)) })];
  body.forEach((r, ri) => rows.push(new TableRow({ cantSplit: true, children: header.map((_, k) => mkCell(r[k] || '', k, false, ri % 2 === 1)) })));
  return [new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: widths, layout: TableLayoutType.FIXED, rows }), spacer(140)];
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), data: b };
}
function image(name, caption, widthPx = PX_W) {
  const { w, h, data } = pngSize(path.join(imgDir, name));
  const out = [new Paragraph({
    alignment: AlignmentType.CENTER, keepNext: !!caption, spacing: { before: 120, after: caption ? 40 : 160 },
    children: [new ImageRun({ type: 'png', data, transformation: { width: widthPx, height: Math.round((widthPx * h) / w) }, altText: { title: caption || name, description: caption || name, name } })],
  })];
  if (caption) out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: textRuns('Схема: ' + caption, { italics: true, color: COL.G, size: 18 }) }));
  return out;
}

function banner(left, title, anchor, opts = {}) {
  const leftChildren = [];
  if (opts.label) leftChildren.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(opts.label, { bold: true, color: 'A9D6E5', size: 15, characterSpacing: 30 }) }));
  leftChildren.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: textRuns(left, { bold: true, color: 'FFFFFF', size: opts.label ? 60 : 48 }) }));
  const titleRun = runs(title, { bold: true, color: COL.P, size: 27 });
  return [
    new Paragraph({ pageBreakBefore: true, spacing: { before: 0, after: 0 }, children: [new TextRun({ text: '', size: 2 })] }),
    new Table({
      width: { size: CW, type: WidthType.DXA }, columnWidths: [1500, CW - 1500], layout: TableLayoutType.FIXED, borders: noBorders,
      rows: [new TableRow({ cantSplit: true, height: { value: 1100, rule: HeightRule.ATLEAST }, children: [
        new TableCell({ width: { size: 1500, type: WidthType.DXA }, shading: shade(COL.P), verticalAlign: VerticalAlign.CENTER, margins: { top: 120, bottom: 120, left: 80, right: 80 }, borders: { top: NONE, bottom: NONE, left: NONE, right: NONE }, children: leftChildren }),
        new TableCell({ width: { size: CW - 1500, type: WidthType.DXA }, shading: shade(COL.PL), verticalAlign: VerticalAlign.CENTER, margins: { top: 160, bottom: 160, left: 300, right: 240 }, borders: { top: NONE, bottom: NONE, left: NONE, right: NONE }, children: [
          new Paragraph({ heading: HeadingLevel.HEADING_1, spacing: { before: 0, after: 0, line: 270 }, children: anchor ? [new Bookmark({ id: anchor, children: titleRun })] : titleRun }),
        ] }),
      ] })],
    }),
    spacer(200),
  ];
}

// ---------- cover & map ----------
const KEY = {
  55: ['Основы вентиляции', 'санитарно-техническая мера: удаляет и разбавляет вредности, но не устраняет источник'],
  56: ['Механическая вентиляция, её элементы', 'воздух забираем чистым, обрабатываем, выбрасываем очищенным'],
  57: ['Местная вентиляция', 'ловим вредность у источника: чем полнее укрытие, тем эффективнее'],
  58: ['Общеобменная вентиляция, рециркуляция', 'разбавляем до ПДК; удаляем оттуда, куда вредность стремится сама'],
  59: ['Естественная вентиляция', 'движущие силы — тепловой и ветровой напор'],
  60: ['Аэрация, шахты, дефлекторы', 'управляемая естественная вентиляция горячих цехов: летом — низом, зимой — верхом'],
  61: ['Надзор и вентиляционная служба', 'предприятие эксплуатирует, Роспотребнадзор контролирует'],
  63: ['Борьба с влагой', 'греем приток и не даём образоваться конденсату'],
  64: ['Пары и газы, аварийная вентиляция', 'главное — местные отсосы; лёгкое удаляем сверху, тяжёлое снизу'],
  65: ['Пыль и очистка воздуха', 'аспирация + приток сверху вниз + пылеуловители'],
  66: ['Цеха без вредностей, бытовые помещения', 'норма воздуха на человека; в бытовых — от чистого к грязному'],
};

function cover() {
  const out = [];
  const band = new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: [CW], layout: TableLayoutType.FIXED, borders: noBorders,
    rows: [new TableRow({ children: [new TableCell({
      width: { size: CW, type: WidthType.DXA }, shading: shade(COL.P), margins: { top: 420, bottom: 420, left: 480, right: 400 },
      borders: { top: NONE, bottom: NONE, left: NONE, right: NONE },
      children: [
        new Paragraph({ spacing: { after: 160 }, children: textRuns('ГИГИЕНА ТРУДА  ·  6 КУРС МПФ  ·  11 СЕМЕСТР', { bold: true, color: '9FD3E0', size: 18, characterSpacing: 30 }) }),
        new Paragraph({ spacing: { after: 0, line: 240 }, children: textRuns('Вентиляция', { bold: true, color: 'FFFFFF', size: 76 }) }),
        new Paragraph({ spacing: { after: 220 }, children: textRuns('производственных помещений', { color: 'FFFFFF', size: 38 }) }),
        new Paragraph({ spacing: { after: 80 }, children: textRuns('Ответы на экзаменационные вопросы № 55–66', { bold: true, color: 'D6EEF5', size: 26 }) }),
        new Paragraph({ spacing: { after: 0 }, children: textRuns('ОмГМУ · кафедра гигиены труда и профпатологии · зимняя сессия 2026/27', { color: '9FD3E0', size: 18 }) }),
      ],
    })] })],
  });
  out.push(band);
  out.push(...image('cover.png', null));
  // stat tiles
  const tiles = [['11', 'вопросов', COL.P, COL.PL], ['11', 'схем', COL.A, COL.AL], ['22', 'запоминалки и подвоха', COL.GR, COL.GRL], ['25', 'вопросов самопроверки', COL.V, COL.VL]];
  const tw = [2410, 2409, 2410, 2409];
  const white = { style: BorderStyle.SINGLE, size: 36, color: 'FFFFFF' };
  out.push(new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: tw, layout: TableLayoutType.FIXED, borders: noBorders,
    rows: [new TableRow({ children: tiles.map(([num, label, c, l], i) => new TableCell({
      width: { size: tw[i], type: WidthType.DXA }, shading: shade(l), margins: { top: 140, bottom: 140, left: 120, right: 120 },
      borders: { top: white, bottom: white, left: white, right: white },
      children: [
        new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: textRuns(num, { bold: true, color: c, size: 52 }) }),
        new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(label, { color: COL.T, size: 19 }) }),
      ],
    })) })],
  }));
  out.push(spacer(200));
  // legend
  out.push(para('Как читать оформление', { run: { bold: true, color: COL.P, size: 24 }, spacing: { before: 120, after: 100 } }));
  const legend = [
    ['📌 СУТЬ', COL.P, COL.PL, 'главная мысль вопроса — скажи её в первые 30 секунд ответа'],
    ['🔢 ЦИФРЫ', COL.V, COL.VL, 'строки с цифрами, которые нужно выучить, подсвечены сиреневым'],
    ['⚠️ ВАЖНО', 'A86B00', COL.YL, 'лекция или старый учебник расходятся с действующей нормой: назови обе цифры'],
    ['💡 ЗАПОМИНАЛКА', COL.GR, COL.GRL, 'короткая фраза, чтобы тема легла в память'],
    ['🎯 ПОДВОХ', '5A4BD6', COL.VL, 'вопрос, на котором чаще всего «ловят» на экзамене, и ответ на него'],
  ];
  const lw = [2600, CW - 2600];
  const lb = { style: BorderStyle.SINGLE, size: 12, color: 'FFFFFF' };
  out.push(new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: lw, layout: TableLayoutType.FIXED, borders: noBorders,
    rows: legend.map(([tag, c, l, desc]) => new TableRow({ cantSplit: true, children: [
      new TableCell({ width: { size: lw[0], type: WidthType.DXA }, shading: shade(l), margins: { top: 80, bottom: 80, left: 160, right: 100 }, borders: { top: lb, bottom: lb, right: lb, left: { style: BorderStyle.SINGLE, size: 30, color: c } }, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ spacing: { after: 0 }, children: textRuns(tag, { bold: true, color: c, size: 19 }) })] }),
      new TableCell({ width: { size: lw[1], type: WidthType.DXA }, margins: { top: 80, bottom: 80, left: 200, right: 100 }, borders: { top: lb, bottom: lb, left: lb, right: lb }, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ spacing: { after: 0 }, children: textRuns(desc, { size: 20 }) })] }),
    ] })),
  }));
  out.push(spacer(160));
  out.push(...card('note', ['В официальном списке **нет вопроса № 62** (после 61-го сразу идёт 63-й). Уточни на кафедре, не пропущен ли он при печати.']));
  return out;
}

function mapPage() {
  const out = [];
  out.push(new Paragraph({ pageBreakBefore: true, spacing: { after: 160 }, children: textRuns('Как строить ответ на экзамене', { bold: true, color: COL.P, size: 34 }) }));
  const steps = ['Определение', 'Классификация', 'Требования', 'Цифры и нормы', 'Пример'];
  const sc = ['2A9D8F', '258B87', '217981', '1F6B7E', '1D5F7A'];
  const w = [1928, 1927, 1928, 1927, 1928];
  const white = { style: BorderStyle.SINGLE, size: 30, color: 'FFFFFF' };
  out.push(new Table({
    width: { size: CW, type: WidthType.DXA }, columnWidths: w, layout: TableLayoutType.FIXED, borders: noBorders,
    rows: [new TableRow({ children: steps.map((s, i) => new TableCell({
      width: { size: w[i], type: WidthType.DXA }, shading: shade(sc[i]), margins: { top: 140, bottom: 140, left: 80, right: 80 }, verticalAlign: VerticalAlign.CENTER,
      borders: { top: white, bottom: white, left: white, right: white },
      children: [
        new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(String(i + 1), { bold: true, color: 'BFE9E4', size: 30 }) }),
        new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(s, { bold: true, color: 'FFFFFF', size: 20 }) }),
      ],
    })) })],
  }));
  out.push(spacer(200));
  out.push(para('Как работать с этим файлом', { run: { bold: true, color: COL.P, size: 26 }, spacing: { before: 120, after: 100 } }));
  [
    'Прочитай вопрос целиком один раз, внимательно разглядывая схемы.',
    'Закрой текст и перескажи ответ вслух по пяти шагам выше.',
    'Проверь себя по карточкам «Подвох» и по вопросам в конце файла (ответы — на отдельной странице).',
    'Напиши в чат «опроси по 55–66»: я задам вопросы и найду слабые места. Повтор — через 1, 3 и 7 дней.',
  ].forEach((s) => out.push(numbered(s, 900)));
  out.push(spacer(160));
  out.push(para('Карта темы', { run: { bold: true, color: COL.P, size: 26 }, spacing: { before: 120, after: 100 } }));
  const mw = [700, 3500, CW - 4200];
  const gb = { style: BorderStyle.SINGLE, size: 4, color: COL.GRID };
  const borders = { top: gb, bottom: gb, left: gb, right: gb };
  const head = ['№', 'Тема (нажми, чтобы перейти)', 'Главная мысль'];
  const rows = [new TableRow({ tableHeader: true, children: head.map((h, k) => new TableCell({ width: { size: mw[k], type: WidthType.DXA }, shading: shade(COL.P), margins: { top: 70, bottom: 70, left: 110, right: 110 }, borders, children: [new Paragraph({ spacing: { after: 0 }, children: textRuns(h, { bold: true, color: 'FFFFFF', size: 19 }) })] })) })];
  Object.entries(KEY).forEach(([num, [topic, idea]], i) => {
    const fill = i % 2 ? COL.ZEBRA : 'FFFFFF';
    rows.push(new TableRow({ cantSplit: true, children: [
      new TableCell({ width: { size: mw[0], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(num, { bold: true, color: COL.P, size: 22 }) })] }),
      new TableCell({ width: { size: mw[1], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ spacing: { after: 0 }, children: [new InternalHyperlink({ anchor: 'q' + num, children: textRuns(topic, { color: COL.LINK, underline: {}, size: 20, bold: true }) })] })] }),
      new TableCell({ width: { size: mw[2], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ spacing: { after: 0 }, children: textRuns(idea, { size: 19 }) })] }),
    ] }));
  });
  [['🔢', 'Шпаргалка цифр', 'все цифры блока в одной таблице', 'cifry'], ['❓', 'Проверь себя', '25 вопросов, ответы — на отдельной странице', 'samoproverka']].forEach(([ic, topic, idea, a], i) => {
    const fill = (i + 1) % 2 ? COL.ZEBRA : 'FFFFFF';
    rows.push(new TableRow({ cantSplit: true, children: [
      new TableCell({ width: { size: mw[0], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, children: [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: textRuns(ic, { size: 22 }) })] }),
      new TableCell({ width: { size: mw[1], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, children: [new Paragraph({ spacing: { after: 0 }, children: [new InternalHyperlink({ anchor: 'q' + a, children: textRuns(topic, { color: COL.LINK, underline: {}, size: 20, bold: true }) })] })] }),
      new TableCell({ width: { size: mw[2], type: WidthType.DXA }, shading: shade(fill), margins: { top: 60, bottom: 60, left: 110, right: 110 }, borders, children: [new Paragraph({ spacing: { after: 0 }, children: textRuns(idea, { size: 19 }) })] }),
    ] }));
  });
  out.push(new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: mw, layout: TableLayoutType.FIXED, rows }));
  return out;
}

// ---------- body parser ----------
function body() {
  const lines = md.split('\n');
  let i = lines.indexOf('<a id="55"></a>');
  const out = [];
  let anchor = null;
  let numInstance = 0;
  const n = lines.length;
  while (i < n) {
    const line = lines[i];
    const t = line.trim();
    let m;
    if ((m = t.match(/^<a id="([^"]+)"><\/a>$/))) { anchor = 'q' + m[1]; i++; continue; }
    if (t === '' || t === '---') { i++; continue; }
    if (line.startsWith('## ')) {
      const h = line.slice(3).trim();
      if ((m = h.match(/^(\d+)\.\s+(.*)$/))) out.push(...banner(m[1], m[2], anchor, { label: 'ВОПРОС' }));
      else if (h.startsWith('❓')) { i = selfCheck(lines, i + 1, out, anchor); anchor = null; continue; }
      else { const ic = h.split(' ')[0]; out.push(...banner(ic, h.slice(ic.length).trim(), anchor)); }
      anchor = null; i++; continue;
    }
    if (line.startsWith('### ')) { out.push(h2(line.slice(4).trim())); i++; continue; }
    if (t.startsWith('```')) {
      const buf = []; i++;
      while (i < n && !lines[i].trim().startsWith('```')) buf.push(lines[i++]);
      i++;
      out.push(...card('formula', buf));
      continue;
    }
    if (t.startsWith('|')) {
      const buf = [];
      while (i < n && lines[i].trim().startsWith('|')) buf.push(lines[i++].trim());
      out.push(...mdTable(buf));
      continue;
    }
    if (t.startsWith('>')) {
      const buf = [];
      while (i < n && lines[i].trim().startsWith('>')) buf.push(lines[i++].trim().replace(/^>\s?/, ''));
      const first = buf[0];
      if (first.startsWith('💡')) out.push(...card('tip', [first.replace(/^💡\s*\*\*Запоминалка:\*\*\s*/, ''), ...buf.slice(1)]));
      else if (first.startsWith('🎯')) out.push(...card('trap', [first.replace(/^🎯\s*\*\*Подвох на экзамене:\*\*\s*/, ''), ...buf.slice(1)]));
      else if (first.startsWith('⚠️')) out.push(...card('warn', [first.replace(/^⚠️\s*/, ''), ...buf.slice(1)]));
      else if (first.startsWith('❗')) out.push(...card('note', [first.replace(/^❗\s*/, ''), ...buf.slice(1)]));
      else out.push(...card('info', buf, { run: { size: 20, color: COL.G } }));
      continue;
    }
    if ((m = t.match(/^!\[(.*)\]\((.*)\)$/))) { out.push(...image(path.basename(m[2]), m[1])); i++; continue; }
    if ((m = line.match(/^(\s*)- (.*)$/))) { out.push(bullet(m[2], m[1].length >= 2 ? 1 : 0)); i++; continue; }
    if ((m = t.match(/^(\d+)\.\s+(.*)$/)) && !line.startsWith(' ')) {
      if (m[1] === '1') numInstance++;
      out.push(numbered(m[2], numInstance)); i++; continue;
    }
    if (t.startsWith('📌')) { out.push(...card('sut', [t.replace(/^📌\s*\*\*Суть:\*\*\s*/, '')])); i++; continue; }
    if (t.startsWith('⚠️')) { out.push(...card('warn', [t.replace(/^⚠️\s*/, '')])); i++; continue; }
    if (/^\*\*.+:\*\*$/.test(t) || (/^\*\*/.test(t) && /:$/.test(t) && t.length < 150)) { out.push(subhead(t)); i++; continue; }
    if (line.startsWith('   ')) { out.push(para(t, { indent: { left: 440 } })); i++; continue; }
    out.push(para(t, { shading: isNumbers(t) ? shade(COL.VL) : undefined }));
    i++;
  }
  return out;
}

function selfCheck(lines, i, out, anchor) {
  out.push(...banner('❓', 'Проверь себя: 25 вопросов', anchor));
  out.push(...card('info', ['Ответь на каждый вопрос **вслух**, не подглядывая. Отметь: ☐ → ☑, если ответил уверенно. Ответы — на следующей странице. Вопросы с пустым квадратиком повтори завтра.'], { run: { size: 21 } }));
  const qa = [];
  while (i < lines.length && lines[i].trim() !== '---') {
    const t = lines[i].trim();
    let m;
    if ((m = t.match(/^(\d+)\.\s+(.*)$/))) qa.push({ n: m[1], q: m[2], a: '' });
    else if ((m = t.match(/^<details><summary>Ответ<\/summary>(.*)<\/details>$/))) qa[qa.length - 1].a = m[1];
    i++;
  }
  for (const { n, q } of qa) {
    out.push(new Paragraph({
      spacing: { after: 120, line: 268 }, indent: { left: 640, hanging: 640 }, keepLines: true,
      children: [...textRuns('☐  ', { color: COL.V, size: 24 }), ...textRuns(n + '. ', { bold: true, color: COL.V }), ...runs(q)],
    }));
  }
  out.push(new Paragraph({ pageBreakBefore: true, spacing: { after: 160 }, children: textRuns('Ответы для самопроверки', { bold: true, color: COL.P, size: 30 }) }));
  for (const { n, a } of qa) {
    out.push(new Paragraph({
      spacing: { after: 100, line: 260 }, indent: { left: 440, hanging: 440 }, keepLines: true,
      children: [...textRuns(n + '. ', { bold: true, color: COL.A, size: 20 }), ...runs(a, { size: 20 })],
    }));
  }
  return i;
}

// ---------- document ----------
const header = new Header({ children: [new Paragraph({
  alignment: AlignmentType.RIGHT, spacing: { after: 0 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: 'D9E4EA', space: 4 } },
  children: [...textRuns('ГИГИЕНА ТРУДА', { bold: true, color: COL.A, size: 15, characterSpacing: 20 }), ...textRuns('   ·   Вентиляция   ·   вопросы 55–66', { color: '8A9AA5', size: 15 })],
})] });
const footer = new Footer({ children: [new Paragraph({
  alignment: AlignmentType.CENTER,
  children: [new TextRun({ children: [PageNumber.CURRENT], color: COL.P, bold: true, size: 18 }), new TextRun({ text: '  ·  готовимся к сессии', color: 'A0ADB5', size: 15 })],
})] });
const empty = () => new Paragraph({ children: [] });

const doc = new Document({
  creator: 'Подготовка к сессии', title: 'Гигиена труда. Вентиляция: ответы на вопросы 55–66',
  description: 'Ответы на экзаменационные вопросы 55–66 по гигиене труда (вентиляция)',
  styles: {
    default: {
      document: { run: { font: FONT, size: 22, color: COL.T }, paragraph: { spacing: { after: 120, line: 276 } } },
      heading1: { run: { font: FONT, size: 27, bold: true, color: COL.P }, paragraph: { spacing: { before: 0, after: 0 }, keepNext: true } },
      heading2: { run: { font: FONT, size: 26, bold: true, color: COL.P }, paragraph: { spacing: { before: 320, after: 140 }, keepNext: true } },
    },
  },
  numbering: { config: [
    { reference: 'bul', levels: [
      { level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 420, hanging: 280 } }, run: { color: COL.A, bold: true } } },
      { level: 1, format: LevelFormat.BULLET, text: '–', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 840, hanging: 280 } }, run: { color: COL.A } } },
    ] },
    { reference: 'num', levels: [
      { level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 460, hanging: 360 } }, run: { color: COL.P, bold: true } } },
    ] },
  ] },
  sections: [{
    properties: { titlePage: true, page: { size: { width: 11906, height: 16838 }, margin: { top: 1080, right: 1134, bottom: 1000, left: 1134, header: 520, footer: 480 } } },
    headers: { default: header, first: new Header({ children: [empty()] }) },
    footers: { default: footer, first: new Footer({ children: [empty()] }) },
    children: [...cover(), ...mapPage(), ...body()],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log('written', outPath, buf.length); });
