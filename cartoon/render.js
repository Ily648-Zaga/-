// node render.js -> build/video.mp4 (4 параллельных воркера рисуют кадры в ffmpeg)
const { chromium } = require('playwright'); const { spawn } = require('child_process'); const fs = require('fs');
const TL = JSON.parse(fs.readFileSync(__dirname + '/build/timeline.json')); const FPS = TL.fps, NF = Math.ceil(TL.total * FPS), K = 4;
(async () => {
  const b = await chromium.launch();
  await Promise.all([...Array(K).keys()].map(async k => {
    const a = Math.floor(NF * k / K), e = Math.floor(NF * (k + 1) / K);
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', FPS, '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', `${__dirname}/build/part${k}.mp4`], { stdio: ['pipe', 'inherit', 'inherit'] });
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    await p.goto('file://' + __dirname + '/cartoon.html');
    for (let i = a; i < e; i++) {
      await p.evaluate(t => render(t), i / FPS);
      const buf = await p.screenshot({ type: 'jpeg', quality: 95 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    }
    ff.stdin.end(); await new Promise(r => ff.on('close', r));
  }));
  await b.close();
  fs.writeFileSync(__dirname + '/build/parts.txt', [...Array(K).keys()].map(k => `file 'part${k}.mp4'`).join('\n'));
})();
