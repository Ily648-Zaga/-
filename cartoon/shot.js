// node shot.js t1 t2 ... -> build/shot_<t>.jpg (проверочные кадры)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
  p.on('pageerror', e => console.log('ERR', e.message));
  await p.goto('file://' + __dirname + '/cartoon.html');
  for (const t of process.argv.slice(2)) { await p.evaluate(t => render(t), parseFloat(t)); await p.screenshot({ path: `${__dirname}/build/shot_${t}.jpg`, type: 'jpeg', quality: 80 }); }
  await b.close();
})();
