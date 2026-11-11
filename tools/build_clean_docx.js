// Builds a plain, print-friendly Word file (questions + answers only) from a simple Markdown source.
// Usage: node build_clean_docx.js <source.md> <out.docx>
// Supported Markdown: "# title", first plain line = subtitle, "## N. question", "### subheading",
// paragraphs, "- " / "   - " bullets, "1. " numbered lists, pipe tables, ``` code blocks, **bold**, `code`.
const fs = require('fs');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  AlignmentType, HeadingLevel, Footer, PageNumber, LevelFormat, TableLayoutType, VerticalAlign,
} = require('docx');

const [srcPath, outPath] = process.argv.slice(2);
const md = fs.readFileSync(srcPath, 'utf8');

const FONT = 'Times New Roman';
const MONO = 'Consolas';
const INK = '1A1A1A';
const HEAD = '1F3A4D';
const CW = 9638; // A4 with 2 cm margins
const shade = (fill) => ({ type: ShadingType.CLEAR, fill, color: 'auto' });

const INLINE_RE = /(\*\*(.+?)\*\*|`([^`]+)`|(?<![*\p{L}\d])\*(?!\s)([^*]+?)\*(?![*\p{L}\d]))/gu;
function runs(text, base = {}) {
  const out = [];
  let last = 0;
  for (const m of text.matchAll(INLINE_RE)) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    if (m[2] !== undefined) out.push(...runs(m[2], { ...base, bold: true }));
    else if (m[3] !== undefined) out.push(new TextRun({ text: m[3], ...base, font: MONO, size: (base.size || 24) - 2 }));
    else if (m[4] !== undefined) out.push(...runs(m[4], { ...base, italics: true }));
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const plain = (s) => s.replace(/\*\*|`|\*/g, '');
const P = (text, o = {}) => new Paragraph({
  children: runs(text, o.run || {}), alignment: o.align, indent: o.indent, keepNext: o.keepNext,
  numbering: o.numbering, spacing: o.spacing || { after: 100, line: 276, lineRule: 'auto' }, shading: o.shading,
});

function table(rowsRaw) {
  const cells = (l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
  const header = cells(rowsRaw[0]);
  const body = rowsRaw.slice(2).map(cells);
  const n = header.length;
  const size = 21;
  const charW = (size / 2) * 0.6 * 20;
  let widths = header.map((_, k) => Math.pow(Math.min(Math.max(...[header, ...body].map((r) => plain(r[k] || '').length), 5), 70), 0.8));
  const tot = widths.reduce((a, b) => a + b, 0);
  widths = widths.map((w) => (CW * w) / tot);
  const mins = header.map((_, k) => Math.min(Math.max(...[header, ...body].flatMap((r) => plain(r[k] || '').split(/[\s/]+/).map((w) => w.length)), 2) * charW + 240, CW * 0.45));
  for (let pass = 0; pass < 5; pass++) {
    widths = widths.map((w, k) => Math.max(w, mins[k]));
    const excess = widths.reduce((a, b) => a + b, 0) - CW;
    if (excess <= 0.5) break;
    const slack = widths.map((w, k) => Math.max(w - mins[k], 0));
    const ts = slack.reduce((a, b) => a + b, 0);
    if (!ts) break;
    widths = widths.map((w, k) => w - (excess * slack[k]) / ts);
  }
  widths = widths.map(Math.round);
  widths[n - 1] += CW - widths.reduce((a, b) => a + b, 0);
  const b = { style: BorderStyle.SINGLE, size: 4, color: '9AA8B1' };
  const borders = { top: b, bottom: b, left: b, right: b };
  const mk = (txt, k, head) => new TableCell({
    width: { size: widths[k], type: WidthType.DXA }, borders, shading: head ? shade('E6EBEE') : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 }, verticalAlign: head ? VerticalAlign.CENTER : VerticalAlign.TOP,
    children: [new Paragraph({ spacing: { after: 0, line: 252, lineRule: 'auto' }, children: runs(head ? plain(txt) : txt, { size, bold: head ? true : undefined }) })],
  });
  const rows = [new TableRow({ tableHeader: true, cantSplit: true, children: header.map((h, k) => mk(h, k, true)) })];
  body.forEach((r) => rows.push(new TableRow({ cantSplit: true, children: header.map((_, k) => mk(r[k] || '', k, false)) })));
  return [new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: widths, layout: TableLayoutType.FIXED, rows }),
    new Paragraph({ spacing: { after: 120 }, children: [] })];
}

