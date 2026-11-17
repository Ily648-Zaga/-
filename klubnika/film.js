/* «Фруктовый мед», 1 серия — a fruit telenovela. The episode is laid out by plan.py (cues.js): shots, voice-line
   times and lip-flap envelopes. Everything on screen is a pure function of time: seek(t). */
const FPS = 30, CUES = window.CUES, DUR = CUES.dur, L = CUES.lines, M = CUES.marks;
/* strawberry(), banana(), kiwi(), tear(), sweat() and INK come from chars.js */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), lerp = (a, b, p) => a + (b - a) * p;
const h = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const ease = { lin: p => p, in: p => p * p * p, out: p => 1 - Math.pow(1 - p, 3), io: p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2,
  back: p => { const c = 2.4; return 1 + (c + 1) * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2); }, step: p => p < 1 ? 0 : 1 };
const shotOf = id => CUES.shots.find(s => s.id === id);

/* ---------------- staging ---------------- */
const bg = (id, k = 1, x = 0, y = 0, blur = false) => `<g ${blur ? 'filter="url(#blurBg)"' : ''}><g transform="translate(${x} ${y}) scale(${k})"><use href="#${id}"/></g></g>`;
const FRONT_CU = bg('bgFront', 1.7, -378, -170, true), BACK_CU = bg('bgBack', 1.6, -330, -260, true);
const at = (x, y, k, html, cls = '') => `<g transform="translate(${x} ${y}) scale(${k})"><g class="act tf ${cls}">${html}</g></g>`;
const svg = inner => `<svg viewBox="0 0 1080 1920"><g class="cam" style="transform-box:view-box;transform-origin:540px 900px">${inner}</g></svg>`;
function burst(cx, cy, n, R, c1, c2) {
  let s = `<rect x="-200" y="-200" width="1500" height="2400" fill="${c1}"/><g class="rays tf" style="transform-box:view-box;transform-origin:${cx}px ${cy}px" fill="${c2}">`;
  for (let i = 0; i < n; i++) { const a0 = i / n * Math.PI * 2, a1 = a0 + Math.PI / n * .9; s += `<path d="M${cx} ${cy} L${cx + R * Math.cos(a0)} ${cy + R * Math.sin(a0)} L${cx + R * Math.cos(a1)} ${cy + R * Math.sin(a1)}Z"/>`; }
  return s + '</g>';
}
const star = (x, y, r, c = '#fff') => `<path class="spark tf" d="M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r}Z" fill="${c}"/>`;
const heart = (x, y, k, c = '#e6233c') => `<g transform="translate(${x} ${y}) scale(${k})"><path class="heart tf" d="M0 18 C-40 -14 -22 -44 0 -22 C22 -44 40 -14 0 18Z" fill="${c}" stroke="${INK}" stroke-width="4"/></g>`;

