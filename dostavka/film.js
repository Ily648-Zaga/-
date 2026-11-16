/* ДОСТАВКА — motion-comic timeline. Everything is a pure function of time: seek(t). */
const FPS = 30;
/* The picture is keyed on an "animation clock" (0…34 s). timing.js maps output time onto it, slowing quiet
   stretches so the voice-over has room; TAIL/DUR below are in output seconds. */
const WARP = window.WARP;
const TAIL = WARP[WARP.length - 1][0], DUR = TAIL + 0.5;
const table = (a, b) => x => {
  if (x <= WARP[0][a]) return WARP[0][b];
  for (let i = 1; i < WARP.length; i++) if (x < WARP[i][a]) { const p = WARP[i - 1], q = WARP[i]; return p[b] + (q[b] - p[b]) * (x - p[a]) / (q[a] - p[a]); }
  return WARP[WARP.length - 1][b];
};
const warp = table(0, 1), unwarp = table(1, 0);      // output -> animation, animation -> output
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, p) => a + (b - a) * p;
const h = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const ease = {
  lin: p => p, in: p => p * p * p, out: p => 1 - Math.pow(1 - p, 3),
  io: p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2,
  back: p => { const c = 2.4; return 1 + (c + 1) * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2); },
  step: p => p < 1 ? 0 : 1,
};

/* ---------------- generated geometry ---------------- */
function wedges(cx, cy, n, R) {
  let s = '';
  for (let i = 0; i < n; i++) {
    const a0 = i / n * Math.PI * 2, a1 = a0 + Math.PI / n * (0.7 + 0.5 * h(i));
    s += `<path d="M${cx} ${cy} L${cx + R * Math.cos(a0)} ${cy + R * Math.sin(a0)} L${cx + R * Math.cos(a1)} ${cy + R * Math.sin(a1)}Z"/>`;
  }
  return s;
}
function bubblePath(cx, cy, rx, ry, ang, spread, tx, ty) {
  const p = a => [cx + rx * Math.cos(a * Math.PI / 180), cy + ry * Math.sin(a * Math.PI / 180)];
  const a = p(ang - spread / 2), b = p(ang + spread / 2);
  return `M${a} L${tx} ${ty} L${b} A${rx} ${ry} 0 1 1 ${a}Z`;
}
function burstPath(cx, cy, rx, ry, n, inner, seed) {
  let s = '';
  for (let i = 0; i < n * 2; i++) {
    const a = i / (n * 2) * Math.PI * 2 - Math.PI / 2;
    const k = i % 2 ? inner * (0.9 + 0.2 * h(i + seed)) : 0.82 + 0.36 * h(i * 3 + seed);
    s += (i ? 'L' : 'M') + (cx + rx * k * Math.cos(a)).toFixed(1) + ' ' + (cy + ry * k * Math.sin(a)).toFixed(1);
  }
  return s + 'Z';
}
let eyeN = 0;
function eye() {
  const id = 'ec' + (eyeN++), shape = 'M-172 12 Q-64 -104 60 -90 Q142 -74 176 2 Q92 90 -20 94 Q-112 88 -172 12Z';
  return `<g class="eo tf">
    <clipPath id="${id}"><path d="${shape}"/></clipPath>
    <path d="${shape}" fill="#f6fbff"/>
    <g clip-path="url(#${id})">
      <g class="ir tf"><circle r="70" fill="#2f93a8" stroke="#06060c" stroke-width="10"/><circle r="52" fill="none" stroke="#1d6475" stroke-width="6"/>
        <g class="pu tf"><circle r="31" fill="#06060c"/></g><circle cx="-25" cy="-27" r="16" fill="#fff"/><circle cx="23" cy="25" r="7" fill="#fff" opacity=".85"/></g>
      <path d="M-180 -40 Q-60 -130 180 -40 L180 -10 Q60 -100 -180 0Z" fill="#06060c" opacity=".25"/>
    </g>
    <path d="M-180 16 Q-64 -114 62 -98 Q148 -80 184 4" fill="none" stroke="#06060c" stroke-width="21" stroke-linecap="round"/>
    <path d="M-172 14 Q-110 88 -20 94 Q92 90 176 2" fill="none" stroke="#06060c" stroke-width="8" stroke-linecap="round"/>
    <path d="M-176 6 l-36 -20 M-150 -24 l-30 -32 M-116 -52 l-20 -36" stroke="#06060c" stroke-width="11" stroke-linecap="round"/>
  </g>
  <path class="br tf" d="M-200 -152 Q-40 -226 180 -162" fill="none" stroke="#06060c" stroke-width="29" stroke-linecap="round"/>`;
}
function build() {
  $('#s0rays').innerHTML = wedges(500, 700, 22, 2400);
  $('#s6rays').innerHTML = wedges(540, 960, 20, 2600);
  ['e1L', 'e1R', 'e3', 'e4L', 'e4R', 'e7L', 'e7R'].forEach(id => { $('#' + id).innerHTML = eye(); });
  let s = '';
  for (let i = 0; i <= 8; i++) s += `<path d="M${350 + i * 37.5} 1060 L${-200 + i * 175} 2300"/>`;
  $('#s2floor').innerHTML = s;
  s = '';
  for (let X = -700; X <= 1700; X += 170) s += `<path d="M${500 + (X - 500) * 260 / 540} 1040 L${X} 1320"/>`;
  [1084, 1150, 1240].forEach(y => s += `<path d="M0 ${y} H1000"/>`);
  $('#peepTiles').innerHTML = s;
  s = '';
  for (let x = 306; x <= 700; x += 43) {
    const t = (x - 258) / 484, q = c => (1 - t) * (1 - t) * 1068 + 2 * t * (1 - t) * c + t * t * 1068;
    s += `<path d="M${x} ${q(1180) - 2} V${q(1280) + 2}"/>`;
  }
  $('#nearTeeth').innerHTML = s;
  $('#s2bubP').setAttribute('d', bubblePath(290, 140, 262, 120, 132, 20, 96, 318));
  $('#s8burst').setAttribute('d', burstPath(540, 880, 600, 560, 15, 0.6, 4));
  const star = 'M65 8 L82 46 L124 50 L92 78 L102 120 L65 97 L28 120 L38 78 L6 50 L48 46Z';
  s = '';
  for (let i = 0; i < 5; i++) s += `<svg viewBox="0 0 130 130" style="overflow:visible"><path d="${star}" fill="#d9d2bf" stroke="#0b0b12" stroke-width="8" stroke-linejoin="round"/><path id="star${i}" class="tf" d="${star}" fill="#e0182a" stroke="#0b0b12" stroke-width="8" stroke-linejoin="round"/></svg>`;
  $('#s8stars').innerHTML = s;
  s = '';
  [...'СКРИП…'].forEach((c, i) => {
    s += `<div class="sfx wt crk" id="crk${i}" data-r="${(h(i + 2) - .5) * 26}" style="left:${(h(i) - .5) * 30}px;top:${i * 104}px;font-size:${104 - i * 5}px;-webkit-text-stroke-width:12px">${c}</div>`;
  });
  $('#s7creak').innerHTML = s;
}

