// Renders the schematic diagrams for the ventilation study notes to PNG.
// Usage: node diagrams.js <outDir> [name ...]
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const C = {
  P: '#1D5F7A', PL: '#E6F2F7',
  A: '#2A9D8F', AL: '#E8F6F4',
  W: '#E76F51', WL: '#FDEEE9',
  B: '#3A86C8', BL: '#EAF3FB',
  Y: '#D98E04', YL: '#FFF6E5',
  V: '#6C5CE7', VL: '#F0EEFC',
  G: '#5F6B73', GL: '#F4F6F7',
  R: '#C0392B',
  T: '#22313A',
};

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function t(x, y, s, o = {}) {
  const { size = 14, weight = 'normal', fill = C.T, anchor = 'start', italic = false } = o;
  return `<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}"${italic ? ' font-style="italic"' : ''}>${esc(s)}</text>`;
}
function tl(x, y, lines, o = {}) {
  const lh = o.lh || (o.size || 14) * 1.28;
  return lines.map((s, i) => t(x, y + i * lh, s, o)).join('');
}
function r(x, y, w, h, o = {}) {
  const { fill = '#fff', stroke = 'none', sw = 1.5, rx = 8, dash = '' } = o;
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash ? ` stroke-dasharray="${dash}"` : ''}/>`;
}
function ln(x1, y1, x2, y2, o = {}) {
  const { stroke = C.G, sw = 2, m = '', dash = '', cap = 'round' } = o;
  return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="${cap}"${m ? ` marker-end="url(#${m})"` : ''}${dash ? ` stroke-dasharray="${dash}"` : ''}/>`;
}
function p(d, o = {}) {
  const { stroke = C.G, sw = 2, m = '', fill = 'none', dash = '' } = o;
  return `<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${m ? ` marker-end="url(#${m})"` : ''}${dash ? ` stroke-dasharray="${dash}"` : ''}/>`;
}
const markers = () => {
  const cols = { blue: C.B, orange: C.W, gray: C.G, teal: C.A, prim: C.P, purple: C.V, red: C.R, amber: C.Y };
  let s = '';
  for (const [k, v] of Object.entries(cols)) {
    s += `<marker id="m-${k}" markerUnits="userSpaceOnUse" markerWidth="14" markerHeight="14" refX="11" refY="7" orient="auto"><path d="M0,0 L14,7 L0,14 z" fill="${v}"/></marker>`;
    s += `<marker id="M-${k}" markerUnits="userSpaceOnUse" markerWidth="26" markerHeight="26" refX="20" refY="13" orient="auto"><path d="M0,0 L26,13 L0,26 z" fill="${v}"/></marker>`;
  }
  return s;
};
const wavy = (x, y1, y2, col = C.W, amp = 6) => {
  // vertical wavy rising arrow
  let d = `M${x},${y1}`;
  const n = 4; const step = (y1 - y2) / n;
  for (let i = 0; i < n; i++) {
    const yy = y1 - step * (i + 1);
    d += ` Q${x + (i % 2 ? -amp : amp)},${yy + step / 2} ${x},${yy}`;
  }
  return p(d, { stroke: col, sw: 2.5, m: col === C.W ? 'm-orange' : 'm-gray' });
};
const worker = (x, y, col = C.G) => `<g stroke="${col}" stroke-width="3" stroke-linecap="round" fill="none"><circle cx="${x}" cy="${y}" r="7" fill="${col}"/><line x1="${x}" y1="${y + 8}" x2="${x}" y2="${y + 32}"/><line x1="${x}" y1="${y + 14}" x2="${x - 10}" y2="${y + 24}"/><line x1="${x}" y1="${y + 14}" x2="${x + 10}" y2="${y + 24}"/><line x1="${x}" y1="${y + 32}" x2="${x - 8}" y2="${y + 48}"/><line x1="${x}" y1="${y + 32}" x2="${x + 8}" y2="${y + 48}"/></g>`;
const pill = (x, y, w, h, fill, txt, size = 16) => r(x, y, w, h, { fill, rx: h / 2 }) + t(x + w / 2, y + h / 2 + size * 0.36, txt, { size, weight: 'bold', fill: '#fff', anchor: 'middle' });

const D = {};

// ---------- cover ----------
D.cover = { w: 1000, h: 300, svg: () => {
  let s = r(0, 0, 1000, 300, { fill: C.PL, rx: 0 });
  // wind lines
  for (let i = 0; i < 6; i++) {
    const y = 40 + i * 32;
    s += p(`M${20 + i * 15},${y} C 120,${y - 18} 200,${y + 18} 300,${y}`, { stroke: '#B8D8E6', sw: 2 });
  }
  s += ln(0, 282, 1000, 282, { stroke: '#9DB8C4', sw: 3 });
  // main hall
  s += r(330, 150, 440, 132, { fill: '#FFFFFF', stroke: C.P, sw: 4, rx: 2 });
  s += r(470, 112, 160, 38, { fill: '#FFFFFF', stroke: C.P, sw: 4, rx: 2 });
  // lantern openings
  s += r(474, 120, 14, 22, { fill: C.WL, stroke: C.W, sw: 2, rx: 2 }) + r(612, 120, 14, 22, { fill: C.WL, stroke: C.W, sw: 2, rx: 2 });
  // windows
  for (let i = 0; i < 6; i++) if (i !== 2 && i !== 3) s += r(355 + i * 68, 238, 40, 22, { fill: C.BL, stroke: C.B, sw: 2, rx: 2 });
  for (let i = 0; i < 6; i++) if (i !== 2 && i !== 3) s += r(355 + i * 68, 172, 40, 22, { fill: C.BL, stroke: C.B, sw: 2, rx: 2 });
  // stack
  s += r(800, 70, 26, 212, { fill: '#fff', stroke: C.P, sw: 4, rx: 2 });
  s += `<circle cx="822" cy="52" r="14" fill="#D7E6EC"/><circle cx="842" cy="38" r="18" fill="#E3EEF2"/><circle cx="868" cy="28" r="12" fill="#EDF4F7"/>`;
  // heat source & rising warm air
  s += r(520, 248, 60, 34, { fill: C.W, rx: 4 });
  s += wavy(535, 244, 128) + wavy(565, 244, 128);
  s += p('M488,130 C 460,110 440,100 410,96', { stroke: C.W, sw: 3, m: 'm-orange' });
  s += p('M612,130 C 640,110 660,100 690,96', { stroke: C.W, sw: 3, m: 'm-orange' });
  // fresh air in
  s += ln(200, 250, 325, 250, { stroke: C.B, sw: 4, m: 'm-blue' });
  s += ln(200, 225, 325, 225, { stroke: C.B, sw: 4, m: 'm-blue' });
  // fan icon
  s += `<g transform="translate(150,237)"><circle r="34" fill="#fff" stroke="${C.P}" stroke-width="4"/>`;
  for (let a = 0; a < 3; a++) s += `<ellipse cx="0" cy="-15" rx="8" ry="15" fill="${C.A}" transform="rotate(${a * 120})"/>`;
  s += `<circle r="6" fill="${C.P}"/></g>`;
  s += t(150, 296, 'вентилятор', { size: 13, fill: C.G, anchor: 'middle' });
  s += t(895, 140, 'выброс', { size: 13, fill: C.G }) + t(895, 156, 'с рассеиванием', { size: 13, fill: C.G });
  s += t(380, 100, 'аэрационный фонарь', { size: 13, fill: C.G, anchor: 'end' });
  return s;
} };

