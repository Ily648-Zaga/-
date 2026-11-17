/* Fruit cast for «Фруктовый мед». Every builder returns SVG markup for one character instance, drawn around (0,0).
   Animatable parts carry classes: .eye (blink), .pup (gaze), .brow, .mclosed / .mopen (lip flap), .armL / .armR. */
const INK = '#2a1420';
let uid = 0;

function eyePair({ dx, y = 0, r, iris = '#6b3f1d', lashes = false, lid = 0, lidColor = '#000', glasses = false, browColor = INK, browW = 13, brow = [0, 0], look = [0, 0], squash = 1 }) {
  let s = '';
  for (const k of [-1, 1]) {
    const id = 'ey' + (uid++);
    s += `<g transform="translate(${k * dx} ${y})">
      <g class="eye tf" style="transform-origin:50% 60%">
        <clipPath id="${id}"><ellipse rx="${r}" ry="${r * 1.14 * squash}"/></clipPath>
        <ellipse rx="${r}" ry="${r * 1.14 * squash}" fill="#fff" stroke="${INK}" stroke-width="5"/>
        <g clip-path="url(#${id})">
          <g transform="translate(${look[0]} ${look[1]})"><g class="pup tf"><circle r="${r * .56}" fill="${iris}"/><circle r="${r * .3}" fill="#150a10"/><circle cx="${-r * .2}" cy="${-r * .25}" r="${r * .17}" fill="#fff"/><circle cx="${r * .2}" cy="${r * .2}" r="${r * .08}" fill="#fff" opacity=".8"/></g></g>
          ${lid ? `<rect x="${-r - 4}" y="${-r * 1.3}" width="${2 * r + 8}" height="${r * 1.3 * lid * 2}" fill="${lidColor}"/><path d="M${-r - 4} ${-r * 1.3 + r * 2.6 * lid} h${2 * r + 8}" stroke="${INK}" stroke-width="5"/>` : ''}
        </g>
        ${lashes ? `<path d="M${k * r * .75} ${-r * .85} l${k * 16} -16 M${k * r * .98} ${-r * .5} l${k * 20} -8 M${k * r * .42} ${-r * 1.08} l${k * 8} -19" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>` : ''}
      </g>
      ${glasses ? `<circle r="${r * 1.38}" fill="#bfe9ff" fill-opacity=".22" stroke="${INK}" stroke-width="7"/><path d="M${-r * .9} ${-r * .7} l${r * .5} ${-r * .3}" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity=".8"/>` : ''}
      <g class="brow tf" style="transform-origin:50% 50%"><path d="M${-r * 1.05} ${-r * 1.62 - k * brow[0] * r * .5 + brow[1]} Q0 ${-r * 2.0 + brow[1]} ${r * 1.05} ${-r * 1.62 + k * brow[0] * r * .5 + brow[1]}" fill="none" stroke="${browColor}" stroke-width="${browW}" stroke-linecap="round"/></g>
    </g>`;
  }
  if (glasses) s += `<path d="M${-dx + r * 1.38} ${y} Q0 ${y - 12} ${dx - r * 1.38} ${y}" fill="none" stroke="${INK}" stroke-width="7"/>`;
  return s;
}

function mouth({ y, w = 36, closed = 'smile', open = 0, lips = '' }) {
  const shapes = {
    smile: `M${-w} 0 Q0 ${w * .62} ${w} 0`, frown: `M${-w} ${w * .3} Q0 ${-w * .45} ${w} ${w * .3}`, flat: `M${-w} 4 Q0 0 ${w} 4`,
    wobble: `M${-w} 6 q${w * .25} -14 ${w * .5} 0 t${w * .5} 0 t${w * .5} 0 t${w * .5} 0`, smirk: `M${-w} 6 Q${w * .1} ${w * .3} ${w} ${-w * .25}`,
  };
  return `<g class="mouth" transform="translate(0 ${y})">
    <path class="mclosed" d="${shapes[closed]}" fill="none" stroke="${lips || INK}" stroke-width="${lips ? 11 : 8}" stroke-linecap="round" ${open ? 'style="display:none"' : ''}/>
    <g class="mopen tf" style="transform-origin:50% 30%;${open ? `transform:scale(1,${open})` : 'display:none'}">
      <ellipse rx="${w * .92}" ry="${w * .86}" fill="#5c0f22" stroke="${lips || INK}" stroke-width="${lips ? 10 : 7}"/>
      <path d="M${-w * .66} ${-w * .5} Q0 ${-w * .86} ${w * .66} ${-w * .5} L${w * .6} ${-w * .3} Q0 ${-w * .52} ${-w * .6} ${-w * .3}Z" fill="#fff"/>
      <ellipse cx="0" cy="${w * .46}" rx="${w * .5}" ry="${w * .28}" fill="#ff7d90"/>
    </g>
  </g>`;
}