/* ---------------- tiny keyframe engine ---------------- */
const states = new Map(), tracks = [], fns = [], scenes = [];
function st(el) {
  let s = states.get(el);
  if (!s) { s = { el, r0: +el.dataset.r || 0, tf: false, op: false, v: null }; states.set(el, s); }
  return s;
}
function K(sel, prop, keys) {
  $$(sel).forEach(el => { const s = st(el); if (prop === 'o') s.op = true; else s.tf = true; tracks.push({ s, prop, keys }); });
}
function F(fn) { fns.push(fn); }
function val(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    if (t < keys[i][0]) { const [t0, v0] = keys[i - 1], [t1, v1, e] = keys[i]; return lerp(v0, v1, ease[e || 'io']((t - t0) / (t1 - t0))); }
  }
  return keys[keys.length - 1][1];
}
function gate(sel, t0, t1 = 1e9) { $$(sel).forEach(el => { const s = st(el); s.op = true; F(t => { if (t < t0 || t >= t1) s.v.o = 0; }); }); }
function pop(sel, t, d = .3, tEnd = 1e9) { K(sel, 's', [[t, 0], [t + d * .5, 1.22, 'out'], [t + d, 1, 'io']]); gate(sel, t, tEnd); }
function slam(sel, t, d = .2, tEnd = 1e9) { K(sel, 's', [[t, 2.8], [t + d, 1, 'in']]); K(sel, 'o', [[t, 0], [t + d * .6, 1, 'lin']]); gate(sel, t, tEnd); }
function enter(sel, t, dx, dy, d = .28, tEnd = 1e9) {
  if (dx) K(sel, 'x', [[t, dx], [t + d, 0, 'out']]);
  if (dy) K(sel, 'y', [[t, dy], [t + d, 0, 'out']]);
  gate(sel, t, tEnd);
}
function shake(sel, t0, d, amp, rot = 0, decay = true) {
  $$(sel).forEach((el, i) => {
    const s = st(el); s.tf = true;
    F((t, f) => {
      if (t < t0 || t >= t0 + d) return;
      const k = decay ? 1 - (t - t0) / d : 1;
      s.v.x += (h(f * 2.3 + i) - .5) * 2 * amp * k; s.v.y += (h(f * 3.7 + 9 + i) - .5) * 2 * amp * k; s.v.r += (h(f * 5.1 + 3) - .5) * 2 * rot * k;
    });
  });
}
const shakeAll = (t, d, amp, rot = 0) => shake('.scene', t, d, amp, rot);
function scene(id, iv) { scenes.push({ el: $('#' + id), iv }); }