function build() {
  let seeds = '';
  for (let i = 0; i < 18; i++) { const a = i / 18 * Math.PI * 2; seeds += `<ellipse cx="${800 + 78 * Math.cos(a)}" cy="${500 + 78 * Math.sin(a)}" rx="5" ry="10" transform="rotate(${a * 180 / Math.PI + 90} ${800 + 78 * Math.cos(a)} ${500 + 78 * Math.sin(a)})"/>`; }
  $('#kseeds').innerHTML = seeds;
  const pointer = `<path d="M236 -36 L438 -168" stroke="${INK}" stroke-width="16" stroke-linecap="round"/><path d="M236 -36 L438 -168" stroke="#d59a5a" stroke-width="8" stroke-linecap="round"/>`;
  const ticket = `<g transform="translate(-300 96) rotate(-14)"><rect x="-64" y="-92" width="128" height="160" rx="8" fill="#fff" stroke="${INK}" stroke-width="6"/><text x="0" y="-40" text-anchor="middle" font-size="34" fill="${INK}">№13</text><path d="M-40 -8 h80 M-40 16 h80 M-40 40 h50" stroke="#9fb0b8" stroke-width="6" stroke-linecap="round"/></g>`;
  const vein = `<g transform="translate(96 -262) scale(1.5)" fill="none" stroke="#e6233c" stroke-width="7" stroke-linecap="round"><path d="M-14 -4 q10 0 10 -10 M4 -14 q0 10 10 10 M14 4 q-10 0 -10 10 M-4 14 q0 -10 -10 -10"/></g>`;
  const streams = `<g class="cry">${tear(-80, -8, 1)}${tear(80, -8, 1)}${tear(-80, -8, .8)}${tear(80, -8, .8)}</g>`;
  const hanky = `<g transform="translate(-58 -112) rotate(12)"><path d="M-34 -30 L34 -26 L30 34 L-2 20 L-30 36Z" fill="#fff" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/></g>`;
  const scenes = {
    A: svg(bg('bgFront') + at(300, 1010, .92, banana({ brow: [-.45, 0], mouth: 'flat', armL: [-190, 170], armR: [236, -36], extra: pointer }), 'pB') + '<use href="#desk"/>' +
      at(775, 1165, .8, strawberry({ legs: true, brow: [.6, 0], mouth: 'wobble', armL: [-296, 120], armR: [286, 150], extra: sweat(176, -150) + ticket }), 'pS')),
    C1: svg(FRONT_CU + at(540, 1010, 1.75, strawberry({ brow: [.9, 0], mouth: 'wobble', extra: sweat(178, -150) + sweat(-196, -112, .8) }), 'pS')),
    B1: svg(FRONT_CU + at(560, 1180, 2.1, banana({ brow: [-.6, 0], mouth: 'flat', armR: [146, -150] }), 'pB')),
    C2: svg(FRONT_CU + at(540, 1060, 1.6, strawberry({ look: [-12, -16], brow: [.3, 0], mouth: 'flat', armR: [112, 116] }), 'pS')) +
      ['🔊|ШУМ', '〰️|ВИБРАЦИЯ', '☁️|ПЫЛЬ', '📝|ПЕРЕСДАЧИ'].map((w, i) => `<div class="ico" id="ico${i}" data-r="${[-5, 3, -3, 5][i]}" style="position:absolute;left:${[60, 560, 60, 500][i]}px;top:${[400, 400, 560, 560][i]}px;background:#2f6f55;border:7px solid #fff;outline:6px solid ${INK};border-radius:22px;padding:12px 26px 16px;color:#fff;font:700 54px/1 Bals,'Noto Color Emoji',sans-serif;white-space:nowrap">${w.replace('|', ' ')}</div>`).join(''),
    B2: svg(burst(480, 900, 18, 2400, '#ffb3a8', '#ff8f80') + at(450, 1250, 2.05, banana({ brow: [-1, 0], squash: .78, mouth: 'frown', extra: vein }), 'pB')),
    C3: svg(FRONT_CU + at(540, 1040, 1.75, strawberry({ brow: [1.1, 0], squash: .5, open: .95, extra: streams }), 'pS')),
    D1: svg(bg('bgBack') + at(540, 1150, 1.25, kiwi({ lid: .35, brow: [-.25, 0], mouth: 'flat', armL: [-250, 170], armR: [250, 170] }), 'pK') + '<use href="#sdesk"/>'),
    E: `<svg viewBox="0 0 1080 1920">
        <svg class="band" id="bd0" x="0" y="0" width="1080" height="640" viewBox="0 280 1080 640" overflow="hidden"><g class="bandg tf">${burst(540, 600, 16, 1600, '#ff9fb0', '#ff7a90') + at(540, 716, .95, strawberry({ brow: [.7, -10], squash: 1.12, open: 1 }), 'pS')}</g></svg>
        <svg class="band" id="bd1" x="0" y="640" width="1080" height="640" viewBox="0 380 1080 640" overflow="hidden"><g class="bandg tf">${burst(540, 700, 16, 1600, '#ffe37a', '#ffc93b') + at(540, 950, 1.75, banana({ brow: [1, -8], squash: 1.15, open: 1, extra: sweat(104, -236) }), 'pB')}</g></svg>
        <svg class="band" id="bd2" x="0" y="1280" width="1080" height="640" viewBox="0 380 1080 640" overflow="hidden"><g class="bandg tf">${burst(540, 700, 16, 1600, '#a6dc7a', '#7cc04f') + at(540, 730, 1.15, kiwi({ lid: .3, brow: [-.5, 0], mouth: 'flat' }), 'pK')}</g></svg>
        <path d="M-20 640 H1100 M-20 1280 H1100" stroke="${INK}" stroke-width="26"/><path d="M-20 640 H1100 M-20 1280 H1100" stroke="#fff" stroke-width="12"/></svg>`,
    D2: svg(`<rect width="1080" height="1920" fill="url(#gSunset)"/><circle cx="540" cy="760" r="760" fill="url(#gSun)"/><g class="rays tf" style="transform-box:view-box;transform-origin:540px 760px" fill="#fff" opacity=".12">${Array.from({ length: 14 }, (_, i) => { const a = i / 14 * Math.PI * 2; return `<path d="M540 760 L${540 + 1800 * Math.cos(a)} ${760 + 1800 * Math.sin(a)} L${540 + 1800 * Math.cos(a + .1)} ${760 + 1800 * Math.sin(a + .1)}Z"/>`; }).join('')}</g>` +
      at(540, 1060, 1.8, kiwi({ lid: .12, brow: [-.3, 0], mouth: 'smirk' }), 'pK') +
      [[150, 420, 34], [930, 520, 26], [220, 1280, 22], [900, 1200, 36], [820, 300, 20], [120, 860, 18]].map(([x, y, r]) => star(x, y, r)).join('') +
      Array.from({ length: 9 }, (_, i) => `<ellipse class="petal tf" data-i="${i}" cx="0" cy="0" rx="20" ry="11" fill="#ff8fb0" stroke="${INK}" stroke-width="3"/>`).join('')),
    F: svg(`<rect width="1080" height="1920" fill="#e7d5ae"/><rect width="1080" height="1920" fill="url(#gSpot)" opacity=".18"/>
      <g class="photo tf" style="transform-box:view-box;transform-origin:540px 760px"><g transform="rotate(-4 540 760)">
        <rect x="118" y="318" width="864" height="930" rx="10" fill="#000" opacity=".25" transform="translate(14 18)"/>
        <rect x="110" y="310" width="860" height="930" rx="10" fill="#fffdf6" stroke="${INK}" stroke-width="7"/>
        <svg x="150" y="350" width="780" height="660" viewBox="0 330 1080 914" overflow="hidden" preserveAspectRatio="xMidYMid slice"><g filter="url(#sepia)">
          <use href="#bgBack"/>${at(330, 900, 1.0, kiwi({ young: true, lid: .08, mouth: 'smile', brow: [.2, 0], armR: [290, 60] }))}${at(770, 880, .92, banana({ mama: true, mouth: 'smile', armL: [-200, 110] }))}
          ${at(555, 1090, .36, banana({ noGlasses: true, mama: false, mouth: 'smile' }).replace(/<path d="M-4 -92[^>]*>/, ''))}
          <path d="M440 1130 Q555 1040 670 1130 Q660 1230 555 1250 Q450 1230 440 1130Z" fill="#fff" stroke="${INK}" stroke-width="7"/><path d="M470 1150 Q555 1110 640 1150" fill="none" stroke="#9fd0ff" stroke-width="10"/>
        </g></svg>
        <rect x="150" y="350" width="780" height="660" fill="none" stroke="${INK}" stroke-width="6"/>
        <text x="540" y="1100" text-anchor="middle" font-size="58" font-style="italic" fill="#4a3424">30 лет назад…</text>
        <text x="540" y="1176" text-anchor="middle" font-size="46" font-style="italic" fill="#4a3424">практика по гигиене труда</text>
      </g></g>
      <g class="lab tf" id="labP"><rect x="130" y="250" width="240" height="84" rx="16" fill="#5d9e3a" stroke="${INK}" stroke-width="7"/><text class="fD" x="250" y="310" text-anchor="middle" font-size="46" fill="#fff">ПАПА</text><path d="M250 334 L290 420" stroke="${INK}" stroke-width="10" stroke-linecap="round"/></g>
      <g class="lab tf" id="labS"><rect x="620" y="1010" width="220" height="84" rx="16" fill="#f2b705" stroke="${INK}" stroke-width="7" transform="translate(0 -760)"/><text class="fD" x="730" y="310" text-anchor="middle" font-size="46" fill="${INK}">СЫН</text><path d="M700 334 L600 640" stroke="${INK}" stroke-width="10" stroke-linecap="round"/></g>` +
      heart(880, 420, 2.2) + heart(940, 560, 1.4, '#ff8fb0') + heart(170, 1210, 1.6, '#ff8fb0')),
    B3: svg(FRONT_CU + at(560, 1180, 2.1, banana({ brow: [1, 0], mouth: 'wobble', extra: `<g class="cry">${tear(-52, -104, .7)}${tear(60, -104, .7)}</g>` }), 'pB')),
    D3: svg(BACK_CU + at(540, 1130, 1.5, kiwi({ lid: .3, brow: [.5, -8], mouth: 'smirk', armL: [-316, -40], armR: [316, -40] }), 'pK')) +
      `<div id="book" data-r="-3" style="position:absolute;left:150px;top:330px;width:780px;background:#fffdf6;border:8px solid ${INK};border-radius:20px;box-shadow:10px 12px 0 ${INK};overflow:hidden;text-align:center">
        <div style="background:#2f7fe0;color:#fff;font:400 44px/1 Dela,sans-serif;padding:22px 0 24px;border-bottom:8px solid ${INK}">ЗАЧЁТНАЯ КНИЖКА</div>
        <div style="font:700 50px/1.25 Bals,sans-serif;padding:18px 20px 26px">Студент: <span style="color:#5d9e3a">Киви</span><br>Курс: <span style="color:#e6233c">2-й (с 1996 года)</span></div></div>`,
    C4: svg(FRONT_CU + at(540, 1040, 1.7, strawberry({ brow: [.4, -6], mouth: 'smile', armR: [262, -214] }), 'pS') + star(250, 560, 30, '#fff7c0') + star(860, 700, 24, '#fff7c0') + star(180, 900, 20, '#fff7c0')),
    B4: svg(FRONT_CU + at(560, 1180, 2.1, banana({ brow: [-.5, 0], mouth: 'flat', armL: [-58, -112], extra: tear(60, -100, .6) + hanky }), 'pB')),
    C5: svg(FRONT_CU + at(540, 1040, 1.75, strawberry({ brow: [0, 12], squash: .46, mouth: 'flat', extra: tear(96, 4, .9) }), 'pS')),
    G: svg(`<rect width="1080" height="1920" fill="url(#gSpot)"/><g fill="#3a0c18" opacity=".55">${Array.from({ length: 9 }, (_, i) => `<path d="M${i * 135 - 20} 0 q40 900 0 1920 h60 q-40 -1000 0 -1920Z"/>`).join('')}</g>
      <ellipse cx="540" cy="1060" rx="330" ry="60" fill="#000" opacity=".4" filter="url(#soft)"/>
      <g class="sil tf" style="transform-box:view-box;transform-origin:540px 900px"><path d="M540 700 C690 700 730 820 730 900 C730 1010 660 1070 540 1070 C420 1070 350 1010 350 900 C350 820 390 700 540 700Z" fill="#12060c" stroke="#000" stroke-width="8"/>
        <path d="M540 706 L500 590 L530 640 L540 560 L552 640 L584 588 Z M500 706 L440 620 L500 660Z M580 706 L640 620 L582 660Z" fill="#12060c" stroke="#000" stroke-width="8" stroke-linejoin="round"/>
        <text class="fD" x="540" y="960" text-anchor="middle" font-size="210" fill="#ffd93b">?</text></g>`) +
      `<div class="big" id="gTitle">ПРОДОЛЖЕНИЕ<br>СЛЕДУЕТ…</div><div id="gQ">Кто отец Клубники?</div>
       <div class="ctaw" style="top:1396px"><div class="cta" id="cta1" data-r="-2">Пиши версии в комментариях 👇</div></div><div class="ctaw" style="top:1516px"><div class="cta" id="cta2" data-r="2">Подпишись — 2 серия уже скоро</div></div>`,
  };
  $('#scenes').innerHTML = CUES.shots.map(s => `<div class="scene" id="${s.id}">${scenes[s.id]}</div>`).join('');
  const SUB = { s2: 'Шум… вибрация… пыль… <i>и пересдачи.</i>', k1: 'Не смей ставить ей два… <i>сынок.</i>', s4: 'Так мне… зачёт?', b3: 'Неверно! <i>Два!</i>', s3: '<i>Сынок?!</i>',
    n1: 'Преподаватель оказался <i>внебрачным сыном</i> её одногруппника!', k3: 'Я на втором курсе уже <i>тридцать лет.</i>', b6: 'Пересдача. <i>В четверг.</i>', k2: 'Да, сынок. <i>Я твой отец.</i>' };
  const WHO = { banana: 'БАНАН', strawberry: 'КЛУБНИКА', kiwi: 'КИВИ', narrator: 'РАССКАЗЧИК' }, TOP = { s3: 470, b4: 1090 };
  $('#subs').innerHTML = Object.entries(L).filter(([id]) => id !== 'n2').map(([id, l]) => `<div class="sub" id="sub_${id}" style="${TOP[id] ? `top:${TOP[id]}px` : ''}">${id === 'n2' ? '' : `<span class="who ${l.role}">${WHO[l.role]}</span>`}<div class="txt" ${TOP[id] && id !== 'n2' ? 'style="font-size:58px"' : ''}>${SUB[id] || l.text}</div></div>`).join('');
}