// ---------- classification ----------
D.klassifikaciya = { w: 1000, h: 440, svg: () => {
  let s = '';
  s += r(380, 12, 240, 50, { fill: C.P, rx: 25 }) + t(500, 44, 'ВЕНТИЛЯЦИЯ', { size: 22, weight: 'bold', fill: '#fff', anchor: 'middle' });
  const cols = [
    { x: 16, c: C.A, l: C.AL, h: 'По побуждению', cards: [
      ['Естественная', ['• инфильтрация', '• шахты, фрамуги, форточки', '• аэрация (управляемая)']],
      ['Механическая', ['• вентиляторы']],
      ['Смешанная', []] ] },
    { x: 262, c: C.P, l: C.PL, h: 'По принципу действия', cards: [
      ['Приточная', ['подаёт чистый воздух']],
      ['Вытяжная', ['удаляет загрязнённый']],
      ['Приточно-вытяжная', ['с заданным балансом']] ] },
    { x: 508, c: C.W, l: C.WL, h: 'По зоне действия', cards: [
      ['Местная', ['• вытяжная — отсосы', '• приточная — душ,', '   оазис, завеса']],
      ['Общеобменная', ['разбавляет до ПДК']],
      ['Комбинированная', []] ] },
    { x: 754, c: C.Y, l: C.YL, h: 'Особого назначения', cards: [
      ['Аварийная', ['внезапные выбросы']],
      ['Противодымная', ['при пожаре']] ] },
  ];
  const cw = 230;
  s += ln(500, 62, 500, 84, { stroke: C.G, sw: 2 }) + ln(cols[0].x + cw / 2, 84, cols[3].x + cw / 2, 84, { stroke: C.G, sw: 2 });
  for (const col of cols) {
    const cx = col.x + cw / 2;
    s += ln(cx, 84, cx, 102, { stroke: C.G, sw: 2 });
    s += r(col.x, 102, cw, 46, { fill: col.c, rx: 10 }) + t(cx, 131, col.h, { size: 17, weight: 'bold', fill: '#fff', anchor: 'middle' });
    let y = 162;
    for (const [title, lines] of col.cards) {
      const h = 38 + lines.length * 19;
      s += r(col.x, y, cw, h, { fill: col.l, stroke: col.c, sw: 1.5, rx: 8 });
      s += t(col.x + 14, y + 25, title, { size: 16, weight: 'bold', fill: col.c });
      s += tl(col.x + 14, y + 46, lines, { size: 14, lh: 19 });
      y += h + 10;
    }
  }
  return s;
} };