/* ---------------- the film ---------------- */
function timeline() {
  const stage = $('#stage');
  scene('s0', [[-1, 2.8]]); scene('tvS', [[2.8, 7.0], [15.4, 17.8]]); scene('s1', [[2.8, 7.0], [15.4, 15.98]]); scene('s2', [[7.0, 10.8]]);
  scene('peep', [[10.8, 15.4], [17.8, 20.6]]); scene('s4', [[15.98, 17.8]]); scene('s6', [[20.6, 24.4]]);
  scene('s7', [[24.4, 29.2]]); scene('s8', [[29.2, 1e9]]);

  // page colour: paper -> black when the TV goes off
  F(t => {
    const p = clamp((t - 15.9) / .3), dark = t >= 15.9;
    const c = (a, b) => Math.round(lerp(a, b, dark ? p : 0));
    stage.style.background = `rgb(${c(239, 2)},${c(230, 2)},${c(210, 4)})`;
    stage.style.setProperty('--bd', dark && p > .5 ? '#efe6d2' : '#0b0b12');
  });
  // hand-drawn line boil + grain
  F((t, f) => { $('#boilT').setAttribute('seed', 1 + Math.floor(f / 4) % 6); $('#grainT').setAttribute('seed', 1 + Math.floor(f / 3) % 5); });

  /* ---- S0 hook 0–2.8 ---- */
  pop('#s0mini', .15, .2);
  K('#s0glow', 'o', [[.12, .5], [.3, 1, 'out']]);
  const buzz = t => (t >= .15 && t < .65) || (t >= .75 && t < 1.25);
  shake('#s0phone', .15, .5, 11, 2.5, false); shake('#s0phone', .75, .5, 11, 2.5, false);
  F((t, f, tr) => { $('#s0vib').style.opacity = buzz(t) ? (f % 2 ? 1 : .35) : 0; $('#s0rays').setAttribute('transform', `rotate(${tr * 4} 500 700)`); });
  pop('#s0bz1', .15, .22); pop('#s0bz2', .75, .22);
  shake('#s0bz1', .15, 1.1, 5, 2, false); shake('#s0bz2', .75, .5, 5, 2, false);
  pop('#s0n', .45, .32);
  slam('#s0cap2', 1.5); shakeAll(1.5 + .2, .3, 12);
  K('#s0art', 's', [[0, 1], [2.8, 1.07, 'lin']]);

  /* ---- S1 news + knock 2.8–7.0 ---- */
  enter('#tv', 2.8, 0, -70, .28);
  K('#tvArt', 's', [[2.8, 1], [7.0, 1.06, 'lin'], [15.4, 1.06, 'step'], [17.8, 1.1, 'lin']]);
  F((t, f, tr) => {
    const on = t < 15.85;
    $('#tvFlick').setAttribute('opacity', on ? h(f) * .12 : 0);
    $('#tvGlow').style.opacity = on ? .75 + .25 * h(f * 3) : clamp(1 - (t - 15.85) / .2) * .7;
    $('#tvTicker').setAttribute('x', 230 - (tr - (t > 10 ? unwarp(15.4) - 4.2 : unwarp(2.8))) * 150);
    $('#s1flick').setAttribute('opacity', h(f * 7) * .1);
  });
  enter('#s1p2', 2.95, 0, 90, .28);
  K('#e1L .eo, #e1R .eo', 'sy', [[3.7, .82], [3.77, .1, 'in'], [3.86, .82, 'out'], [4.62, .82], [4.69, .1, 'in'], [4.78, .82, 'out'], [5.0, .82], [5.08, 1.24, 'out']]);
  K('#e1L .ir, #e1R .ir', 'y', [[3.0, -6], [3.9, -6], [4.0, 8, 'out'], [4.98, 8], [5.06, 0, 'out']]);
  K('#e1L .ir', 'x', [[4.98, 0], [5.08, 56, 'out'], [15.5, 56], [15.6, 0, 'out']]); K('#e1R .ir', 'x', [[4.98, 0], [5.08, -56, 'out'], [15.5, -56], [15.6, 0, 'out']]);
  K('#e1L .pu, #e1R .pu', 's', [[5.0, 1], [5.1, .55, 'out']]);
  K('#e1L .br, #e1R .br', 'y', [[5.0, 0], [5.1, -26, 'out']]);
  K('#s1mouth', 's', [[5.0, .6], [5.12, 1, 'out']]);
  pop('#s1sweat', 5.5, .25, 7.0); K('#s1sweat', 'y', [[5.5, 0], [7.0, 46, 'lin']]);
  pop('#tuk1', 5.0, .2, 7.0); pop('#tuk2', 5.45, .2, 7.0); pop('#tuk3', 5.9, .2, 7.0);
  shakeAll(5.0, .28, 14); shakeAll(5.45, .28, 16); shakeAll(5.9, .4, 22);
  pop('#s1cap', 6.3, .3, 7.0);

  /* ---- S2 hallway 7.0–10.8 ---- */
  K('#s2bg', 's', [[7.0, 1], [10.8, 1.2, 'lin']]);
  st($('#s2girl')).tf = true;
  F((t, f, tr) => { const u = tr - unwarp(7.0), v = st($('#s2girl')).v; v.y += Math.abs(Math.sin(u * 4.2)) * -16 + 10; v.x += Math.sin(u * 4.2) * 7; v.s = 1 + u * .012; });
  F((t, f) => { $('#s2peepG').style.opacity = .6 + .4 * h(f * 1.7); });
  pop('#s2cap', 7.25, .3);
  pop('#s2bub', 8.5, .35); shake('#s2bub', 8.5, 2.3, 3, 1.2, false);
  K('#s2feetA', 'x', [[9.6, 0], [9.8, -30, 'out']]); K('#s2feetB', 'x', [[10.15, 0], [10.3, 16, 'out']]);

  /* ---- S3 peephole 10.8–15.4, S5 17.8–20.6 ---- */
  F((t, f) => {
    const t0 = t < 16 ? 10.8 : 17.8;
    $('#peepC').setAttribute('r', 480 * ease.out(clamp((t - t0) / .35)));
    let d = 0;
    if (t >= 12.6 && t < 12.8) d = 1;
    else if (t < 16) d = h(f * 1.3) > .9 ? .4 : 0;
    else d = h(f * 1.3) > .72 ? .25 + .5 * h(f + 5) : 0;
    $('#peepDark').setAttribute('opacity', d);
    $('#peepLampG').style.opacity = 1 - d * .8;
  });
  K('#peepWorld', 's', [[10.8, 1], [12.6, 1.06, 'lin'], [17.8, 1, 'step'], [20.6, 1.09, 'lin']]);
  gate('#courFar', 10.8, 12.6); gate('#courNear', 12.6, 15.4);
  K('#courFarHead', 'r', [[11.3, 0], [12.4, -18, 'io']]);
  K('#courNear', 's', [[12.8, 1.35], [12.95, 1, 'out'], [15.4, 1.1, 'lin']]);
  shakeAll(12.8, .45, 20, .6);
  K('#nearPupil', 'x', [[13.5, 0], [13.6, -14, 'out'], [14.4, -14], [14.5, 10, 'out']]);
  pop('#s3inset', 10.95, .3, 15.4);
  pop('#s3cap', 11.0, .3, 12.6);
  K('#e3 .eo', 'sy', [[11.8, 1], [11.87, .1, 'in'], [11.96, 1, 'out'], [12.8, 1], [12.88, 1.3, 'out']]);
  K('#e3 .pu', 's', [[12.8, 1], [12.88, .5, 'out']]);
  enter('#s3n1', 13.4, 420, 0, .3, 15.4); enter('#s3n2', 14.3, 420, 0, .3, 15.4);
  pop('#s5cap1', 18.1, .3, 20.6); pop('#s5cap2', 19.0, .3, 20.6);
  pop('#s5bz', 19.9, .2, 20.6); shake('#s5bz', 19.9, .7, 6, 3, false); shakeAll(19.9, .6, 9);

  /* ---- S4 TV off 15.4–17.8 ---- */
  K('#tvArm', 'y', [[15.5, 330], [15.75, 0, 'out']]);
  pop('#s4click', 15.85, .2, 16.7);
  $('#tvPic').style.cssText = 'transform-box:view-box;transform-origin:428px 254px';
  K('#tvPic', 'sy', [[15.85, 1], [15.93, .012, 'in']]); K('#tvPic', 'sx', [[15.93, 1], [16.03, 0, 'in']]);
  K('#tvLine', 'sx', [[15.93, 1], [16.03, 0, 'in']]); gate('#tvLine', 15.9, 16.03);
  K('#tvRim', 'o', [[15.85, 1], [16.05, .12, 'lin']]);
  K('#tvDark', 'o', [[15.9, 0], [16.15, .6, 'lin']]);
  shakeAll(15.85, .2, 8);
  K('#e4L .ir, #e4R .ir', 'y', [[16.85, 0], [16.95, 40, 'out']]);
  K('#e4L .eo, #e4R .eo', 'sy', [[16.3, 1.2], [16.37, .1, 'in'], [16.46, 1.2, 'out'], [17.35, 1.2], [17.42, .1, 'in'], [17.5, 1.2, 'out']]);
  K('#e4L .pu, #e4R .pu', 's', [[16, .6], [16.01, .6]]);
  F((t, f) => { const on = t >= 16.7; $('#s4glow').style.opacity = on ? .85 + .1 * h(f) : 0; $('#s4face').style.opacity = on ? .5 : 0; });
  pop('#s4n', 16.7, .3);

  /* ---- S6 delivered 20.6–24.4 ---- */
  K('#s6phone', 's', [[20.6, .8], [20.85, 1, 'back'], [22.6, 1], [24.4, 1.07, 'lin']]);
  K('#s6phone', 'y', [[20.6, 500], [20.85, 0, 'out']]);
  pop('#s6check', 20.8, .3); pop('#s6ok', 21.0, .28); pop('#s6where', 21.8, .25);
  slam('#s6stamp', 22.6, .16); shakeAll(22.76, .55, 24, .8);
  K('#s6flash', 'o', [[22.74, 0], [22.78, .85, 'lin'], [23.3, .2, 'out'], [24.4, .32, 'lin']]);
  gate('#s6rays', 22.76);
  F((t, f, tr) => {
    $('#s6cc').setAttribute('fill', t >= 22.76 ? '#e0182a' : '#27b35a');
    const v = st($('#s6rays')).v; st($('#s6rays')).tf = true; v.r = tr * 9; v.s = 1 + .04 * Math.sin(tr * 9);
    if (t >= 23.0) { const p = st($('#s6phone')).v; p.x += (h(f) - .5) * 5; p.y += (h(f + 3) - .5) * 5; }
  });

  /* ---- S7 behind you 24.4–29.2 ---- */
  F((t, f, tr) => { $('#s7curt').style.transform = `skewX(${Math.sin(tr * 1.9) * 7 - 6}deg) scaleX(${1.1 + .22 * Math.sin(tr * 1.3 + 1)})`; });
  [...'СКРИП…'].forEach((c, i) => pop('#crk' + i, 25.0 + i * .13, .18));
  pop('#s7cap', 25.25, .3, 27.2);
  K('#e7L .ir, #e7R .ir', 'y', [[24.4, 44], [25.7, 44], [25.8, 0, 'out']]);
  K('#e7L .eo, #e7R .eo', 'sy', [[24.4, .78], [25.7, .78], [25.8, 1.3, 'out']]);
  K('#e7L .pu, #e7R .pu', 's', [[25.7, 1], [25.8, .5, 'out']]);
  K('#e7L .br, #e7R .br', 'y', [[25.7, 10], [25.8, -30, 'out']]);
  K('#e7L .ir', 'x', [[27.7, 0], [27.85, 44, 'out']]); K('#e7R .ir', 'x', [[27.7, 0], [27.85, -44, 'out']]);
  K('#s7mouth', 's', [[25.7, .45], [25.82, 1, 'out']]);
  pop('#s7sweat', 26.0, .3); K('#s7sweat', 'y', [[26.0, 0], [29.2, 40, 'lin']]);
  st($('#s7girl')).tf = true;
  F((t, f) => { if (t > 25.8) { const k = clamp((t - 25.8) / 3) * 5 + 1.5, v = st($('#s7girl')).v; v.x += (h(f * 1.9) - .5) * k; v.y += (h(f * 2.9 + 4) - .5) * k; } });
  K('#s7cour', 'x', [[25.5, 430], [26.25, 0, 'io']]); gate('#s7cour', 25.5);
  gate('#s7grin', 26.45); K('#s7grin', 's', [[26.45, .2], [26.6, 1, 'back']]);
  gate('#s7eyeA', 26.8); gate('#s7eyeB', 26.95);
  pop('#s7n', 27.25, .3);
  K('#s7cour', 's', [[27.6, 1], [28.75, 2.3, 'in']]); K('#s7cour', 'y', [[27.6, 0], [28.75, 520, 'in']]);
  K('#s7rim', 'o', [[27.6, 0], [28.5, 1, 'lin']]);
  F(t => { $('#s7clipR').setAttribute('width', t < 26.35 ? 1530 : 5000); });
  K('#s7hand', 'x', [[28.3, 150], [28.6, 0, 'out']]); gate('#s7hand', 28.3);
  K('#s7art', 's', [[24.4, 1], [28.6, 1.06, 'lin'], [29.2, 1.3, 'in']]);
  K('#s7red', 'o', [[28.55, 0], [29.2, .6, 'in']]);
  shakeAll(28.62, .58, 16, .5);

  /* ---- S8 end card 29.2–34.0 ---- */
  gate('#s8burstS', 29.2, 30.0); gate('#s8scream', 29.2, 30.0);
  K('#s8burstG', 's', [[29.2, .5], [29.32, 1.05, 'out'], [30.0, 1.16, 'lin']]);
  K('#s8scream', 's', [[29.2, .6], [29.32, 1.08, 'out'], [30.0, 1.2, 'lin']]);
  shake('#s8scream', 29.2, .8, 14, 3, false); shakeAll(29.2, .8, 14);
  pop('#s8card', 30.2, .34);
  for (let i = 0; i < 5; i++) pop('#star' + i, 30.7 + i * .13, .2);
  pop('#s8next', 31.45, .25);
  slam('#s8you', 32.4, .18); shakeAll(32.58, .4, 18);
  pop('#s8cta1', 32.95, .28); pop('#s8cta2', 33.2, .28);
}