/* ---------------- tiny keyframe engine ---------------- */
const states = new Map(), tracks = [], fns = [], scenes = [];
function st(el) { let s = states.get(el); if (!s) { s = { el, r0: +el.dataset.r || 0, tf: false, op: false, v: null }; states.set(el, s); } return s; }
function K(sel, prop, keys) { $$(sel).forEach(el => { const s = st(el); if (prop === 'o') s.op = true; else s.tf = true; tracks.push({ s, prop, keys }); }); }
function F(fn) { fns.push(fn); }
function val(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) if (t < keys[i][0]) { const [t0, v0] = keys[i - 1], [t1, v1, e] = keys[i]; return lerp(v0, v1, ease[e || 'io']((t - t0) / (t1 - t0))); }
  return keys[keys.length - 1][1];
}
function gate(sel, t0, t1 = 1e9) { $$(sel).forEach(el => { const s = st(el); s.op = true; F(t => { if (t < t0 || t >= t1) s.v.o = 0; }); }); }
function pop(sel, t, d = .3, tEnd = 1e9) { K(sel, 's', [[t, 0], [t + d * .5, 1.22, 'out'], [t + d, 1, 'io']]); gate(sel, t, tEnd); }
function slam(sel, t, d = .2, tEnd = 1e9) { K(sel, 's', [[t, 2.8], [t + d, 1, 'in']]); K(sel, 'o', [[t, 0], [t + d * .6, 1, 'lin']]); gate(sel, t, tEnd); }
function shake(sel, t0, d, amp, rot = 0) {
  $$(sel).forEach((el, i) => { const s = st(el); s.tf = true; F((t, f) => { if (t < t0 || t >= t0 + d) return; const k = 1 - (t - t0) / d;
    s.v.x += (h(f * 2.3 + i) - .5) * 2 * amp * k; s.v.y += (h(f * 3.7 + 9 + i) - .5) * 2 * amp * k; s.v.r += (h(f * 5.1 + 3) - .5) * 2 * rot * k; }); });
}
const env = (id, t) => { const l = L[id]; if (t < l.t0 || t >= l.t1) return 0; return l.env[Math.min(l.env.length - 1, Math.floor((t - l.t0) * FPS))] || 0; };

