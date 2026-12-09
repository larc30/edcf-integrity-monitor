// EDCF RADAR 시연 동영상 시나리오. node video.js → vid/raw.mp4 + vid/cap.ass
const { start, writeAss } = require('./rec');
const fs = require('fs'); const path = require('path');
// 음성: python3 voice.py make 로 만든 vid/voice.json 이 있으면 문장 길이에 맞춰 장면을 기다림 (VOICE=0 이면 끔)
// 음성판 순서: voice.py make → PACE=calib node video.js(속도 재기) → node video.js → burn.sh → voice.py mix
const voice = process.env.VOICE !== '0' && fs.existsSync('vid/voice.json') ? JSON.parse(fs.readFileSync('vid/voice.json', 'utf8')) : null;
const vms = (key, min) => (voice ? Math.max(min, Math.round(voice.marks[key].dur * 1000) + 900) : min);
// 업체별 보고서(한글 파일) 내려받기. 대시보드 맨 위 · 창이 닫힌 상태에서 시작해 같은 상태로 끝남 (seg_hwpx.js 가 이 장면만 따로 찍어 예전 녹화본에 끼움)
// 한글에서 연 모습은 tools/manual/hwpx-doc-1.png, -2.png … 가 있을 때만 보여 줌 (한글에서 PDF·그림으로 저장한 것. 이 작업 환경에는 한글 글꼴이 없어 직접 못 그림)
async function hwpxScene(v) {
  const p = v.p;
  await v.cap('업체 상세의 [보고서]를 누르면\n그 업체의 리스크 보고서를 한글 파일로 내려받습니다.');
  await v.click('#radarNames .rn-chip', { nth: 0, after: 1500 });
  await v.move('#dHwpx'); await v.wait(700);
  await p.evaluate(() => { const f = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = function () { if (this.download) window.__dlName = this.download; return f.call(this); }; }); // 파일 이름은 화면이 붙인 것을 읽음
  const dl = p.waitForEvent('download', { timeout: 8000 }).catch(() => null);
  await v.click('#dHwpx', { after: 400, keep: true });
  const d = await dl; const file = (await p.evaluate(() => window.__dlName)) || '리스크 모니터링 보고서.hwpx';
  if (d) await d.saveAs(path.join('vid', file)).catch(() => {});
  // 내려받은 파일 표시(브라우저의 다운로드 알림 자리: 화면만 찍으면 안 보여서 녹화에서만 그려 줌)
  await p.evaluate((file) => {
    const st = document.createElement('style'); st.id = 'mkDlCss';
    st.textContent = `#mkDl{position:fixed;left:26px;bottom:26px;z-index:2147483400;display:flex;align-items:center;gap:14px;padding:14px 20px 14px 16px;border-radius:14px;background:#fff;color:#1B2333;box-shadow:0 14px 40px rgba(0,0,0,.5);font-family:"Pretendard Variable",sans-serif;opacity:0;transform:translateY(14px);transition:opacity .3s,transform .3s}
      #mkDl.on{opacity:1;transform:none} #mkDl .ic{width:46px;height:52px;border-radius:7px;background:#2F6FED;color:#fff;display:grid;place-items:center;font-size:11.5px;font-weight:800;letter-spacing:.01em} #mkDl b{display:block;font-size:17px;font-weight:700} #mkDl span{font-size:14px;color:#5B6577}
      #mkDoc{position:fixed;inset:0;z-index:2147483450;background:rgba(6,10,20,.84);display:grid;place-items:center;opacity:0;transition:opacity .35s;pointer-events:none} #mkDoc.on{opacity:1}
      #mkDoc .pg{width:880px;height:770px;overflow:hidden;border-radius:6px;background:#fff;box-shadow:0 20px 60px rgba(0,0,0,.6)} #mkDoc img{display:block;width:100%;will-change:transform}`;
    document.head.appendChild(st);
    const c = document.createElement('div'); c.id = 'mkDl'; c.innerHTML = `<div class="ic">HWPX</div><div><b></b><span>다운로드 완료</span></div>`; c.querySelector('b').textContent = file;
    document.body.appendChild(c); requestAnimationFrame(() => c.classList.add('on'));
  }, file);
  await v.wait(1500);
  await v.cap('내려받은 파일을 한글에서 열면\n기업 개요와 참여 사업, 리스크 세부사항이 양식에 채워져 있습니다.');
  const docs = [1, 2, 3].map((i) => path.join(__dirname, `hwpx-doc-${i}.png`)).filter((f) => fs.existsSync(f));
  if (docs.length) {
    await v.moveXY(1500, 700, 500);
    await p.evaluate((src) => { const d = document.createElement('div'); d.id = 'mkDoc'; d.innerHTML = `<div class="pg"><img src="${src}"></div>`; document.body.appendChild(d); requestAnimationFrame(() => d.classList.add('on')); }, 'data:image/png;base64,' + fs.readFileSync(docs[0]).toString('base64'));
    const each = Math.max(2600, (v.voice ? v.voice.caps.find((x) => x.text.startsWith('내려받은 파일을'))?.dur * 1000 + 600 : 6000) / docs.length);
    for (let i = 0; i < docs.length; i++) {
      if (i) await p.evaluate((src) => { const im = document.querySelector('#mkDoc img'); im.style.transition = 'none'; im.style.transform = 'none'; im.src = src; }, 'data:image/png;base64,' + fs.readFileSync(docs[i]).toString('base64'));
      await v.pause(700);
      await p.evaluate((ms) => { const im = document.querySelector('#mkDoc img'), d = Math.max(0, im.getBoundingClientRect().height - 770); im.style.transition = `transform ${ms}ms ease-in-out`; im.style.transform = `translateY(${-d}px)`; }, each - 1300);
      await v.pause(each - 700);
    }
    await v.hold(0.2);
    await p.evaluate(() => document.querySelector('#mkDoc').classList.remove('on')); await v.pause(400);
  } else { await v.move('#mkDl', { fx: .93, fy: .8 }); await v.wait(2600); }
  await v.hold(0.3);
  await p.evaluate(() => document.querySelector('#mkDl').classList.remove('on'));
  await v.click('#drawerClose', { after: 500 });
  await p.evaluate(() => { document.querySelector('#mkDl')?.remove(); document.querySelector('#mkDoc')?.remove(); document.querySelector('#mkDlCss')?.remove(); });
}
module.exports = { hwpxScene };
if (require.main === module) (async () => {
  const v = await start('vid/raw.mp4', ['EDCF RADAR', '사용 안내', '업체 · 수원국 리스크 모니터링  |  화면 예시는 가상 데이터입니다'], voice); const p = v.p; const fails = [];
  const step = async (name, fn) => { try { await fn(); } catch (e) { fails.push(name + ': ' + String(e.message).split('\n')[0]); } };
  const closeDrawer = async () => { await v.hold(0.3); await v.click('#drawerClose', { after: 500 }); }; // 말이 끝나면 바로 닫음(닫는 동작이 문장 사이 쉼이 됨)
  const closeModal = async () => { await v.hold(0.3); await v.click('#modalClose', { after: 500 }); };
  const READ = 3400; // 자막 한 줄을 읽는 시간

  await v.wait(500); v.mark('intro'); await v.cardOff(vms('intro', 3400) - 500); // 제목 카드는 녹화 시작 전에 이미 떠 있음

  // ─────────────── 1. 업체 리스크 화면
  v.setChapter('1  업체 리스크');
  await step('개요', async () => {
    await v.cap('업체 리스크 화면입니다.\n참여 업체에 걸린 제재 · 수사 이슈를 매일 모아 등급으로 보여 줍니다.');
    await v.move('#kboard', { ms: 900 }); await v.wait(1200); await v.move('#radar', { ms: 900 }); await v.wait(900); await v.move('.d-projects', { ms: 900, fy: .3 }); await v.wait(1400);
  });
  await step('범위', async () => {
    await v.cap('보기 범위를 바꾸면 아래 숫자와 목록이 모두 그 범위로 바뀝니다.');
    await v.click('#scopeSeg [data-s="all"]', { after: 2200 }); await v.click('#scopeSeg [data-s="mine"]', { after: 1600 });
  });
  await step('등급', async () => {
    await v.cap('업체 등급입니다. 경고는 지금 유효한 제재,\n주의는 제재로 이어질 수 있는 진행 중 사안입니다.');
    await v.move('#kboard .rk.red'); await v.wait(1500); await v.move('#kboard .rk.orange'); await v.wait(1500); await v.move('#wkCard', { fy: .55 }); await v.wait(1200);
    await v.cap('등급 숫자를 누르면 그 등급의 업체 목록이 오른쪽에 열립니다.');
    await v.click('#kboard .rk.red', { after: 2600 });
    await v.cap('업체를 누르면 이슈, 업체 정보, 참여 사업, 검사 결과를 볼 수 있습니다.');
    await v.click('#drawerBody .rl-row', { after: 1800 });
    await v.move('#dFeed .item', { fx: .3 }); await v.wait(1200); await v.move('.d-info'); await v.wait(1100); await v.move('#drawerBody .ck-grid'); await v.wait(1500);
    await v.cap('창은 오른쪽 위 X 로 닫습니다.');
    await closeDrawer();
  });
  await step('레이더', async () => {
    await v.cap('레이더의 점은 경고 · 주의 업체입니다.\n마우스를 올리면 이름이 보이고, 누르면 업체 상세가 열립니다.');
    await v.move('#radar .rdot.orange', { nth: 0 }); await v.wait(1500); await v.move('#radar .rdot.orange', { nth: 2 }); await v.wait(1400);
    await v.move('#radarNames .rn-chip', { nth: 0 }); await v.wait(1100); await v.move('#radarNames .rn-chip', { nth: 3 }); await v.wait(1300);
  });
  await step('사업', async () => {
    await v.cap('사업 카드에 마우스를 올리면 그 사업의 업체만 레이더에 남습니다.');
    await v.move('#projectMap .pj', { nth: 1, fx: .6, fy: .3 }); await v.wait(1800); await v.move('#projectMap .pj', { nth: 2, fx: .6, fy: .3 }); await v.wait(1600);
    await v.cap('카드를 누르면 역할별 참여 업체와 그 사업의 이슈가 보입니다.');
    await v.click('#projectMap .pj', { nth: 1, fx: .6, fy: .25, after: 2200 }); await v.move('#drawerBody .pd-grp', { nth: 1 }); await v.wait(1800);
    await closeDrawer();
  });
  await step('공식 명단', async () => {
    await v.cap('공식 제재 명단에서는 EXIMIIS · 조달청 · MDB 명단에\n걸린 업체를 출처별로 봅니다.');
    await v.click('#noteCard', { after: 2000 }); await v.move('#modal .oc-src', { nth: 0, fx: .3 }); await v.wait(1300); await v.move('#modal .oc-src', { nth: 1, fx: .3 }); await v.wait(1300);
    await v.cap('EXIMIIS 명단은 내려받은 엑셀을 여기서 올립니다.');
    await v.click('#modal details.oc-more summary', { after: 2400 });
    await closeModal();
  });
  await step('이슈', async () => {
    await v.cap('아래에는 새로 잡힌 이슈가 모입니다.\n담당자가 이 업체 이야기가 맞는지 판단해 줍니다.');
    await v.scrollToSel('#issuesCard', 96, 1100); await v.move('#feed .item', { nth: 0, fx: .35 }); await v.wait(2600);
    await v.cap('기간을 바꿔 볼 수 있습니다. 공식 제재 기록은 기간과 관계없이 항상 보입니다.');
    await v.click('#periodSeg [data-p="all"]', { after: 1400 }); await v.click('#periodSeg [data-p="7d"]', { after: 1500 });
    await v.cap('이 업체 이야기가 맞으면 [관련 있음]을 누릅니다.\n등급은 유지되고 목록에서 빠집니다.');
    await v.move('#feed .item [data-act="reviewed"]', { nth: 2 }); await v.wait(1500); await v.click('#feed .item [data-act="reviewed"]', { nth: 2, after: 2400 });
    await v.cap('이 업체 이야기가 아니면 [관련 없음]을 누르고 이유를 고릅니다.');
    await v.click('#feed .item [data-act="dismissed"]', { nth: 3, after: 1500 });
    await v.click('#drForm input[value="mention"]', { after: 1300 });
    await v.cap('이유를 고르면 등급 계산에서 빠지고, AI가 비슷한 기사를 걸러낼 때 참고합니다.');
    await v.move('#modal .btn.primary'); await v.wait(1700); await v.click('#modal .btn.primary', { after: 2300 });
    await v.cap('잘못 눌렀으면 아래 접힌 칸을 펼쳐 [되돌리기]를 누릅니다.');
    await v.scrollTo(await p.evaluate(() => document.querySelector('.issue-foot').getBoundingClientRect().top + scrollY - 500), 700);
    await v.click('#doneWrap summary', { after: 1500 }); await v.click('#doneWrap [data-act="new"]', { after: 2200 });
    await v.cap('헷갈릴 때는 공통 [판단 가이드]를 참고합니다.');
    await v.scrollToSel('#issuesCard', 96, 600); await v.click('#btnGuide', { after: 2400 }); await closeModal();
  });
  await step('검색', async () => {
    await v.cap('위쪽 검색창에서 업체명이나 사업자번호로 바로 찾을 수 있습니다.');
    await v.scrollTo(0, 700);
    await v.click('#coFind', { after: 400 }); await v.type('도레'); await v.wait(800); await v.click('#coFindSug > button', { nth: 0, after: 1700 }); await closeDrawer();
  });
  await step('업체 보고서', () => hwpxScene(v));
  await step('스캔', async () => {
    await v.cap('[지금 스캔]을 누르면 업체를 바로 다시 검사합니다 (관리자).\n끝나면 화면이 자동으로 바뀝니다.');
    await v.click('#btnScan', { after: 1200 }); await v.move('#jobState'); await v.pause(5200);
    await v.cap('진행 중에는 [중지]로 멈출 수 있습니다.');
    await v.click('#btnStop', { after: 3600 });
  });
  await step('보고서', async () => {
    await v.cap('[보고서]는 지금 상태를 PDF 로 만듭니다.\n범위와 기간을 고르면 미리보기가 바로 바뀝니다.');
    await v.wait(600); await v.click('#btnReport', { after: 2600 }); await v.click('#rpForm input[type=checkbox]', { nth: 0, after: 2200 });
    await v.cap('[PDF로 저장]을 누르면 인쇄 창에서 PDF 로 저장합니다.');
    await v.move('#modal .btn.primary'); await v.wait(1500);
  });

  // ─────────────── 2. 수원국 리스크 화면
  // 장 카드가 가린 동안 보고서 창을 닫고 수원국 화면을 미리 열어 둠(창을 닫고 지도를 받는 시간이 빈 시간으로 보이지 않게)
  await v.card('2', '수원국 리스크', '사업지 주변의 여행경보 · 재해 · 분쟁', 2700, { during: () => p.evaluate(() => { document.querySelector('#modalClose').click(); document.querySelector('#modeSwitch [data-view="geo"]').click(); }) });
  v.setChapter('2  수원국 리스크');
  await step('수원국 개요', async () => {
    await v.cap('수원국 리스크 화면입니다.\n사업지 주변의 여행경보 · 재해 · 분쟁 · 감염병을 지도로 봅니다.');
    await v.move('#geoMap', { ms: 900 }); await v.wait(3600);
    await v.cap('왼쪽은 등급별 나라 수와 최근 7일 사건입니다.\n종류를 누르면 그 종류만 보입니다.');
    await v.move('#gboard .rk.orange'); await v.wait(1300); await v.click('#evSummary .ev-chip', { nth: 4, after: 1800 }); await v.click('#evSummary .ev-chip', { nth: 0, after: 1300 });
  });
  await step('나라·사업', async () => {
    await v.cap('나라를 누르면 그 나라로 확대되고 사업이 펼쳐집니다.');
    await v.click('#geoProjects .gc-h', { nth: 0, after: 3600 });
    await v.cap('사업을 누르면 사업지 둘레 500km 안의 사건과 거리,\n등급 근거가 보입니다.');
    await v.click('#geoProjects .gc.open [data-gpid]', { after: 3200 }); await v.move('#geoMap', { fx: .5, fy: .45 }); await v.wait(2600);
    await v.cap('뒤로 버튼은 한 단계씩 되돌아갑니다: 사업 → 나라 → 전체 지도.');
    await v.click('#mapAll', { after: 2400 }); await v.click('#mapAll', { after: 2600 });
  });
  await step('등급별 나라', async () => {
    await v.cap('등급을 누르면 그 등급의 나라와 이유를 볼 수 있습니다.');
    await v.click('#gboard .rk.orange', { after: 2600 });
    await v.cap('나라 카드를 누르면 창이 닫히고 지도가 그 나라로 이동합니다.');
    await v.move('#drawerBody [data-glc]', { nth: 1, fx: .4 }); await v.wait(1500);
    await v.click('#drawerBody [data-glc]', { nth: 1, fx: .4, after: 3200 }); await v.click('#mapAll', { after: 2200 });
  });
  await step('이벤트', async () => {
    await v.cap('아래 사건 목록도 [관련 있음] · [관련 없음]으로 처리합니다.\n수원국 사건은 관리자가 처리합니다.');
    await v.scrollTo(await p.evaluate(() => document.body.scrollHeight), 1100); await v.move('#evFeed .ev-item', { nth: 0, fx: .4 }); await v.wait(2000);
    await v.click('#evFeed [data-evrv="ok"]', { nth: 0, after: 2600 });
    await v.scrollTo(0, 800);
  });

  // ─────────────── 3. 관리자 모드
  await v.card('3', '관리자 모드', '업체 관리 · 사업 관리 · 설정', 1700);
  v.setChapter('3  관리자 모드');
  await step('관리자 모드', async () => {
    await v.cap('오른쪽 위 [관리자 모드]를 켜면\n업체 관리 · 사업 관리 · 설정 탭이 나옵니다 (관리자 계정).');
    await v.move('#btnAdmin'); await v.wait(1500); await v.click('#btnAdmin', { after: 2400 });
  });
  await step('업체 관리', async () => {
    await v.cap('업체 관리입니다. 보기 탭과 검색, 필터로 업체를 찾습니다.');
    await v.click('#coViews .cv-btn', { nth: 2, after: 1700 }); await v.click('#coViews .cv-btn', { nth: 0, after: 1100 });
    await v.click('#poolSearch', { after: 300 }); await v.type('엔지니어링'); await v.wait(1900);
    await p.fill('#poolSearch', ''); await p.dispatchEvent('#poolSearch', 'input'); await v.wait(700);
    // DART 조회 흉내: 지어낸 기업 세 곳(실제 DART 자료 아님). 화면 점검용 가짜 응답 자리(app.js __dartRows · __dartMock)를 씀
    await p.evaluate(() => {
      window.__dartRows = [['00990001', '가람솔엔지니어링', 'Garamsol Engineering Co., Ltd.', ''], ['00990002', '가람솔종합건설산업', 'Garamsol General Construction Co., Ltd.', ''], ['00990003', '가람솔테크놀로지스', 'Garamsol Technologies Co., Ltd.', '']];
      window.__dartMock = (d) => new Promise((res) => setTimeout(() => res(d.code === '00990001' ? { corp_code: '00990001', name: '가람솔엔지니어링', name_en: 'Garamsol Engineering Co., Ltd.', ceo: '한가람', biz_no: '7318624959', category: '엔지니어링·설계·감리', listed: false } : {}), 1000));
    });
    await v.cap('[+ 업체 추가]에서는 업체명만 적으면\nDART 에 등록된 기업이 후보로 나옵니다.');
    await v.click('#btnAddCompany', { after: 1400 });
    await v.click('#coForm [name=name]', { after: 300, keep: true }); await v.type('가람솔', 220); await v.pause(1100);
    await v.move('#coSug [data-di]', { nth: 0, fx: .3 }); await v.pause(600); await v.click('#coSug [data-di]', { nth: 0, fx: .3, after: 900 });
    await v.cap('[DART 검색]을 누르면 사업자등록번호 · 대표자 · 영문명 · 업종을\nDART 에서 가져와 채웁니다.');
    await v.click('#dlBtn', { before: 500, after: 1900, keep: true });
    await v.move('#coForm [name=biz_no]'); await v.wait(900); await v.move('#coForm [name=ceo]'); await v.wait(800); await v.move('#coForm [name=name_en]'); await v.wait(900);
    await v.cap('참여 사업은 사업 · 역할 · 단계를 고르고 + 를 눌러 연결합니다.');
    await v.move('#ceP'); await v.wait(500); await p.selectOption('#ceP', { index: 1 }); await v.wait(800);
    await v.move('#ceR'); await v.wait(400); await p.selectOption('#ceR', { index: 2 }); await v.wait(800);
    await v.move('#ceS'); await v.wait(400); await p.selectOption('#ceS', { index: 1 }); await v.wait(800);
    await v.click('#ceAdd', { after: 1200 });
    await v.cap('아래 [추가]를 눌러야 업체와 연결이 저장됩니다.');
    await v.move('#modal .btn.primary'); await v.wait(1200);
    await closeModal();
    await v.cap('업체명을 누르면 같은 창에서 정보를 고칩니다.');
    await v.click('#coTable .co-name', { nth: 1, after: 2800 }); await closeModal();
    await v.cap('[도구]에는 일괄 등록과 DART 일괄 조회가 있습니다.');
    await v.click('#coToolMenu summary', { after: 2400 }); await v.hold(); await p.evaluate(() => document.querySelector('#coToolMenu').removeAttribute('open'));
  });
  await step('사업 관리', async () => {
    await v.cap('사업 관리입니다. 왼쪽 업체를 끌어\n사업의 역할 칸에 놓으면 연결됩니다.');
    await v.click('#tabs [data-view="projects"]', { after: 1100 }); await v.wait(600);
    const src = await v.box('#sideList .side-co', 12); const zone = await v.box('#projBoard .pbox .dropzone', 0);
    await v.moveXY(src.x + 50, src.y + src.height / 2, 700); await v.wait(350); await p.mouse.down(); await v.wait(150);
    await v.moveXY(zone.x + zone.width / 2, zone.y + zone.height / 2, 1200); await v.wait(350); await p.mouse.up(); await v.wait(1800);
    await v.cap('단계(계약체결 · 우선협상 · 입찰중)를 고르고,\n휴지통으로 사업에서 뺄 수 있습니다.');
    await v.move('#projBoard .pbox .stage-sel', { nth: 0 }); await v.wait(1500); await v.move('#projBoard .pbox .corow .ibtn.del', { nth: 0 }); await v.wait(1500);
    await v.cap('사업명 옆 연필을 누르면 사업 수정 창이 열립니다.');
    await v.move('#projBoard .pbox .pl-edit', { nth: 0 }); await v.wait(900); await v.click('#projBoard .pbox .pl-edit', { nth: 0, after: 2800 });
    await v.cap('수원국 · 사업명 · 담당을 적고, 사업지 도시를 고릅니다.');
    await v.move('#pjEditForm [name=country]'); await v.wait(600); await v.move('#pjEditForm [name=name]'); await v.wait(600); await v.move('#pjEditForm [name=city]'); await v.wait(600);
    await v.cap('지도를 직접 누르면 그 자리에 사업지 핀이 찍힙니다.');
    await v.click('#modal .leaflet-container', { fx: .49, fy: .53, after: 2200 });
    await closeModal();
  });
  await step('설정', async () => {
    await v.cap('설정에서는 리스크 키워드, 계정 · 권한,\n메일 받는 사람을 관리합니다.');
    await v.click('#tabs [data-view="settings"]', { after: 1300 });
    await v.move('#kwForm'); await v.wait(1400); await v.move('#accForm'); await v.wait(1400); await v.move('#rcForm'); await v.wait(1400);
    await v.cap('[미리보기 · 보내기]에서 오늘 메일을 확인하고\n테스트로 보낼 수 있습니다.');
    await v.click('#btnPreview', { after: 3600 }); await closeModal();
    await v.cap('[관리자 모드 나가기]를 누르면 대시보드로 돌아옵니다.');
    await v.click('#btnAdmin', { after: 3600 });
  });
  await step('계정 메뉴', async () => {
    await v.cap('계정 메뉴에서 글자 크기를 바꿀 수 있습니다.');
    await v.click('#acct summary', { after: 700, ms: 500 }); await v.click('#fontUp', { after: 900, ms: 450 }); await v.click('#fontDown', { after: 700, ms: 400 });
    await v.cap('[밝게 바꾸기]를 누르면 밝은 화면으로 바뀝니다.');
    await v.click('#btnTheme', { after: 2200 }); await v.hold(0.3); await v.click('#btnTheme', { after: 800 });
    await v.cap('사용 매뉴얼과 이 동영상도 여기서 다시 볼 수 있습니다.');
    await v.move('#manualRow .font-ctl'); await v.wait(1400); await v.hold(0.3); await v.click('#acct summary', { after: 800 });
  });
  await v.cap(''); v.mark('outro'); await v.card('EDCF RADAR', '감사합니다', '자세한 내용은 사용 매뉴얼(PDF)을 참고하세요', vms('outro', 3000) + 600, { stay: true }); // 끝 카드는 내리지 않고 그대로 끝냄
  const r = await v.stop();
  writeAss(v.caps, 'vid/cap.ass', r.seconds);
  fs.writeFileSync('vid/caps.json', JSON.stringify(v.caps, null, 1)); fs.writeFileSync('vid/marks.json', JSON.stringify(v.marks, null, 1));
  // 속도 재기(PACE=calib): 문장마다 '말이 끝나고 1초 뒤에 장면도 끝나게' 하는 비율. 0.65배보다 빠르게는 안 함
  if (process.env.PACE === 'calib') fs.writeFileSync('vid/pace.json', JSON.stringify(v.caps.map((c) => { const A = (c.hT ?? c.end) - c.start; const f = c.W ? Math.min(1, Math.max(0.65, (c.vd + 1.15 - (A - c.W / 1000)) / (c.W / 1000))) : 1; return { text: c.text, f: Math.round(f * 100) / 100, A: Math.round(A * 10) / 10, W: Math.round(c.W / 100) / 10, vd: c.vd }; }), null, 1));
  console.log(JSON.stringify(r), '\n실패:', fails.length ? fails : '없음');
})();