function arm(cls, sx, sy, hx, hy, color, bend = 40, hand = '#fff') {
  const mx = (sx + hx) / 2 + (hy - sy) * bend / 200, my = (sy + hy) / 2 - (hx - sx) * bend / 200;
  return `<g class="${cls} tf" style="transform-box:view-box;transform-origin:${sx}px ${sy}px">
    <path d="M${sx} ${sy} Q${mx} ${my} ${hx} ${hy}" fill="none" stroke="${INK}" stroke-width="30" stroke-linecap="round"/>
    <path d="M${sx} ${sy} Q${mx} ${my} ${hx} ${hy}" fill="none" stroke="${color}" stroke-width="20" stroke-linecap="round"/>
    <circle cx="${hx}" cy="${hy}" r="27" fill="${hand}" stroke="${INK}" stroke-width="6"/>
  </g>`;
}

function legs(y, dx, len, shoe = '#fff', color = INK) {
  let s = '';
  for (const k of [-1, 1]) s += `<path d="M${k * dx} ${y} v${len}" stroke="${INK}" stroke-width="26" stroke-linecap="round"/><path d="M${k * dx} ${y} v${len}" stroke="${color}" stroke-width="16" stroke-linecap="round"/>
    <path d="M${k * dx - 30 + k * 12} ${y + len + 22} q0 -34 30 -34 h14 q26 0 26 34Z" fill="${shoe}" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>`;
  return s;
}

const gloss = (cx, cy, rx, ry, rot, o = .32) => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" transform="rotate(${rot} ${cx} ${cy})" fill="#fff" opacity="${o}"/>`;
const shadow = (y, rx) => `<ellipse cx="0" cy="${y}" rx="${rx}" ry="${rx * .16}" fill="#000" opacity=".22" filter="url(#soft)"/>`;

/* ---------------- Strawberry: second-year med student ---------------- */
function strawberry(o = {}) {
  const id = 'sb' + (uid++), body = 'M0 -196 C120 -262 262 -206 236 -56 C218 86 112 226 0 276 C-112 226 -218 86 -236 -56 C-262 -206 -120 -262 0 -196Z';
  const seeds = [[-176, -120], [-196, -20], [-150, 60], [176, -120], [196, -20], [150, 60], [-110, -196], [110, -196], [0, -170], [-60, 250], [60, 250], [-170, 130], [170, 130]]
    .map(([x, y]) => `<ellipse cx="${x}" cy="${y}" rx="7" ry="11" fill="#ffe680" stroke="#a80f28" stroke-width="3"/>`).join('');
  let leaves = '';
  for (let i = 0; i < 7; i++) leaves += `<path d="M0 -206 Q-34 -252 0 -330 Q34 -252 0 -206Z" transform="rotate(${-78 + i * 26} 0 -206)" fill="url(#gLeaf)" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>`;
  return `<g class="chr strawberry">
    ${o.legs ? shadow(430, 190) + legs(250, 62, 150, '#fff', '#c81c36') : ''}
    ${o.armL ? arm('armL', -214, 40, ...o.armL, '#c81c36') : ''}
    <path d="${body}" fill="url(#gBerry)" stroke="${INK}" stroke-width="8"/>
    <clipPath id="${id}"><path d="${body}"/></clipPath>
    <g clip-path="url(#${id})">
      ${seeds}
      <path d="M-280 96 L-66 70 L0 150 L66 70 L280 96 V320 H-280Z" fill="#fdfdfb" stroke="${INK}" stroke-width="6"/>
      <path d="M-66 70 L0 150 L66 70 L40 60 L0 104 L-40 60Z" fill="#dfe9ee" stroke="${INK}" stroke-width="5"/>
      <path d="M0 150 V320" stroke="#c9d4da" stroke-width="5"/><circle cx="16" cy="196" r="6" fill="#9fb0b8"/><circle cx="16" cy="236" r="6" fill="#9fb0b8"/>
      <rect x="-150" y="150" width="70" height="60" rx="6" fill="#fdfdfb" stroke="#b9c6cd" stroke-width="5"/><rect x="-136" y="128" width="9" height="40" rx="4" fill="#2f7fe0" stroke="${INK}" stroke-width="3"/>
      <path d="M40 -230 Q250 -220 250 20 L300 20 V-300 H40Z" fill="#7a0a1e" opacity=".28"/>
    </g>
    ${gloss(-128, -150, 62, 26, -34)}
    ${leaves}<path d="M-10 -306 q-6 -50 22 -66 l18 12 q-20 14 -14 54Z" fill="#5a8f2e" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>
    <ellipse cx="-138" cy="-6" rx="34" ry="20" fill="#ff9aa6" opacity=".8"/><ellipse cx="138" cy="-6" rx="34" ry="20" fill="#ff9aa6" opacity=".8"/>
    ${eyePair({ dx: 80, y: -72, r: 46, iris: '#3f8f4f', lashes: true, brow: o.brow || [0, 0], look: o.look || [0, 0], squash: o.squash || 1, browW: 11 })}
    ${mouth({ y: 34, w: 34, closed: o.mouth || 'smile', open: o.open || 0 })}
    ${o.extra || ''}
    ${o.armR ? arm('armR', 214, 40, ...o.armR, '#c81c36') : ''}
  </g>`;
}