/* a character instance speaks a line: lip flap + a little bounce */
function talk(sel, id, rest = 0) {
  const root = $(sel), open = root.querySelector('.mopen'), closed = root.querySelector('.mclosed'), act = st(root.closest('.act')); act.tf = true;
  let sm = 0;
  F(t => {
    const l = L[id]; if (t < l.t0 - .3 || t > l.t1 + .3) return;
    const a = Math.max(env(id, t), env(id, t - 1 / FPS) * .6); const on = a > .1;
    if (on || rest) { open.style.display = ''; closed.style.display = 'none'; open.style.transform = `scale(${on ? .85 + .25 * a : 1},${on ? .3 + .9 * a : rest})`; }
    else { open.style.display = 'none'; closed.style.display = ''; }
    act.v.y -= a * 7; act.v.r += Math.sin(t * 9) * a * 1.2;
  });
}

/* ---------------- the episode ---------------- */
function timeline() {
  for (const s of CUES.shots) scenes.push({ el: $('#' + s.id), iv: [[s.t0, s.t1]] });
  // every shot breathes: slow push-in, idle bob, blinking
  for (const s of CUES.shots) {
    if (s.id !== 'E') K(`#${s.id} .cam`, 's', [[s.t0, 1], [s.t1, s.id === 'A' ? 1.09 : 1.06, 'lin']]);
    $$(`#${s.id} .act`).forEach((el, i) => { const a = st(el); a.tf = true; F((t, f, tr) => { a.v.y += Math.sin(tr * 2.3 + i * 2) * 3.5; }); });
    $$(`#${s.id} .eye`).forEach((el, i) => { const e = st(el); e.tf = true; const ph = h(s.t0 + Math.floor(i / 2)) * 2.4; F(t => { const u = (t - s.t0 + ph) % 2.9; if (u < .13 && t > s.t0 + .25) e.v.sy = .12; }); });
  }
  F((t, f) => { $('#grainT').setAttribute('seed', 1 + Math.floor(f / 3) % 5); });
  // subtitles + hook
  for (const [id, l] of Object.entries(L)) if (id !== 'n2') pop('#sub_' + id, l.t0 - .05, .16, l.t1 + .22);
  gate('#hook', 0, shotOf('C2').t0); K('#hook', 'y', [[0, -30], [.3, 0, 'out']]);
  gate('#chip', 0, shotOf('G').t0);
  const flashes = [];
  const flash = (t, a = .85, d = .35) => flashes.push([t - .001, 0], [t, a, 'step'], [t + d, 0, 'out']);

  /* A — the ticket */
  talk('#A .banana', 'b1');
  K('#A .armR', 'r', [[L.b1.t0, 0], [L.b1.t0 + .18, -9, 'out'], [L.b1.t0 + .4, 0, 'io'], [L.b1.t1 - .7, 0], [L.b1.t1 - .5, -8, 'out'], [L.b1.t1 - .25, 0, 'io']]);
  shake('#A .pS', L.b1.t0, .5, 7);
  /* C1 */
  talk('#C1 .strawberry', 's1');
  K('#C1 .sweat', 'y', [[shotOf('C1').t0, 0], [shotOf('C1').t1, 50, 'lin']]);
  /* B1 */
  talk('#B1 .banana', 'b2');
  K('#B1 .armR', 'r', [[L.b2.t0 - .2, 10], [L.b2.t0 + .1, 0, 'out']]);
  /* C2 — she thinks out loud, chalk words pop */
  talk('#C2 .strawberry', 's2');
  M.words.forEach((t, i) => pop('#ico' + i, t + .05, .26));
  K('#C2 .pup', 'x', [[M.words[3] - .1, 0], [M.words[3] + .05, 22, 'out']]); K('#C2 .pup', 'y', [[M.words[3] - .1, 0], [M.words[3] + .05, 14, 'out']]);
  /* B2 — «Два!» */
  talk('#B2 .banana', 'b3');
  slam('#two', M.two, .14, shotOf('B2').t1); shake('.scene', M.two + .14, .5, 26, 1); flash(M.two + .14, .7);
  F((t, f, tr) => { $$('#B2 .rays, #E .rays, #D2 .rays').forEach(el => { el.style.transform = `rotate(${tr * 14}deg)`; }); });
  /* C3 — tears */
  const c3 = shotOf('C3');
  $$('#C3 .tear, #B3 .tear').forEach((el, i) => { const s = st(el); s.tf = true; s.op = true; F(t => { const u = ((t * 1.5 + i * .37) % 1); s.v.y += u * (el.closest('#C3') ? 150 : 70); s.v.o = u < .1 ? u * 10 : 1 - Math.max(0, u - .7) / .3; }); });
  K('#C3 .cam', 's', [[c3.t0, 1.0], [c3.t1, 1.12, 'lin']]); shake('#C3 .pS', c3.t0, c3.t1 - c3.t0, 5);
  /* D1 — Kiwi rises */
  const d1 = shotOf('D1');
  talk('#D1 .kiwi', 'k1');
  K('#D1 .pK', 'y', [[M.stand, 0], [M.stand + .5, -170, 'back']]);
  $('#D1 .cam').style.transformOrigin = '540px 900px';
  K('#D1 .cam', 's', [[d1.t0, 1], [M.son - .12, 1.1, 'lin'], [M.son + .12, 1.42, 'out'], [d1.t1, 1.5, 'lin']]);
  flash(M.son, .8, .3); shake('#D1', M.son, .45, 14);
  /* E — everybody gasps */
  [0, 1, 2].forEach(i => { const t = M.dun + i * .36; K('#bd' + i + ' .bandg', 'x', [[t, i % 2 ? 1100 : -1100], [t + .18, 0, 'out']]); gate('#bd' + i, t); shake('#E', t + .16, .3, 12); flash(t + .16, .5, .2);
    K('#bd' + i + ' .bandg', 's', [[t + .2, 1], [shotOf('E').t1, 1.08, 'lin']]); });
  slam('#dun', M.dun + 1.0, .16, L.s3.t0 - .03);
  talk('#bd0 .strawberry', 's3', 1); talk('#bd1 .banana', 'b4', 1);
  shake('#bd0 .pS', L.s3.t0, .4, 8); shake('#bd1 .pB', L.b4.t0, .5, 6);
  /* D2 — «Я твой отец» */
  const d2 = shotOf('D2');
  talk('#D2 .kiwi', 'k2');
  K('#D2 .cam', 's', [[d2.t0, 1.0], [d2.t1, 1.14, 'lin']]);
  $$('#D2 .spark, #C4 .spark').forEach((el, i) => { const s = st(el); s.tf = true; F((t, f, tr) => { s.v.s = .55 + .45 * Math.abs(Math.sin(tr * 3.1 + i * 1.3)); s.v.r = tr * 40; }); });
  $$('#D2 .petal').forEach(el => { const i = +el.dataset.i, s = st(el); s.tf = true; F((t, f, tr) => { const u = (tr * .22 + i * .173) % 1; s.v.x = 80 + ((i * 263) % 920) + Math.sin(tr * 1.6 + i) * 60; s.v.y = -60 + u * 2040; s.v.r = tr * 90 + i * 40; }); });
  /* F — the old photo */
  const fs = shotOf('F');
  K('#F .photo', 's', [[fs.t0, 1.5], [fs.t0 + .3, 1, 'out'], [fs.t1, 1.05, 'lin']]); K('#F .photo', 'r', [[fs.t0, 12], [fs.t0 + .3, 0, 'out']]);
  pop('#labP', fs.t0 + .75, .25); pop('#labS', fs.t0 + 1.2, .25);
  $$('#F .heart').forEach((el, i) => { const s = st(el); s.tf = true; F((t, f, tr) => { s.v.s = 1 + .14 * Math.sin(tr * 6 + i * 2); }); });
  slam('#stamp', M.stamp, .15, fs.t1); shake('.scene', M.stamp + .15, .45, 20, .8); flash(M.stamp + .15, .55, .25);
  /* B3, D3 */
  talk('#B3 .banana', 'b5'); shake('#B3 .pB', L.b5.t0, L.b5.t1 - L.b5.t0, 4);
  talk('#D3 .kiwi', 'k3');
  K('#D3 .armL, #D3 .armR', 'y', [[L.k3.t0, 30], [L.k3.t0 + .25, 0, 'back']]);
  pop('#book', M.book, .3, shotOf('D3').t1);
  /* C4, B4, C5 */
  talk('#C4 .strawberry', 's4'); K('#C4 .armR', 'r', [[L.s4.t0 - .1, 30], [L.s4.t0 + .2, 0, 'back']]);
  talk('#B4 .banana', 'b6');
  const c5 = shotOf('C5'); K('#C5 .cam', 's', [[c5.t0, 1.0], [c5.t1, 1.2, 'lin']]); K('#C5 .tear', 'y', [[c5.t0 + .2, 0], [c5.t1, 90, 'in']]);
  /* G — to be continued */
  const g = shotOf('G');
  slam('#gTitle', g.t0 + .25, .2); shake('.scene', g.t0 + .45, .4, 14);
  K('#G .sil', 's', [[g.t0, .6], [g.t0 + .5, 1, 'back'], [g.t1, 1.1, 'lin']]);
  pop('#gQ', L.n2.t0 + .1, .3); pop('#cta1', L.n2.t1 - .9, .3); pop('#cta2', L.n2.t1 - .4, .3);
  F((t, f, tr) => { if (t > g.t0) { const s = st($('#cta1')); s.v.s *= 1 + .03 * Math.sin(tr * 6); } });
  flashes.sort((a, b) => a[0] - b[0]); K('#flash', 'o', flashes);
}