function build() {
  const lines = md.split('\n');
  const out = [];
  let numInstance = 0;
  let i = 0;
  let subtitleDone = false;
  while (i < lines.length) {
    const line = lines[i];
    const t = line.trim();
    let m;
    if (t === '') { i++; continue; }
    if (line.startsWith('# ')) {
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 }, children: [new TextRun({ text: t.slice(2), bold: true, size: 32, color: HEAD })] }));
      i++; continue;
    }
    if (!subtitleDone && !line.startsWith('#')) {
      subtitleDone = true;
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: '9AA8B1', space: 8 } }, children: [new TextRun({ text: t, size: 24, color: '5A6670' })] }));
      i++; continue;
    }
    if (line.startsWith('## ')) {
      out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, keepNext: true, spacing: { before: 360, after: 160 }, children: [new TextRun({ text: t.slice(3), bold: true, size: 28, color: HEAD })] }));
      i++; continue;
    }
    if (line.startsWith('### ')) {
      out.push(new Paragraph({ heading: HeadingLevel.HEADING_2, keepNext: true, spacing: { before: 200, after: 80 }, children: [new TextRun({ text: t.slice(4), bold: true, size: 24, color: HEAD })] }));
      i++; continue;
    }
    if (t.startsWith('```')) {
      const buf = []; i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) buf.push(lines[i++]);
      i++;
      buf.forEach((l, k) => out.push(new Paragraph({ indent: { left: 400 }, shading: shade('F2F4F5'), spacing: { before: k ? 0 : 80, after: k === buf.length - 1 ? 140 : 0 }, children: [new TextRun({ text: l || ' ', font: MONO, size: 21 })] })));
      continue;
    }
    if (t.startsWith('|')) {
      const buf = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) buf.push(lines[i++].trim());
      out.push(...table(buf));
      continue;
    }
    if ((m = line.match(/^(\s*)- (.*)$/))) { out.push(P(m[2], { numbering: { reference: 'bul', level: m[1].length >= 2 ? 1 : 0 }, spacing: { after: 60, line: 268, lineRule: 'auto' } })); i++; continue; }
    if ((m = t.match(/^(\d+)\.\s+(.*)$/)) && !line.startsWith(' ')) {
      if (m[1] === '1') numInstance++;
      out.push(P(m[2], { numbering: { reference: 'num', level: 0, instance: numInstance }, spacing: { after: 60, line: 268, lineRule: 'auto' } }));
      i++; continue;
    }
    if (/^\*\*[^*]+\*\*/.test(t) && /:$/.test(t) && t.length < 150) { out.push(P(t, { keepNext: true, spacing: { before: 120, after: 60, line: 276, lineRule: 'auto' } })); i++; continue; }
    if (line.startsWith('   ')) { out.push(P(t, { indent: { left: 440 } })); i++; continue; }
    out.push(P(t, { align: AlignmentType.JUSTIFIED }));
    i++;
  }
  return out;
}

const doc = new Document({
  creator: 'Подготовка к сессии',
  title: (md.match(/^# (.*)$/m) || [, 'Ответы'])[1],
  styles: {
    default: {
      document: { run: { font: FONT, size: 24, color: INK }, paragraph: { spacing: { after: 100, line: 276, lineRule: 'auto' } } },
      heading1: { run: { font: FONT, size: 28, bold: true, color: HEAD }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true } },
      heading2: { run: { font: FONT, size: 24, bold: true, color: HEAD }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true } },
    },
  },
  numbering: { config: [
    { reference: 'bul', levels: [
      { level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } } } },
      { level: 1, format: LevelFormat.BULLET, text: '–', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 800, hanging: 260 } } } },
    ] },
    { reference: 'num', levels: [
      { level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 440, hanging: 340 } } } },
    ] },
  ] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, right: 1134, bottom: 1134, left: 1134, footer: 500 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 20, color: '5A6670' })] })] }) },
    children: build(),
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log('written', outPath, buf.length); });