// ---------- thermal head ----------
D.teplovoy_napor = { w: 1000, h: 430, svg: () => {
  let s = `<defs><linearGradient id="gw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FBD9CE"/><stop offset="1" stop-color="#FFF8F4"/></linearGradient></defs>`;
  s += r(0, 0, 600, 430, { fill: C.BL, rx: 0 });
  s += r(130, 50, 340, 330, { fill: 'url(#gw)', rx: 0 });
  // walls with openings (upper 90-125, lower 315-350)
  const wall = (x) => ln(x, 50, x, 90, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(x, 125, x, 315, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(x, 350, x, 380, { stroke: C.T, sw: 7, cap: 'butt' });
  s += wall(130) + wall(470) + ln(126, 50, 474, 50, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(60, 380, 540, 380, { stroke: C.T, sw: 4 });
  // flows
  s += ln(40, 333, 150, 333, { stroke: C.B, sw: 5, m: 'm-blue' }) + ln(560, 333, 450, 333, { stroke: C.B, sw: 5, m: 'm-blue' });
  s += ln(150, 107, 40, 107, { stroke: C.W, sw: 5, m: 'm-orange' }) + ln(450, 107, 560, 107, { stroke: C.W, sw: 5, m: 'm-orange' });
  // heat source + rising air
  s += r(370, 345, 80, 35, { fill: C.W, rx: 4 }) + t(410, 368, 'тепло', { size: 13, weight: 'bold', fill: '#fff', anchor: 'middle' });
  s += wavy(392, 340, 150) + wavy(428, 340, 150);
  // neutral zone
  s += ln(134, 222, 466, 222, { stroke: C.P, sw: 2.5, dash: '10 7' });
  s += r(188, 196, 170, 22, { fill: '#ffffffcc', rx: 4 }) + t(194, 212, 'нейтральная зона: Δp = 0', { size: 14, weight: 'bold', fill: C.P });
  // h dimension
  s += ln(168, 112, 168, 327, { stroke: C.T, sw: 1.5 }) + ln(160, 107, 176, 107, { stroke: C.T, sw: 1.5 }) + ln(160, 333, 176, 333, { stroke: C.T, sw: 1.5 });
  s += r(156, 250, 24, 26, { fill: '#fff', rx: 4 }) + t(168, 269, 'h', { size: 18, weight: 'bold', anchor: 'middle', italic: true });
  // signs
  s += t(192, 150, '+  внутри давление выше', { size: 14, weight: 'bold', fill: C.W });
  s += t(192, 168, '→ воздух выходит', { size: 14, fill: C.W });
  s += t(192, 285, '−  внутри давление ниже', { size: 14, weight: 'bold', fill: C.B });
  s += t(192, 303, '→ воздух входит', { size: 14, fill: C.B });
  s += t(300, 30, 'Снаружи холодно: воздух тяжелее (γн ≈ 1,39 кг/м³ при −20 °C)', { size: 14, fill: C.B, anchor: 'middle', weight: 'bold' });
  s += t(300, 412, 'Внутри тепло: воздух легче (γв ≈ 1,20 кг/м³ при +20 °C)', { size: 14, fill: C.W, anchor: 'middle', weight: 'bold' });
  // right card
  s += r(625, 30, 360, 370, { fill: '#fff', stroke: C.P, sw: 2, rx: 12 });
  s += t(645, 64, 'Тепловой напор', { size: 20, weight: 'bold', fill: C.P });
  s += r(645, 80, 320, 44, { fill: C.PL, rx: 8 }) + t(805, 109, 'H = h · (γн − γв)', { size: 22, weight: 'bold', fill: C.T, anchor: 'middle' });
  s += t(645, 152, 'Пример (лекция): 10 × (1,39 − 1,20)', { size: 15 });
  s += t(645, 172, '= 1,9 кгс/м² ≈ 18,6 Па', { size: 15, weight: 'bold' });
  const bl = [
    ['▲', C.A, 'выше здание — сильнее тяга'],
    ['▲', C.A, 'сильнее мороз — сильнее тяга'],
    ['', C.A, '(зимой напор максимальный)'],
    ['◆', C.P, 'нейтральная зона смещается'],
    ['', C.P, 'к проёмам большей площади'],
    ['▼', C.W, 'летом напор слабее —'],
    ['', C.W, 'главной силой становится ветер'],
  ];
  bl.forEach(([m, col, txt], i) => { s += t(648, 210 + i * 24, m, { size: 14, fill: col, weight: 'bold' }) + t(668, 210 + i * 24, txt, { size: 15 }); });
  s += t(645, 385, '1 кгс/м² = 1 мм вод. ст. ≈ 9,81 Па', { size: 13, fill: C.G, italic: true });
  return s;
} };

// ---------- aeration summer/winter ----------
D.aeraciya = { w: 1000, h: 440, svg: () => {
  let s = '';
  const panel = (px, winter) => {
    let q = r(px, 0, 485, 440, { fill: winter ? C.BL : '#FFF9F2', rx: 14 });
    q += pill(px + 172, 12, 140, 34, winter ? C.B : C.W, winter ? 'ЗИМА' : 'ЛЕТО', 18);
    const L = px + 50, R = px + 435, top = 130, fl = 360;
    // building
    q += r(L, top, R - L, fl - top, { fill: '#fff', rx: 0 });
    const wall = (x) => {
      let w = ln(x, top, x, 185, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(x, 215, x, 305, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(x, 335, x, fl, { stroke: C.T, sw: 7, cap: 'butt' });
      if (winter) w += ln(x, 305, x, 335, { stroke: C.T, sw: 7, cap: 'butt' }) + t(x, 326, '✕', { size: 20, weight: 'bold', fill: C.R, anchor: 'middle' });
      else w += ln(x, 185, x, 215, { stroke: '#9AA5AC', sw: 3, cap: 'butt' });
      return w;
    };
    q += wall(L) + wall(R);
    // roof with lantern
    const lx1 = px + 182, lx2 = px + 302;
    q += ln(L - 4, top, lx1, top, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(lx2, top, R + 4, top, { stroke: C.T, sw: 7, cap: 'butt' });
    q += ln(lx1, top, lx1, 118, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(lx2, top, lx2, 118, { stroke: C.T, sw: 7, cap: 'butt' });
    q += ln(lx1 - 4, 92, lx2 + 4, 92, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(lx1, 92, lx1, 96, { stroke: C.T, sw: 7, cap: 'butt' }) + ln(lx2, 92, lx2, 96, { stroke: C.T, sw: 7, cap: 'butt' });
    // wind shields
    q += ln(lx1 - 30, 84, lx1 - 30, 126, { stroke: C.G, sw: 4 }) + ln(lx2 + 30, 84, lx2 + 30, 126, { stroke: C.G, sw: 4 });
    if (winter) q += ln(lx1, 96, lx1, 118, { stroke: '#9AA5AC', sw: 3, cap: 'butt' });
    q += ln(L - 30, fl, R + 30, fl, { stroke: C.T, sw: 4 });
    // furnace and rising air
    q += r(px + 210, 322, 64, 38, { fill: C.W, rx: 4 }) + t(px + 242, 346, 'печь', { size: 13, weight: 'bold', fill: '#fff', anchor: 'middle' });
    q += wavy(px + 228, 318, 135) + wavy(px + 256, 318, 135);
    if (!winter) q += p(`M${lx1 + 6},108 C ${lx1 - 14},100 ${lx1 - 24},96 ${lx1 - 60},70`, { stroke: C.W, sw: 3.5, m: 'm-orange' });
    q += p(`M${lx2 - 6},108 C ${lx2 + 14},100 ${lx2 + 24},96 ${lx2 + 60},70`, { stroke: C.W, sw: 3.5, m: 'm-orange' });
    q += worker(px + 120, 308) + worker(px + 360, 308);
    // fresh air
    if (!winter) {
      q += ln(px + 6, 320, L + 55, 320, { stroke: C.B, sw: 5, m: 'm-blue' }) + ln(px + 479, 320, R - 55, 320, { stroke: C.B, sw: 5, m: 'm-blue' });
      q += t(L + 12, 296, '≤ 1,8 м', { size: 14, weight: 'bold', fill: C.B });
      q += t(R - 12, 296, '≤ 1,8 м', { size: 14, weight: 'bold', fill: C.B, anchor: 'end' });
    } else {
      q += p(`M${px + 6},200 L${L + 20},200 C ${L + 60},200 ${L + 80},230 ${L + 85},275`, { stroke: C.B, sw: 5, m: 'm-blue' });
      q += p(`M${px + 479},200 L${R - 20},200 C ${R - 60},200 ${R - 80},230 ${R - 85},275`, { stroke: C.B, sw: 5, m: 'm-blue' });
      q += t(L + 12, 178, '≥ 3,2 м (≥ 4 м)', { size: 14, weight: 'bold', fill: C.B });
      q += t(R - 12, 178, '≥ 3,2 м', { size: 14, weight: 'bold', fill: C.B, anchor: 'end' });
    }
    const cap = winter
      ? ['Приток — через ВЕРХНИЕ проёмы: холодный воздух', 'опускается и успевает нагреться. Нижние закрыты.', 'Фонарь приоткрыт с подветренной стороны.']
      : ['Приток — через НИЖНИЕ проёмы прямо', 'в рабочую зону. Фонарь открыт полностью.', 'Ветрозащитные щиты — фонарь «незадуваемый».'];
    q += tl(px + 242, 388, cap, { size: 14, anchor: 'middle', lh: 18 });
    return q;
  };
  s += panel(5, false) + panel(510, true);
  return s;
} };

// ---------- air balance ----------
D.balans = { w: 1000, h: 330, svg: () => {
  let s = '';
  const items = [
    { title: '+  ПОЛОЖИТЕЛЬНЫЙ', col: C.A, sup: 9, ex: 3, door: 'out', l1: 'приток > вытяжки', l2: 'воздух уходит через двери —', l3: 'чужой воздух не заходит', l4: 'чистые, кондиционируемые' },
    { title: '−  ОТРИЦАТЕЛЬНЫЙ', col: C.W, sup: 3, ex: 9, door: 'in', l1: 'вытяжка > притока', l2: 'воздух заходит через двери —', l3: 'вредности не выходят', l4: 'цеха с вредностями, кат. А и Б' },
    { title: '0  НУЛЕВОЙ', col: C.P, sup: 6, ex: 6, door: 'none', l1: 'приток = вытяжке', l2: 'перетекания нет —', l3: 'воздухообмен автономен', l4: 'помещения без вредностей' },
  ];
  items.forEach((it, i) => {
    const px = 8 + i * 333;
    s += r(px, 0, 318, 330, { fill: '#fff', stroke: it.col, sw: 2, rx: 14 });
    s += r(px, 0, 318, 40, { fill: it.col, rx: 14 }) + r(px, 20, 318, 20, { fill: it.col, rx: 0 });
    s += t(px + 159, 27, it.title, { size: 17, weight: 'bold', fill: '#fff', anchor: 'middle' });
    const L = px + 40, R = px + 200, T = 80, B = 200;
    s += r(L, T, R - L, B - T, { fill: C.GL, rx: 0 });
    s += ln(L, T, L, B, { stroke: C.T, sw: 5, cap: 'butt' }) + ln(L, B, R, B, { stroke: C.T, sw: 5, cap: 'butt' });
    s += ln(L, T, px + 70, T, { stroke: C.T, sw: 5, cap: 'butt' }) + ln(px + 100, T, px + 140, T, { stroke: C.T, sw: 5, cap: 'butt' }) + ln(px + 170, T, R, T, { stroke: C.T, sw: 5, cap: 'butt' });
    s += ln(R, T, R, 145, { stroke: C.T, sw: 5, cap: 'butt' }) + ln(R, 185, R, B, { stroke: C.T, sw: 5, cap: 'butt' });
    s += r(R + 6, T, 100, B - T, { fill: 'none', stroke: '#B7C2C8', sw: 1.5, rx: 4, dash: '6 5' });
    s += t(R + 56, T + 18, 'соседнее', { size: 12, fill: C.G, anchor: 'middle' }) + t(R + 56, T + 32, 'помещение', { size: 12, fill: C.G, anchor: 'middle' });
    s += ln(px + 85, 48, px + 85, 120, { stroke: C.B, sw: it.sup, m: it.sup > 6 ? 'M-blue' : 'm-blue' });
    s += ln(px + 155, 130, px + 155, 52, { stroke: C.G, sw: it.ex, m: it.ex > 6 ? 'M-gray' : 'm-gray' });
    s += t(px + 78, 140, 'приток', { size: 12, fill: C.B, anchor: 'middle', weight: 'bold' }) + t(px + 160, 148, 'вытяжка', { size: 12, fill: C.G, anchor: 'middle', weight: 'bold' });
    if (it.door === 'out') s += ln(R - 30, 165, R + 60, 165, { stroke: it.col, sw: 4, m: 'm-teal' });
    if (it.door === 'in') s += ln(R + 60, 165, R - 30, 165, { stroke: it.col, sw: 4, m: 'm-orange' });
    if (it.door === 'none') s += t(R + 30, 172, '=', { size: 26, weight: 'bold', fill: it.col, anchor: 'middle' });
    s += t(px + 159, 232, it.l1, { size: 16, weight: 'bold', fill: it.col, anchor: 'middle' });
    s += t(px + 159, 256, it.l2, { size: 14, anchor: 'middle' }) + t(px + 159, 274, it.l3, { size: 14, anchor: 'middle' });
    s += r(px + 20, 288, 278, 28, { fill: C.GL, rx: 6 }) + t(px + 159, 307, it.l4, { size: 13.5, anchor: 'middle', fill: C.G, weight: 'bold' });
  });
  return s;
} };

// ---------- general ventilation schemes ----------
D.obsheobmen = { w: 1000, h: 330, svg: () => {
  let s = '';
  const items = [
    { title: 'СНИЗУ ВВЕРХ', cap: ['тепло, газы и пары', 'легче воздуха'], col: C.W },
    { title: 'СВЕРХУ ВНИЗ', cap: ['пыль, тяжёлые пары', 'без нагрева'], col: C.G },
    { title: 'КОМБИНИРОВАННАЯ', cap: ['лёгкие и тяжёлые', 'вредности одновременно'], col: C.P },
  ];
  items.forEach((it, i) => {
    const px = 8 + i * 333;
    s += r(px, 0, 318, 330, { fill: '#fff', stroke: '#C9D6DC', sw: 1.5, rx: 14 });
    s += pill(px + 59, 10, 200, 32, it.col, it.title, 15);
    const L = px + 40, R = px + 278, T = 70, B = 250;
    s += r(L, T, R - L, B - T, { fill: C.GL, rx: 0 });
    s += `<rect x="${L}" y="${T}" width="${R - L}" height="${B - T}" fill="none" stroke="${C.T}" stroke-width="5"/>`;
    s += r(L + 3, 190, R - L - 6, 57, { fill: '#E3F1E9', rx: 0 }) + t(L + 8, 244, 'рабочая зона', { size: 11, fill: C.A });
    if (i === 0) {
      s += r(px + 140, 228, 40, 20, { fill: C.W, rx: 3 }) + wavy(px + 152, 224, 100) + wavy(px + 168, 224, 100);
      s += ln(px + 5, 215, L + 55, 215, { stroke: C.B, sw: 5, m: 'm-blue' });
      s += ln(px + 159, 92, px + 159, 50, { stroke: C.G, sw: 5, m: 'm-gray' });
      s += ln(R - 50, 92, R - 50, 50, { stroke: C.G, sw: 5, m: 'm-gray' });
    } else if (i === 1) {
      for (const x of [px + 100, px + 160, px + 220]) s += ln(x, 50, x, 130, { stroke: C.B, sw: 4, m: 'm-blue' }) + r(x - 14, 66, 28, 7, { fill: C.B, rx: 2 });
      s += ln(R - 20, 238, R + 34, 238, { stroke: C.G, sw: 5, m: 'm-gray' });
      for (let k = 0; k < 18; k++) s += `<circle cx="${L + 30 + (k * 37) % 160}" cy="${198 + (k * 13) % 34}" r="2.6" fill="#8D7B68"/>`;
    } else {
      s += ln(px + 5, 215, L + 55, 215, { stroke: C.B, sw: 5, m: 'm-blue' });
      s += r(px + 160, 228, 36, 20, { fill: C.W, rx: 3 }) + wavy(px + 178, 224, 105);
      s += ln(px + 178, 92, px + 178, 50, { stroke: C.G, sw: 5, m: 'm-gray' });
      s += ln(R - 20, 238, R + 34, 238, { stroke: C.G, sw: 5, m: 'm-gray' });
    }
    s += tl(px + 159, 285, it.cap, { size: 15, anchor: 'middle', weight: 'bold', fill: it.col === C.G ? C.T : it.col, lh: 19 });
  });
  return s;
} };

// ---------- local exhaust enclosure scale ----------
D.otsosy = { w: 1000, h: 320, svg: () => {
  let s = '';
  const cards = [
    { title: 'Открытые', ex: ['зонт, бортовой отсос,', 'панель всасывания'] },
    { title: 'Частично укрывающие', ex: ['вытяжной шкаф,', 'окрасочная камера'] },
    { title: 'Полностью, со смотровым окном', ex: ['пескоструйная', 'камера'] },
    { title: 'Закрытые кожухи', ex: ['аспирация дробилок,', 'мельниц, транспортёров'] },
  ];
  const shades = ['#E8F6F4', '#CBEBE6', '#A6DCD4', '#7FCBC0'];
  cards.forEach((c, i) => {
    const x = 8 + i * 248, w = 234;
    s += r(x, 0, w, 236, { fill: shades[i], stroke: C.A, sw: 1.5, rx: 12 });
    const cx = x + w / 2;
    // icons
    if (i === 0) {
      s += `<polygon points="${cx - 60},92 ${cx + 60},92 ${cx + 22},58 ${cx - 22},58" fill="#fff" stroke="${C.P}" stroke-width="3"/>` + r(cx - 10, 22, 20, 36, { fill: '#fff', stroke: C.P, sw: 3, rx: 0 });
      s += r(cx - 50, 128, 100, 22, { fill: C.BL, stroke: C.P, sw: 3, rx: 2 });
      s += wavy(cx - 20, 124, 98, C.W, 5) + wavy(cx + 20, 124, 98, C.W, 5);
    } else if (i === 1) {
      s += r(cx - 55, 40, 110, 110, { fill: '#fff', stroke: C.P, sw: 3, rx: 2 }) + r(cx - 10, 18, 20, 22, { fill: '#fff', stroke: C.P, sw: 3, rx: 0 });
      s += r(cx - 50, 105, 100, 42, { fill: C.BL, stroke: 'none', rx: 0 }) + ln(cx - 52, 103, cx + 52, 103, { stroke: C.P, sw: 4 });
      s += ln(cx - 30, 140, cx - 30, 115, { stroke: C.B, sw: 3, m: 'm-blue' }) + ln(cx + 30, 140, cx + 30, 115, { stroke: C.B, sw: 3, m: 'm-blue' });
    } else if (i === 2) {
      s += r(cx - 60, 40, 120, 110, { fill: '#fff', stroke: C.P, sw: 3, rx: 2 }) + r(cx - 10, 18, 20, 22, { fill: '#fff', stroke: C.P, sw: 3, rx: 0 });
      s += r(cx - 32, 62, 64, 34, { fill: C.BL, stroke: C.B, sw: 2.5, rx: 3 });
      s += `<circle cx="${cx - 30}" cy="128" r="9" fill="none" stroke="${C.P}" stroke-width="2.5"/><circle cx="${cx + 30}" cy="128" r="9" fill="none" stroke="${C.P}" stroke-width="2.5"/>`;
    } else {
      s += r(cx - 60, 40, 120, 110, { fill: '#D6DEE2', stroke: C.P, sw: 3, rx: 2 }) + r(cx - 10, 18, 20, 22, { fill: '#fff', stroke: C.P, sw: 3, rx: 0 });
      for (let k = 0; k < 14; k++) s += `<circle cx="${cx - 45 + (k * 23) % 90}" cy="${60 + (k * 17) % 80}" r="3" fill="#8D7B68"/>`;
    }
    const titleLines = c.title.length > 22 ? ['Полностью укрывающие,', 'со смотровым окном'] : [c.title];
    s += tl(cx, 174, titleLines, { size: 16, weight: 'bold', anchor: 'middle', fill: C.P, lh: 18 });
    s += tl(cx, titleLines.length > 1 ? 212 : 196, c.ex, { size: 13.5, anchor: 'middle', lh: 16 });
  });
  s += `<defs><linearGradient id="gs" x1="0" x2="1"><stop offset="0" stop-color="#BFE5DF"/><stop offset="1" stop-color="${C.A}"/></linearGradient></defs>`;
  s += `<polygon points="10,262 960,262 960,252 992,277 960,302 960,292 10,292" fill="url(#gs)"/>`;
  s += t(490, 283, 'чем полнее укрытие → тем меньше нужно воздуха → тем выше эффективность', { size: 16, weight: 'bold', fill: '#0F3D36', anchor: 'middle' });
  return s;
} };

// ---------- sanitary rooms ----------
D.bytovye = { w: 1000, h: 350, svg: () => {
  let s = '';
  s += `<defs><linearGradient id="gc" x1="0" x2="1"><stop offset="0" stop-color="${C.A}"/><stop offset="1" stop-color="${C.W}"/></linearGradient></defs>`;
  s += `<polygon points="10,14 950,14 950,6 985,24 950,42 950,34 10,34" fill="url(#gc)"/>`;
  s += t(480, 30, 'воздух движется от ЧИСТОГО к ГРЯЗНОМУ и ВЛАЖНОМУ', { size: 15, weight: 'bold', fill: '#fff', anchor: 'middle' });
  const row = [
    { x: 10, w: 140, t: ['ПРИТОК', 'подогретый,', 'в верхнюю зону'], fill: C.BL, st: C.B, tc: C.B },
    { x: 185, w: 190, t: ['Гардеробная', 'домашней одежды', '23 °C'], fill: C.AL, st: C.A, tc: C.A },
    { x: 410, w: 160, t: ['Преддушевая'], fill: '#EEF7F4', st: C.A, tc: C.A },
    { x: 605, w: 175, t: ['Душевая', '25 °C'], fill: C.WL, st: C.W, tc: C.W },
    { x: 815, w: 175, t: ['ВЫТЯЖКА', '75 м³/ч на', '1 душевую сетку'], fill: C.GL, st: C.G, tc: C.G },
  ];
  row.forEach((b, i) => {
    s += r(b.x, 62, b.w, 100, { fill: b.fill, stroke: b.st, sw: 2, rx: 12 });
    const n = b.t.length;
    b.t.forEach((line, k) => { s += t(b.x + b.w / 2, 112 - (n - 1) * 10 + k * 20 + 5, line, { size: k === 0 ? 17 : 14, weight: k === 0 ? 'bold' : 'normal', fill: k === 0 ? b.tc : C.T, anchor: 'middle' }); });
    if (i < row.length - 1) {
      const x1 = b.x + b.w + 3, x2 = row[i + 1].x - 3;
      s += ln(x1, 112, x2, 112, { stroke: C.G, sw: 4, m: 'm-gray' });
    }
  });
  s += t(500, 184, 'между гардеробной, преддушевой и душевой — жалюзийные решётки в верхней части перегородок', { size: 13.5, fill: C.G, anchor: 'middle', italic: true });
  s += t(375, 210, 'Только вытяжка — воздух подтекает из коридора:', { size: 15, weight: 'bold', anchor: 'middle', fill: C.T });
  s += t(891, 210, 'Приток + вытяжка:', { size: 15, weight: 'bold', anchor: 'middle', fill: C.V });
  const low = [
    ['Уборная', '50 м³/ч на унитаз', '25 м³/ч на писсуар'],
    ['Курительная', '10 обменов/ч', ''],
    ['Умывальная', '1 обмен/ч', ''],
    ['Гардеробная спецодежды', 'приток 5 / вытяжка 5 обм/ч', 'отдельно от домашней'],
  ];
  low.forEach((b, i) => {
    const x = 10 + i * 247, w = 232, special = i === 3;
    s += r(x, 222, w, 112, { fill: special ? C.VL : C.GL, stroke: special ? C.V : C.G, sw: 1.5, rx: 10, dash: special ? '' : '' });
    s += t(x + w / 2, 254, b[0], { size: 16, weight: 'bold', fill: special ? C.V : C.T, anchor: 'middle' });
    s += t(x + w / 2, 280, b[1], { size: 14, anchor: 'middle' });
    if (b[2]) s += t(x + w / 2, 300, b[2], { size: 14, anchor: 'middle' });
    if (!special) s += ln(x + w - 26, 330, x + w - 26, 300, { stroke: C.G, sw: 3, m: 'm-gray' });
  });
  return s;
} };

// ---------- dust collectors ----------
D.pyleuloviteli = { w: 1000, h: 400, svg: () => {
  let s = '';
  s += `<defs><linearGradient id="gd" x1="0" x2="1"><stop offset="0" stop-color="#C9D6DC"/><stop offset="1" stop-color="${C.P}"/></linearGradient></defs>`;
  s += `<polygon points="10,12 950,12 950,4 985,22 950,40 950,32 10,32" fill="url(#gd)"/>`;
  s += t(480, 28, 'тоньше улавливаемая пыль · выше эффективность · дороже аппарат', { size: 15, weight: 'bold', fill: '#fff', anchor: 'middle' });
  const groups = { dry: [C.G, '#E9EEF1'], wet: [C.A, C.AL], filt: [C.V, C.VL], el: [C.Y, C.YL] };
  const steps = [
    ['dry', ['Пылеосадочная', 'камера'], '> 50–100 мкм', 'низкая η'],
    ['dry', ['Инерционный', 'пылеуловитель'], '> 20–30 мкм', ''],
    ['dry', ['Циклон'], '> 5–10 мкм', '80–95 %'],
    ['wet', ['Мокрый', '(скруббер Вентури)'], 'до долей мкм', '96–99 %'],
    ['filt', ['Рукавный', 'фильтр'], 'тонкая пыль', '≥ 99 %'],
    ['el', ['Электрофильтр'], '0,01–0,1 мкм', '99–99,9 %'],
  ];
  const base = 330;
  steps.forEach(([g, name, size, eff], i) => {
    const w = 153, x = 10 + i * 163, h = 120 + i * 32, y = base - h;
    const [col, light] = groups[g];
    s += r(x, y, w, h, { fill: light, stroke: col, sw: 2, rx: 10 });
    s += r(x, y, w, 8, { fill: col, rx: 4 });
    s += tl(x + w / 2, y + 34, name, { size: 15.5, weight: 'bold', anchor: 'middle', fill: col === C.G ? C.T : col, lh: 18 });
    const y2 = y + 34 + name.length * 18 + 8;
    s += t(x + w / 2, y2, size, { size: 14, anchor: 'middle' });
    if (eff) s += t(x + w / 2, y2 + 22, eff, { size: 16, weight: 'bold', anchor: 'middle', fill: C.T });
  });
  const leg = [['dry', 'сухие механические'], ['wet', 'мокрые'], ['filt', 'фильтры'], ['el', 'электрические']];
  leg.forEach(([g, label], i) => {
    const x = 20 + i * 200;
    s += r(x, 352, 22, 22, { fill: groups[g][1], stroke: groups[g][0], sw: 2, rx: 4 }) + t(x + 30, 369, label, { size: 14 });
  });
  s += t(990, 369, 'цифры ориентировочные', { size: 12.5, fill: C.G, anchor: 'end', italic: true });
  return s;
} };

// ---------- fans ----------
D.ventilyatory = { w: 1000, h: 330, svg: () => {
  let s = '';
  // axial
  s += r(5, 0, 488, 330, { fill: C.AL, stroke: C.A, sw: 2, rx: 14 });
  s += t(249, 34, 'ОСЕВОЙ', { size: 20, weight: 'bold', fill: C.A, anchor: 'middle' });
  s += r(170, 70, 160, 110, { fill: '#fff', stroke: C.P, sw: 4, rx: 6 });
  s += ln(250, 78, 250, 172, { stroke: C.P, sw: 3 });
  s += `<ellipse cx="250" cy="102" rx="10" ry="24" fill="${C.A}" transform="rotate(25 250 102)"/><ellipse cx="250" cy="148" rx="10" ry="24" fill="${C.A}" transform="rotate(-25 250 148)"/><circle cx="250" cy="125" r="9" fill="${C.P}"/>`;
  s += ln(60, 105, 160, 105, { stroke: C.B, sw: 5, m: 'm-blue' }) + ln(60, 145, 160, 145, { stroke: C.B, sw: 5, m: 'm-blue' });
  s += ln(340, 105, 440, 105, { stroke: C.B, sw: 5, m: 'm-blue' }) + ln(340, 145, 440, 145, { stroke: C.B, sw: 5, m: 'm-blue' });
  s += t(249, 210, 'воздух идёт вдоль оси колеса', { size: 15, anchor: 'middle', italic: true });
  s += tl(40, 245, ['▸ давление до 40 кгс/м² (≈ 400 Па)', '▸ реверсивный, компактный', '▸ без длинных воздуховодов: стены, окна, крыша'], { size: 15, lh: 24 });
  // centrifugal
  s += r(507, 0, 488, 330, { fill: C.PL, stroke: C.P, sw: 2, rx: 14 });
  s += t(751, 34, 'ЦЕНТРОБЕЖНЫЙ (РАДИАЛЬНЫЙ)', { size: 20, weight: 'bold', fill: C.P, anchor: 'middle' });
  const cx = 715, cy = 128;
  let d = '';
  for (let k = 0; k <= 60; k++) {
    const a = (-90 + k * 5.2) * Math.PI / 180; const rr = 46 + k * 0.42;
    d += (k ? ' L' : 'M') + (cx + rr * Math.cos(a)).toFixed(1) + ',' + (cy + rr * Math.sin(a)).toFixed(1);
  }
  const aEnd = (-90 + 60 * 5.2) * Math.PI / 180; const rEnd = 46 + 60 * 0.42;
  const ex = cx + rEnd * Math.cos(aEnd), ey = cy + rEnd * Math.sin(aEnd);
  s += `<g transform="rotate(90 ${cx} ${cy})">` + p(d + ` L${ex.toFixed(1)},${(cy - 60).toFixed(1)}`, { stroke: C.P, sw: 4, fill: '#fff' }) + ln(cx, cy - 46, cx + 2, cy - 60, { stroke: C.P, sw: 4 }) + '</g>';
  s += `<circle cx="${cx}" cy="${cy}" r="34" fill="#fff" stroke="${C.P}" stroke-width="2.5"/>`;
  for (let k = 0; k < 10; k++) { const a = k * 36 * Math.PI / 180; s += ln(cx + 14 * Math.cos(a), cy + 14 * Math.sin(a), cx + 32 * Math.cos(a + 0.35), cy + 32 * Math.sin(a + 0.35), { stroke: C.A, sw: 3 }); }
  s += `<circle cx="${cx}" cy="${cy}" r="12" fill="${C.BL}" stroke="${C.B}" stroke-width="2"/><circle cx="${cx}" cy="${cy}" r="3" fill="${C.B}"/>`;
  s += ln(610, 175, cx - 12, cy + 8, { stroke: C.B, sw: 4, m: 'm-blue' });
  s += t(600, 196, 'вход по оси', { size: 13, fill: C.B });
  s += ln(cx + 66, cy - 26, cx + 130, cy - 26, { stroke: C.B, sw: 5, m: 'm-blue' });
  s += t(cx + 72, cy + 2, 'выход по радиусу', { size: 13, fill: C.B });
  s += t(751, 210, 'спиральный кожух («улитка»)', { size: 15, anchor: 'middle', italic: true });
  s += tl(540, 245, ['▸ НД ≤ 100 · СД ≤ 300 · П ≤ 600 · ВД ≤ 1500 кгс/м²', '▸ работает на длинные сети с фильтрами', '▸ местные отсосы, пылеудаление'], { size: 15, lh: 24 });
  return s;
} };

// ---------- unit composition ----------
D.ustanovka = { w: 1000, h: 300, svg: () => {
  let s = '';
  const rowDraw = (y, label, col, light, chips) => {
    let q = pill(5, y + 16, 118, 34, col, label, 14);
    const gap = 16, x0 = 140, w = (990 - x0 - gap * (chips.length - 1)) / chips.length;
    chips.forEach((c, i) => {
      const x = x0 + i * (w + gap);
      q += r(x, y, w, 66, { fill: light, stroke: col, sw: 1.8, rx: 10 });
      q += tl(x + w / 2, y + (c.length > 1 ? 28 : 38), c, { size: c.length > 1 ? 13.5 : 14.5, anchor: 'middle', weight: 'bold', lh: 17 });
      if (i < chips.length - 1) q += ln(x + w + 1, y + 33, x + w + gap - 1, y + 33, { stroke: col, sw: 3, m: col === C.B ? 'm-blue' : 'm-orange' });
    });
    return q;
  };
  s += rowDraw(20, 'ПРИТОЧНАЯ', C.B, C.BL, [['Воздухо-', 'заборник'], ['Фильтр'], ['Калорифер'], ['Вентилятор'], ['Шумо-', 'глушитель'], ['Воздуховоды'], ['Патрубки →', 'помещение']]);
  s += rowDraw(150, 'ВЫТЯЖНАЯ', C.W, C.WL, [['Отсос /', 'решётка'], ['Воздуховоды'], ['Очистка', '(до вентил.)'], ['Вентилятор'], ['Шахта /', 'труба'], ['Атмосфера', '(рассеивание)']]);
  s += t(500, 112, 'наружный воздух не выше ПДК атм. воздуха → в приточном ≤ 30 % ПДК рабочей зоны', { size: 14, anchor: 'middle', fill: C.B, italic: true });
  s += t(500, 243, 'выброс: не ближе 10 м от воздухозабора (или на 6 м выше); вещества 1–2 класса — вертикально вверх, без зонтов', { size: 14, anchor: 'middle', fill: C.W, italic: true });
  s += r(250, 260, 500, 32, { fill: C.GL, rx: 8 }) + t(500, 282, 'вентилятор + электродвигатель стоят в вентиляционной камере', { size: 14, anchor: 'middle', fill: C.G });
  return s;
} };


// ---------- project evaluation flow ----------
D.ekspertiza = { w: 1000, h: 455, svg: () => {
  let s = '';
  const phase = {
    src: [C.B, C.BL, 'исходные данные'],
    sol: [C.A, C.AL, 'проектные решения'],
    air: [C.W, C.WL, 'связь с атмосферой'],
    spec: [C.V, C.VL, 'особые системы'],
    end: [C.P, C.P, 'вывод'],
  };
  const steps = [
    ['src', ['Общие сведения,', 'материалы проекта']],
    ['src', ['Технология и вредности:', 'что, сколько, где, ПДК']],
    ['src', ['Здание, климат,', 'категории помещений']],
    ['sol', ['Принятые системы', 'вентиляции']],
    ['sol', ['Местные отсосы', 'у всех источников?']],
    ['sol', ['Расчёт воздухообмена', 'по вредностям']],
    ['sol', ['Воздухораспределение', 'и воздушный баланс']],
    ['air', ['Забор и выброс,', 'очистка воздуха']],
    ['air', ['Рециркуляция:', 'допустима ли?']],
    ['spec', ['Аварийная, душ,', 'завесы, шлюзы']],
    ['spec', ['Бытовые помещения,', 'шум и вибрация']],
    ['end', ['ЗАКЛЮЧЕНИЕ', 'соответствует / нет']],
  ];
  const w = 216, h = 96, gap = 42, rowY = [8, 143, 278];
  const pos = (i) => {
    const row = Math.floor(i / 4), k = i % 4;
    const col = row === 1 ? 3 - k : k;
    return { x: 5 + col * (w + gap), y: rowY[row], row };
  };
  steps.forEach(([ph, lines], i) => {
    const { x, y } = pos(i);
    const [col, light] = phase[ph];
    const end = ph === 'end';
    s += r(x, y, w, h, { fill: light, stroke: col, sw: 2, rx: 12 });
    s += `<circle cx="${x + 26}" cy="${y + 26}" r="16" fill="${end ? '#fff' : col}"/>`;
    s += t(x + 26, y + 32, String(i + 1), { size: 15, weight: 'bold', fill: end ? C.P : '#fff', anchor: 'middle' });
    s += tl(x + 50, y + 34, lines, { size: 15, weight: 'bold', fill: end ? '#fff' : C.T, lh: 21 });
    if (i < steps.length - 1) {
      const a = pos(i), b = pos(i + 1);
      if (a.row === b.row) {
        const dir = b.x > a.x ? 1 : -1;
        const x1 = dir > 0 ? a.x + w + 4 : a.x - 4, x2 = dir > 0 ? b.x - 4 : b.x + w + 4;
        s += ln(x1, a.y + h / 2, x2, a.y + h / 2, { stroke: C.G, sw: 3, m: 'm-gray' });
      } else {
        s += ln(a.x + w / 2, a.y + h + 4, b.x + w / 2, b.y - 4, { stroke: C.G, sw: 3, m: 'm-gray' });
      }
    }
  });
  Object.values(phase).forEach(([col, light, label], i) => {
    const x = 10 + i * 196;
    s += r(x, 412, 24, 24, { fill: label === 'вывод' ? C.P : light, stroke: col, sw: 2, rx: 5 }) + t(x + 32, 430, label, { size: 15 });
  });
  return s;
} };

// ---------- structure of the conclusion ----------
D.zaklyuchenie = { w: 1000, h: 470, svg: () => {
  let s = '';
  // sheet
  s += r(36, 18, 520, 440, { fill: '#E3E9EC', rx: 6 });
  s += `<path d="M28,10 L500,10 L548,58 L548,448 L28,448 Z" fill="#fff" stroke="#B8C5CC" stroke-width="2"/>`;
  s += `<path d="M500,10 L500,58 L548,58 Z" fill="#E3E9EC" stroke="#B8C5CC" stroke-width="2"/>`;
  s += t(288, 48, 'ЭКСПЕРТНОЕ ЗАКЛЮЧЕНИЕ', { size: 18, weight: 'bold', fill: C.P, anchor: 'middle' });
  s += t(288, 70, 'по проекту вентиляции производственных помещений', { size: 13.5, fill: C.G, anchor: 'middle' });
  const secs = [
    [C.B, 'Вводная часть: объект, заказчик, материалы, нормы'],
    [C.B, 'Санитарная характеристика объекта и вредностей'],
    [C.A, 'Оценка решений по вентиляции (по схеме П1)'],
    [C.W, 'Нарушения — каждое со ссылкой на пункт нормы'],
    [C.Y, 'Требования (предложения) по доработке проекта'],
    [C.P, 'ВЫВОД: соответствует / не соответствует'],
    [C.G, 'Дата, должность, Ф. И. О., подпись, печать'],
  ];
  secs.forEach(([col, label], i) => {
    const y = 92 + i * 50;
    const strong = i === 5;
    s += r(52, y, 476, 40, { fill: strong ? col : '#F7FAFB', stroke: col, sw: 1.8, rx: 7 });
    s += `<circle cx="74" cy="${y + 20}" r="12" fill="${strong ? '#fff' : col}"/>` + t(74, y + 25, String(i + 1), { size: 13, weight: 'bold', fill: strong ? col : '#fff', anchor: 'middle' });
    s += t(96, y + 26, label, { size: 14.5, weight: strong ? 'bold' : 'normal', fill: strong ? '#fff' : C.T });
  });
  // good vs bad remark
  s += t(780, 40, 'Как писать замечание', { size: 19, weight: 'bold', fill: C.P, anchor: 'middle' });
  s += r(590, 60, 390, 128, { fill: '#FDECEA', stroke: C.R, sw: 2, rx: 12 });
  s += t(610, 92, '✗  Плохо', { size: 17, weight: 'bold', fill: C.R });
  s += tl(610, 122, ['«Вентиляция цеха не соответствует', 'санитарным нормам»', '— непонятно, что исправлять'], { size: 15, lh: 21 });
  s += r(590, 206, 390, 240, { fill: '#EAF6EE', stroke: '#2E8B57', sw: 2, rx: 12 });
  s += t(610, 238, '✓  Хорошо', { size: 17, weight: 'bold', fill: '#2E8B57' });
  s += tl(610, 268, ['«Пары растворителя тяжелее воздуха,', 'а удаление предусмотрено только', 'из верхней зоны — нарушение', 'СП 60.13330.2020, п. 7.3.16.', 'Предусмотреть удаление воздуха', 'из нижней зоны (до 0,3 м от пола)»'], { size: 15, lh: 22 });
  s += t(610, 432, 'факт → пункт нормы → что сделать', { size: 14, weight: 'bold', fill: '#2E8B57' });
  return s;
} };

(async () => {
  const outDir = process.argv[2];
  const only = process.argv.slice(3);
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  for (const [name, d] of Object.entries(D)) {
    if (only.length && !only.includes(name)) continue;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${d.w}" height="${d.h}" viewBox="0 0 ${d.w} ${d.h}"><style>text{font-family:Carlito,'Liberation Sans','DejaVu Sans',sans-serif}</style><defs>${markers()}</defs><rect width="100%" height="100%" fill="#fff"/>${d.svg()}</svg>`;
    await page.setViewportSize({ width: d.w, height: d.h });
    await page.setContent(`<html><body style="margin:0;background:#fff">${svg}</body></html>`);
    await page.locator('svg').screenshot({ path: path.join(outDir, name + '.png') });
    console.log('ok', name);
  }
  await browser.close();
})();