function seek(t) {
  const f = Math.round(t * FPS);
  for (const s of states.values()) s.v = { x: 0, y: 0, s: 1, sx: 1, sy: 1, r: s.r0, o: 1 };
  for (const tr of tracks) tr.s.v[tr.prop] = val(tr.keys, t);
  for (const fn of fns) fn(t, f, t);
  for (const s of states.values()) {
    const v = s.v;
    if (s.tf || s.r0) s.el.style.transform = `translate(${v.x.toFixed(2)}px,${v.y.toFixed(2)}px) rotate(${v.r.toFixed(3)}deg) scale(${(v.s * v.sx).toFixed(4)},${(v.s * v.sy).toFixed(4)})`;
    if (s.op) s.el.style.opacity = v.o;
  }
  for (const sc of scenes) sc.el.style.display = sc.iv.some(([a, b]) => t >= a && t < b) ? 'block' : 'none';
}

build();
$$('[data-r]').forEach(el => st(el));
timeline();
window.seek = seek; window.DUR = DUR; window.FPS = FPS;

/* ---------------- preview player (open index.html in a browser) ---------------- */
const q = new URLSearchParams(location.search);
if (q.has('render')) { $('#fit').style.transform = `scale(${+q.get('scale') || 1})`; seek(0); }
else {
  const fit = () => { const k = Math.min(innerWidth / 1080, innerHeight / 1920); $('#fit').style.transform = `translate(${(innerWidth - 1080 * k) / 2}px,0) scale(${k})`; };
  addEventListener('resize', fit); fit();
  const snd = $('#snd'); let t0 = performance.now(), started = false;
  addEventListener('click', () => { if (!started) { started = true; snd.loop = true; snd.currentTime = ((performance.now() - t0) / 1000) % DUR; snd.play().catch(() => {}); } });
  const loop = () => { seek(started && !snd.paused ? snd.currentTime % DUR : ((performance.now() - t0) / 1000) % DUR); requestAnimationFrame(loop); };
  loop();
}
