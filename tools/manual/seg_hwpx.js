// '업체 보고서(한글 파일) 내려받기' 장면만 따로 찍음 → vid/seg_raw.mp4 · vid/seg.ass · vid/seg.json. 예전 녹화본 사이에 끼울 때 씀(README '장면 끼우기')
// 순서: python3 voice.py make → PACE=calib node seg_hwpx.js → node seg_hwpx.js → burn.sh → splice.py
// DEMO_NOW 로 예전 녹화 때의 시각을 주면 날짜 표시가 같아져 이음매가 안 보임
const { start, writeAss } = require('./rec'); const fs = require('fs'); const { hwpxScene } = require('./video');
const all = JSON.parse(fs.readFileSync('vid/voice.json', 'utf8'));
const voice = { ...all, caps: all.caps.filter((x) => x.text.startsWith('업체 상세의 [보고서]') || x.text.startsWith('내려받은 파일을')) };
(async () => {
  const v = await start('vid/seg_raw.mp4', null, voice); const p = v.p;
  const tap = async (sel, n = 0, ms = 500) => { await p.evaluate(([s, n]) => document.querySelectorAll(s)[n].click(), [sel, n]); await p.waitForTimeout(ms); };
  // 이 장면 앞까지 전체 녹화가 화면에 남기는 변화를 그대로 되풀이 (기간 · 관련 있음 · 관련 없음 · 되돌리기 · 검색)
  await tap('#periodSeg [data-p="all"]'); await tap('#periodSeg [data-p="7d"]');
  await tap('#feed .item [data-act="reviewed"]', 2, 900);
  await tap('#feed .item [data-act="dismissed"]', 3, 700); await tap('#drForm input[value="mention"]'); await tap('#modal .btn.primary', 0, 900);
  await tap('#doneWrap summary'); await tap('#doneWrap [data-act="new"]', 0, 900);
  await p.evaluate(() => scrollTo(0, 0)); await p.waitForTimeout(400);
  await v.click('#coFind', { after: 300 }); await v.type('도레', 60); await p.waitForTimeout(700); await v.click('#coFindSug > button', { nth: 0, after: 1200 });
  await v.click('#drawerClose', { after: 1500 });
  v.setChapter('1  업체 리스크');
  const t1 = v.now();
  await hwpxScene(v);
  await v.cap('');
  const t2 = v.now(); await p.waitForTimeout(800);
  const r = await v.stop();
  writeAss(v.caps, 'vid/seg.ass', r.seconds);
  fs.writeFileSync('vid/seg.json', JSON.stringify({ t1, t2, caps: v.caps }, null, 1));
  if (process.env.PACE === 'calib') fs.writeFileSync('vid/pace.json', JSON.stringify(v.caps.map((c) => { const A = (c.hT ?? c.end) - c.start; const f = c.W ? Math.min(1, Math.max(0.65, (c.vd + 1.15 - (A - c.W / 1000)) / (c.W / 1000))) : 1; return { text: c.text, f: Math.round(f * 100) / 100 }; }), null, 1));
  console.log(JSON.stringify(r), 't1', t1.toFixed(2), 't2', t2.toFixed(2), v.caps.map((c) => [c.start.toFixed(2), c.end.toFixed(2), c.vd]));
})();
