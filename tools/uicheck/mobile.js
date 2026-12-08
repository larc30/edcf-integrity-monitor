// 휴대폰 화면 점검 (JG css 전체 점검의 휴대폰 편). node tools/uicheck/mobile.js <주소> <캡처 폴더>   · THEME=light 를 붙이면 밝은 화면
//   옆으로 넘침: 페이지가 화면 폭보다 넓은지, 화면 밖으로 나간 요소(옆으로 미는 칸 안은 제외)
//   잘린 글자: 말줄임(…)으로 잘린 글자 · 칸에 눌려 가려진 글자
//   누르기: 버튼·고르기 칸이 28px 보다 작은 것
//   팝업·오른쪽 창: 화면보다 넓거나, 화면보다 긴데 안에서 밀리지 않는 것
const { chromium, devices } = require('playwright'); const fs = require('fs');
// DEVICE='iPad Air 11'(세로 820×1106) · 'iPad Air 11 landscape'(가로 1180×748): 사파리 주소 줄을 뺀 보이는 크기
const IPAD = { userAgent: devices['iPad Pro 11'].userAgent, deviceScaleFactor: 2, isMobile: true, hasTouch: true };
const DEV = { ...devices, 'iPad Air 11': { ...IPAD, viewport: { width: 820, height: 1106 } }, 'iPad Air 11 landscape': { ...IPAD, viewport: { width: 1180, height: 748 } } };
const measure = (rootSel) => {
  const R = document.querySelector(rootSel); if (!R) return null;
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const vis = (el) => { const r = el.getBoundingClientRect(), c = getComputedStyle(el); return r.width > 1 && r.height > 1 && c.visibility !== 'hidden' && c.display !== 'none' && +c.opacity > 0.05; };
  const name = (el) => (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '') || el.tagName.toLowerCase();
  const txt = (el) => (el.innerText || el.value || el.placeholder || '').trim().replace(/\s+/g, ' ').slice(0, 16);
  const scrollsX = (el) => { for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) { const c = getComputedStyle(a); if (/(auto|scroll)/.test(c.overflowX) && a.scrollWidth > a.clientWidth + 1) return true; } return false; };
  const clippedBy = (el) => { for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) { const c = getComputedStyle(a); if (/(hidden|clip)/.test(c.overflowX)) { const r = a.getBoundingClientRect(), e = el.getBoundingClientRect(); if (e.right > r.right + 1 || e.left < r.left - 1) return a; } } return null; };
  const skip = '.leaflet-container, svg, .radar, .rp-page, iframe, .itip > .tip';
  const out = [], cut = [], hid = [], tiny = [];
  R.querySelectorAll('*').forEach((el) => {
    if (!vis(el) || el.closest(skip)) return;
    const r = el.getBoundingClientRect();
    if ((r.right > vw + 1 || r.left < -1) && !scrollsX(el) && r.width < vw * 3 && !clippedBy(el)) out.push(`${name(el)} "${txt(el)}" (${Math.round(r.left)}~${Math.round(r.right)} / ${vw})`);
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own) {
      const c = getComputedStyle(el);
      if (el.scrollWidth > el.clientWidth + 1 && /(hidden|clip)/.test(c.overflowX)) cut.push(`${name(el)} "${txt(el)}"`);
      else { const a = clippedBy(el); if (a && !scrollsX(el)) hid.push(`${name(el)} "${txt(el)}" ← ${name(a)}`); }
    }
    if (el.matches('button, select, a.btn, input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=hidden])') && (r.height < 27.5 || r.width < 27.5) && !el.matches('.itip, .ev-more, .d-back, .pl-nt, .pname, .co-name, .cn, .x, .kw-x') && !own) tiny.push(`${Math.round(r.width)}×${Math.round(r.height)} ${name(el)}`);
    else if (el.matches('button, select, a.btn') && r.height < 27.5 && !el.matches('.itip, .ev-more, .d-back, .pl-nt, .pname, .co-name, .cn, .lnk, .linkbtn')) tiny.push(`${Math.round(r.width)}×${Math.round(r.height)} ${name(el)} "${txt(el)}"`);
  });
  const box = R.getBoundingClientRect(), cs = getComputedStyle(R), frame = [];
  if (R.matches('#modal, #drawer')) {
    if (box.width > vw + 1) frame.push(`폭 ${Math.round(box.width)} > 화면 ${vw}`);
    if (R.scrollHeight > R.clientHeight + 1 && !/(auto|scroll)/.test(cs.overflowY)) frame.push('길지만 안에서 밀리지 않음');
    if (box.bottom > vh + 1 || box.top < -1) frame.push(`화면 밖 ${Math.round(box.top)}~${Math.round(box.bottom)} / ${vh}`);
  }
  const uniq = (l, n = 8) => { const u = [...new Set(l)]; return u.slice(0, n).concat(u.length > n ? [`외 ${u.length - n}`] : []); };
  return { page: document.documentElement.scrollWidth - vw, out: uniq(out), cut: uniq(cut, 10), hid: uniq(hid), tiny: uniq(tiny), frame };
};
(async () => {
  const base = process.argv[2] || 'http://localhost:8765', out = process.argv[3] || '/tmp/uimobile'; fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const errs = []; let bad = 0;
  const fresh = async (view) => {
    const p = await (await b.newContext(DEV[process.env.DEVICE || 'iPhone 13'])).newPage(); p.on('pageerror', (e) => errs.push(view + ': ' + e.message)); p.on('dialog', (d) => d.dismiss().catch(() => {}));
    await p.goto(base + '/index.html?demo=1'); await p.waitForTimeout(2600); if (process.env.THEME) await p.evaluate((t) => { document.documentElement.dataset.theme = t; }, process.env.THEME);
    if (view === 'geo') { await p.evaluate(() => [...document.querySelectorAll('button, a')].find((e) => /수원국/.test(e.textContent) && e.offsetParent)?.click()); await p.waitForTimeout(3500); }
    else if (view !== 'home') { await p.evaluate(() => document.querySelector('#btnAdmin')?.click()); await p.waitForTimeout(500); await p.evaluate((v) => document.querySelector(`#tabs [data-view="${v}"]`)?.click(), view); await p.waitForTimeout(1200); }
    return p; };
  const look = async (p, name, root) => {
    await p.waitForTimeout(500); const m = await p.evaluate(measure, root).catch((e) => ({ err: String(e.message).split('\n')[0] }));
    if (!m) { console.log(`■ ${name}: (없음 ${root})`); return; }
    const whole = root === 'main' || root.startsWith('#view');
    await p.screenshot({ path: `${out}/${name}.png`, fullPage: whole }).catch(() => {});
    if (m.err) { console.log(`■ ${name}: 재지 못함 ${m.err}`); return; }
    const lines = [];
    if (m.page > 1) lines.push(`  페이지가 옆으로 ${m.page}px 넘침`);
    if (m.frame.length) lines.push('  창: ' + m.frame.join(' · '));
    if (m.out.length) lines.push('  화면 밖: ' + m.out.join(' · '));
    if (m.hid.length) lines.push('  가려진 글자: ' + m.hid.join(' · '));
    if (m.tiny.length) lines.push('  작은 버튼: ' + m.tiny.join(' · '));
    bad += lines.length;
    console.log(`■ ${name}${lines.length ? '\n' + lines.join('\n') : '  이상 없음'}${m.cut.length ? '\n  (말줄임) ' + m.cut.join(' · ') : ''}`); };
  const step = async (name, fn) => { try { await fn(); } catch (e) { console.log(`■ ${name}: 열지 못함 ${String(e.message).split('\n')[0]}`); } };
  const closeModal = async (p) => { await p.evaluate(() => document.querySelector('#modalBg').classList.remove('open')); await p.waitForTimeout(200); };
  const closeDrawer = async (p) => { await p.evaluate(() => document.querySelector('#drawerClose')?.click()); await p.waitForTimeout(300); };
  const js = (p, f, a) => p.evaluate(f, a);
  const tap = (p, sel) => p.evaluate((s) => { const e = document.querySelector(s); if (!e) throw new Error('없음 ' + s); e.click(); }, sel);

  let p = await fresh('home');
  await step('01-업체화면', () => look(p, '01-업체화면', 'main'));
  await step('02-보고서', async () => { await tap(p, '#btnReport'); await p.waitForTimeout(1500); await look(p, '02-보고서', '#modal'); await closeModal(p); });
  await step('03-공식제재명단', async () => { await tap(p, '#noteCard'); await p.waitForTimeout(700); await js(p, () => document.querySelectorAll('#modal details').forEach((d) => { d.open = true; })); await look(p, '03-공식제재명단', '#modal'); });
  await step('04-MDB', async () => { await tap(p, '#dcMdb'); await look(p, '04-MDB', '#modal'); await tap(p, '#mkBack'); await p.waitForTimeout(300); });
  await step('05-EXIMIIS붙여넣기', async () => { await js(p, () => { document.querySelectorAll('#modal details').forEach((d) => { d.open = true; }); document.querySelector('#edcfPaste').click(); }); await look(p, '05-EXIMIIS붙여넣기', '#modal'); await closeModal(p); });
  await step('06-판단가이드', async () => { await tap(p, '#btnGuide'); await look(p, '06-판단가이드', '#modal'); await closeModal(p); });
  await step('07-등급별업체', async () => { await tap(p, '#kboard .rk.red'); await p.waitForTimeout(600); await look(p, '07-등급별업체', '#drawer'); await closeDrawer(p); });
  await step('08-업체상세', async () => { await tap(p, '#radarNames .rn-chip'); await p.waitForTimeout(900); await look(p, '08-업체상세', '#drawer'); await closeDrawer(p); });
  await step('09-사업상세', async () => { await tap(p, '#projectMap .pj'); await p.waitForTimeout(900); await look(p, '09-사업상세', '#drawer'); await closeDrawer(p); });
  await step('10-관련없음이유', async () => { await tap(p, '#feed .act-no'); await look(p, '10-관련없음이유', '#modal'); await closeModal(p); });
  await step('11-계정메뉴', async () => { await js(p, () => { window.scrollTo(0, 0); document.querySelector('#acct').open = true; }); await look(p, '11-계정메뉴', '#acct .acct-menu'); await js(p, () => { document.querySelector('#acct').open = false; }); });
  await step('12-상단검색', async () => { await p.fill('#coFind', '건설'); await p.waitForTimeout(500); await look(p, '12-상단검색', '#coFindSug'); await p.fill('#coFind', ''); });
  await p.close();

  p = await fresh('geo');
  await step('15-수원국화면', () => look(p, '15-수원국화면', 'main'));
  await step('16-등급별나라', async () => { await tap(p, '#gboard .rk.on'); await p.waitForTimeout(700); await look(p, '16-등급별나라', '#drawer'); await closeDrawer(p); });
  await step('17-나라펼침', async () => { await tap(p, '#geoProjects .gc-h'); await p.waitForTimeout(1200); await look(p, '17-나라펼침', 'main'); });
  await p.close();

  p = await fresh('companies');
  await step('20-업체관리', () => look(p, '20-업체관리', '#view-companies'));
  await step('21-상세필터', async () => { await tap(p, '#fMoreBtn'); await look(p, '21-상세필터', '#view-companies'); });
  await step('22-업체추가', async () => { await tap(p, '#btnAddCompany'); await look(p, '22-업체추가', '#modal'); await closeModal(p); });
  await step('23-업체수정', async () => { await js(p, () => (document.querySelector('#coTable tbody tr td .co-name') || document.querySelector('#coTable tbody tr td:nth-child(2) button')).click()); await look(p, '23-업체수정', '#modal'); await closeModal(p); });
  await step('24-일괄등록', async () => { await tap(p, '#btnBulk'); await look(p, '24-일괄등록', '#modal'); await closeModal(p); });
  await step('25-DART고르기', async () => { await tap(p, '#btnDartPick'); await look(p, '25-DART고르기', '#modal'); await closeModal(p); });
  await step('26-사업자번호중복', async () => { await js(p, () => [...document.querySelectorAll('#view-companies button')].find((e) => /사업자번호 중복/.test(e.textContent))?.click()); await look(p, '26-사업자번호중복', '#modal'); await closeModal(p); });
  await p.close();

  p = await fresh('projects');
  await step('30-사업관리-목록', async () => { await js(p, () => [...document.querySelectorAll('#view-projects button')].find((e) => e.textContent.trim() === '목록')?.click()); await look(p, '30-사업관리-목록', '#view-projects'); });
  await step('30b-목록-펼침', async () => { await tap(p, '.pl-caret'); await look(p, '30b-목록-펼침', '#view-projects'); });
  await step('31-사업관리-카드', async () => { await js(p, () => [...document.querySelectorAll('#view-projects button')].find((e) => e.textContent.trim() === '카드')?.click()); await look(p, '31-사업관리-카드', '#view-projects'); });
  await step('32-사업등록', async () => { await tap(p, '#btnAddProject'); await p.waitForTimeout(1500); await look(p, '32-사업등록', '#modal'); await closeModal(p); });
  await p.close();

  p = await fresh('settings');
  await step('40-설정', () => look(p, '40-설정', '#view-settings'));
  await step('41-설정-고급', async () => { await js(p, () => { const d = document.querySelector('#advCard'); d.open = true; d.dispatchEvent(new Event('toggle')); }); await p.waitForTimeout(1200); await look(p, '41-설정-고급', '#view-settings'); });
  await step('42-메일미리보기', async () => { await js(p, () => window.scrollTo(0, 0)); await tap(p, '#btnPreview'); await p.waitForTimeout(1500); await look(p, '42-메일미리보기', '#modal'); await closeModal(p); });
  await p.close();

  console.log(`\n어긋난 묶음 ${bad}개 · 화면 오류 ${errs.length ? errs.join(' / ') : '없음'}`); await b.close();
})();