/* ---------------- Banana: associate professor of occupational hygiene ---------------- */
function banana(o = {}) {
  const id = 'bn' + (uid++), body = 'M-46 -318 C-120 -150 -128 150 -44 286 C-14 322 44 318 66 270 C156 70 140 -190 34 -300 C10 -326 -30 -334 -46 -318Z';
  const mama = o.mama;
  return `<g class="chr banana">
    ${o.legs ? shadow(470, 150) + legs(290, 44, 150, '#3b2a20', '#c99a1a') : ''}
    ${o.armL ? arm('armL', -104, 70, ...o.armL, '#e0aa1e') : ''}
    <path d="M-52 -312 L-34 -388 L22 -392 L34 -302Z" fill="#7a5a26" stroke="${INK}" stroke-width="8" stroke-linejoin="round"/>
    <path d="${body}" fill="url(#gBanana)" stroke="${INK}" stroke-width="8"/>
    <clipPath id="${id}"><path d="${body}"/></clipPath>
    <g clip-path="url(#${id})">
      <path d="M70 -330 C190 -120 170 120 60 320 L200 320 V-330Z" fill="#b97f0e" opacity=".35"/>
      <path d="M-62 -290 C-110 -120 -110 120 -52 270" fill="none" stroke="#fff6bf" stroke-width="16" opacity=".7" stroke-linecap="round"/>
      <path d="M-70 300 Q0 262 80 300 V340 H-70Z" fill="#7a5a26"/>
      ${mama ? `<path d="M-160 96 Q0 60 160 96 V330 H-160Z" fill="#ff7fb0" stroke="${INK}" stroke-width="6"/><path d="M-160 150 Q0 120 160 150" fill="none" stroke="#fff" stroke-width="8" stroke-dasharray="4 22" stroke-linecap="round"/>`
      : `<path d="M-180 92 L-40 62 L4 132 L48 62 L180 92 V330 H-180Z" fill="#fdfdfb" stroke="${INK}" stroke-width="6"/>
      <path d="M-40 62 L4 132 L48 62 L30 54 L4 92 L-22 54Z" fill="#dfe9ee" stroke="${INK}" stroke-width="5"/>
      <path d="M-14 84 L22 84 L32 120 L4 214 L-24 120Z" fill="#b3202e" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/><path d="M-14 84 L22 84 L14 106 L-6 106Z" fill="#8c1420"/>
      <rect x="52" y="150" width="56" height="50" rx="6" fill="#fdfdfb" stroke="#b9c6cd" stroke-width="5"/><rect x="62" y="130" width="8" height="36" rx="4" fill="#d6332f" stroke="${INK}" stroke-width="3"/>`}
    </g>
    ${gloss(-58, -200, 20, 70, 8, .5)}
    ${mama ? `<path d="M-30 -330 l-56 -40 l8 62Z M-18 -330 l56 -44 l-4 64Z" fill="#ff4f8b" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/><circle cx="-24" cy="-326" r="16" fill="#ff86b0" stroke="${INK}" stroke-width="6"/>` : ''}
    ${eyePair({ dx: 46, y: -150, r: 31, iris: '#5b3a1c', glasses: !mama && !o.noGlasses, lashes: !!mama, browColor: mama ? INK : '#6f5a48', browW: mama ? 9 : 17, brow: o.brow || [0, 0], look: o.look || [0, 0], squash: o.squash || 1 })}
    ${mama ? '' : `<path d="M-4 -92 Q-40 -74 -70 -96 Q-46 -116 -4 -108 Q46 -116 62 -96 Q32 -74 -4 -92Z" fill="#6f5a48" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/>`}
    ${mouth({ y: mama ? -70 : -56, w: mama ? 22 : 26, closed: o.mouth || 'flat', open: o.open || 0, lips: mama ? '#d81e5b' : '' })}
    ${o.extra || ''}
    ${o.armR ? arm('armR', 112, 70, ...o.armR, '#e0aa1e') : ''}
  </g>`;
}