function seek(t) {
  const tail = t >= TAIL, te = tail ? t - DUR : warp(t), tr = tail ? t - DUR : t, f = Math.round(t * FPS);
  for (const s of states.values()) s.v = { x: 0, y: 0, s: 1, sx: 1, sy: 1, r: s.r0, o: 1 };
  for (const tr of tracks) tr.s.v[tr.prop] = val(tr.keys, te);
  for (const fn of fns) fn(te, f, tr);
  for (const s of states.values()) {
    const v = s.v;
    if (s.tf || s.r0) s.el.style.transform = `translate(${v.x.toFixed(2)}px,${v.y.toFixed(2)}px) rotate(${v.r.toFixed(3)}deg) scale(${(v.s * v.sx).toFixed(4)},${(v.s * v.sy).toFixed(4)})`;
    if (s.op) s.el.style.opacity = v.o;
  }
  for (const sc of scenes) sc.el.style.display = sc.iv.some(([a, b]) => te >= a && te < b) ? 'block' : 'none';
}

build();
$$('[data-r]').forEach(el => st(el));
timeline();
window.seek = seek; window.DUR = DUR; window.FPS = FPS;

/* ---------------- preview player (open index.html in a browser) ---------------- */
const q = new URLSearchParams(location.search);
if (q.has('render')) {
  const k = +q.get('scale') || 1;
  $('#fit').style.transform = `scale(${k})`;
  seek(0);
} else {
  const fit = () => { const k = Math.min(innerWidth / 1080, innerHeight / 1920); $('#fit').style.transform = `translate(${(innerWidth - 1080 * k) / 2}px,0) scale(${k})`; };
  addEventListener('resize', fit); fit();
  const snd = $('#snd'); let t0 = performance.now(), started = false;
  addEventListener('click', () => { if (!started) { started = true; snd.loop = true; snd.currentTime = ((performance.now() - t0) / 1000) % DUR; snd.play().catch(() => {}); } });
  const loop = () => { const t = started && !snd.paused ? snd.currentTime % DUR : ((performance.now() - t0) / 1000) % DUR; seek(t); requestAnimationFrame(loop); };
  loop();
}
