// Renders the motion comic frame by frame with headless Chromium.
//   node render.mjs --stills 0.5,1.2,3 --scale 0.5 --out /tmp/stills     (review frames)
//   node render.mjs --out /tmp/frames [--from 0 --to 12] [--workers 4]  (full frame sequence)
//   node render.mjs --cover --out out                                    (cover image for the Reel)
import { createRequire } from 'node:module';
import { execSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

// playwright may be installed globally (as in the cloud sandbox) or locally
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require('playwright')); }
catch { ({ chromium } = require(execSync('npm root -g').toString().trim() + '/playwright')); }

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const here = path.dirname(fileURLToPath(import.meta.url));
const out = arg('out', path.join(here, 'out', 'frames'));
const scale = +arg('scale', 1);
fs.mkdirSync(out, { recursive: true });

const W = Math.round(1080 * scale), H = Math.round(1920 * scale);
const browser = await chromium.launch();
const url = pathToFileURL(path.join(here, 'index.html')).href + `?render&scale=${scale}`;
const probe = await browser.newPage(); await probe.goto(url);
const { FPS, DUR } = await probe.evaluate(() => ({ FPS: window.FPS, DUR: window.DUR })); await probe.close();
const stills = arg('stills', null);
const cover = process.argv.includes('--cover');
const jobs = cover ? [{ t: 13.25, name: 'cover.jpg' }] : stills
  ? stills.split(',').map(s => ({ t: +s, name: `t${(+s).toFixed(2).padStart(5, '0')}.png` }))
  : Array.from({ length: Math.round((+arg('to', DUR) - +arg('from', 0)) * FPS) }, (_, i) => {
      const f = Math.round(+arg('from', 0) * FPS) + i;
      return { t: f / FPS, name: `f${String(f).padStart(5, '0')}.jpg` };
    });

const workers = Math.min(+arg('workers', 4), jobs.length);
let done = 0; const t0 = Date.now();
await Promise.all(Array.from({ length: workers }, async (_, w) => {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on('pageerror', e => console.error('PAGE ERROR', e.message));
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(async () => { await Promise.all([...document.fonts].map(f => f.load())); });
  for (let i = w; i < jobs.length; i += workers) {
    const j = jobs[i];
    await page.evaluate(t => window.seek(t), j.t);
    if (cover) await page.evaluate(() => { document.querySelector('#cover').style.display = 'block'; });
    await page.screenshot(j.name.endsWith('.png')
      ? { path: path.join(out, j.name) }
      : { path: path.join(out, j.name), type: 'jpeg', quality: 96 });
    if (++done % 100 === 0) console.log(`${done}/${jobs.length}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  await page.close();
}));
await browser.close();
console.log(`rendered ${jobs.length} frames -> ${out} in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