/* ---------------- Kiwi: the eternal student ---------------- */
function kiwi(o = {}) {
  const id = 'kw' + (uid++); let fuzz = '', dots = '';
  for (let i = 0; i < 64; i++) { const a = i / 64 * Math.PI * 2, x = 196 * Math.cos(a), y = 222 * Math.sin(a) + 10; fuzz += `M${x.toFixed(1)} ${y.toFixed(1)} l${(15 * Math.cos(a + .5)).toFixed(1)} ${(15 * Math.sin(a + .5)).toFixed(1)}`; }
  for (let i = 0; i < 46; i++) { const a = i * 2.39996, r = 60 + 128 * Math.sqrt((i + .5) / 46), x = r * Math.cos(a) * .98, y = r * Math.sin(a) * 1.1 + 10; if (y < 60 && Math.abs(x) < 150 && y > -150) continue; dots += `<path d="M${x.toFixed(1)} ${y.toFixed(1)} l5 9" stroke="#553316" stroke-width="4" stroke-linecap="round" opacity=".7"/>`; }
  return `<g class="chr kiwi">
    ${o.legs ? shadow(420, 180) + legs(220, 66, 170, '#2f7fe0', '#5a3a1a') : ''}
    ${o.armL ? arm('armL', -186, 60, ...o.armL, '#7a4e22') : ''}
    <path d="${fuzz}" stroke="#5a3a1a" stroke-width="6" stroke-linecap="round"/>
    <ellipse cx="0" cy="10" rx="196" ry="222" fill="url(#gKiwi)" stroke="${INK}" stroke-width="8"/>
    <clipPath id="${id}"><ellipse cx="0" cy="10" rx="196" ry="222"/></clipPath>
    <g clip-path="url(#${id})">
      ${dots}
      <path d="M40 -220 Q230 -200 230 40 L260 40 V-240Z" fill="#3d2410" opacity=".3"/>
      <path d="M-230 112 L-70 84 L0 196 L70 84 L230 112 V260 H-230Z" fill="#fdfdfb" stroke="${INK}" stroke-width="6"/>
      <path d="M-70 84 L0 196 L70 84 Q0 120 -70 84Z" fill="#57b85a" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/>
      <path d="M-24 110 v54 M24 110 v54" stroke="#fff" stroke-width="6" stroke-linecap="round"/>
      ${o.young ? '' : '<path d="M-200 -40 q26 -30 40 0 q-10 40 -40 40Z M200 -40 q-26 -30 -40 0 q10 40 40 40Z" fill="#cfc6bb" opacity=".85"/>'}
    </g>
    ${gloss(-104, -120, 54, 22, -36, .22)}
    <path d="M-60 -206 q10 -54 34 -30 q4 -50 32 -22 q14 -44 36 -8 q20 -24 26 22 q-64 -22 -128 38Z" fill="#3d2410" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>
    ${eyePair({ dx: 74, y: -52, r: 40, iris: '#3b7d2f', lid: o.lid === undefined ? .3 : o.lid, lidColor: '#7a4e22', browColor: '#2b1808', browW: 19, brow: o.brow || [0, 0], look: o.look || [0, 0], squash: o.squash || 1 })}
    ${o.young ? '' : '<g fill="#3d2410" opacity=".55">' + [[-64, 66], [-44, 80], [-20, 88], [6, 90], [30, 86], [52, 76], [68, 62], [-56, 44], [60, 44], [-30, 100], [20, 102]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="3.2"/>`).join('') + '</g>'}
    ${mouth({ y: 46, w: 32, closed: o.mouth || 'flat', open: o.open || 0 })}
    ${o.extra || ''}
    ${o.armR ? arm('armR', 186, 60, ...o.armR, '#7a4e22') : ''}
  </g>`;
}

const tear = (x, y, s = 1) => `<g transform="translate(${x} ${y}) scale(${s})"><g class="tear tf"><path d="M0 -26 Q22 14 0 28 Q-22 14 0 -26Z" fill="#9fe3ff" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/><ellipse cx="-5" cy="8" rx="4" ry="7" fill="#fff" opacity=".8"/></g></g>`;
const sweat = (x, y, s = 1) => `<g transform="translate(${x} ${y}) scale(${s})"><g class="sweat tf"><path d="M0 -22 Q18 10 0 22 Q-18 10 0 -22Z" fill="#d7f4ff" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/></g></g>`;

window.CAST = { strawberry, banana, kiwi, tear, sweat };
