# CLAUDE.md — EDCF RADAR (업체 · 수원국 리스크 모니터링)

사용자: 한국수출입은행 EDCF 담당자(정보통신팀), 비개발자. 한국어로 쉽게 설명. 요청한 것만 만들고, 큰 변경은 의도를 먼저 짧게 설명.

이 파일은 '지금 기준'만 적음(2026-11-30 정리). 결정이 바뀐 과정·시험 수치·사용자 발언은 아래 기록에서 필요할 때만 찾아 읽을 것(낱말로 grep).
- `docs/LOG-2026-11.md`: 2026-11-11 ~ 11-30 작업 기록(예전 CLAUDE.md 전문)
- `docs/HISTORY.md`: 그 전(v12~v41)

## 꼭 지킬 것
- 실제 업체에 대한 가짜 제재 데이터를 화면 캡처·문서에 남기지 않음. 데모·테스트는 지어낸 이름만.
- `.github/workflows/monitor.yml` 은 Claude가 수정하지 않음(봇이 마지막으로 고치면 예약 실행이 멈출 수 있음). 고칠 것이 있으면 사용자에게 줄을 알려 줌.
- 공개 Actions 로그에는 건수만(업체명·사업자번호·메일 주소·오류 문구 금지 → 오류는 종류만, `run._where`). 자세한 내용은 Firestore runs·업체 last_check. 거기 저장하는 오류 문구도 `textutil.err_text` 로 주소의 `?` 뒤(인증키)를 뗌.
- Firestore 읽기 아끼기: 진단용 preview/scan 을 함부로 돌리지 않음. 대시보드 1회 로드 ≈ 1,500 읽기.
- 실제 업무 명단(업체 명단·EXIMIIS 명단)은 저장소에 넣지 않음 — 사용자가 대시보드에서 올림.
- 커밋·PR에 모델 이름을 넣지 않음. 커밋 메시지 끝에는 Claude-Session 줄만(Co-Authored-By 줄을 넣으면 커밋이 막힘).
- 화면에 설명 문구를 덧붙이지 않음(안내 문장·부연·괄호 설명·시사점 금지, 이유는 대화로만). 화면 문구에 '—' 안 씀.
- PR 은 사용자가 말할 때만. '머지해줘' = 작업 브랜치 → main PR 을 만들어 바로 합치고(merge 방식) 링크를 알림. 화면을 고쳤으면 합치기 전에 캡처와 함께 보고.
- 사용자가 따로 해야 적용되는 것은 꼭 알림: `functions/index.js`(함수 재배포, docs/INSTANT.md) · `firestore.rules`(Firebase 콘솔에 다시 게시) · monitor.yml · GitHub/Firebase Secret · Apps Script 트리거.

## 이 작업 환경에서 못 하는 것
- Firestore·네이버·DART·공공데이터포털 키가 없음 → 실제 데이터·실제 응답은 못 봄. 검사 프로그램은 가짜(메모리 저장소·가짜 응답)로만 확인하고, 실제 결과는 다음 실행 로그(건수)와 사용자 화면 캡처로 확인. 보고할 때 '가짜로만 확인'을 밝힐 것.
- 메일 주소가 든 파일(`assets/firebase-config.js` · `firestore.rules` · `functions/index.js` · `tools/relay.gs`)의 이름을 넣은 셸 명령은 막힘 → Read·Grep 도구로 봄.
- 긴 점검 도구는 2분 제한에 걸림 → `timeout 115 node … > 파일` 로 돌리고 끝줄만 봄.

## 사용자가 되돌린 것 (다시 시도하지 말 것)
- 업체 ↔ 수원국 카드 뒤집기 애니메이션(회사 PC 에서 버벅임 → 바로 전환).
- 두 대시보드는 같은 틀(왼쪽 등급 칸 · 가운데 · 오른쪽 목록, 왼쪽 칸 같은 폭). 왼쪽 칸을 위쪽 한 줄로 올리거나, 업체 화면 왼쪽 세 장(업체 등급 · 최근 7일 · 공식 제재 명단)을 바꾸거나, 최근 7일 그래프를 경고·주의 두 칸으로 나누거나, 레이더 아래에 공식 제재 명단 띠를 두는 것.
- 수원국 사업지 레이더(100~500km 원 5개 · 십자선 · 눈금 · 도는 빛)를 가볍게 바꾸는 것.
- 설정 > 고급 배치(왼쪽 API 연결 한 줄에 하나 · 오른쪽 위 요금 · 그 아래 실행 기록)를 바꾸는 것.
- 정렬을 맞추려고 컨트롤을 늘리는 것(위쪽 조작 줄은 내용 크기 그대로 오른쪽 정렬).
- 왼쪽 굽은 등급 색 띠(흔한 AI 디자인 같다고 함) · 평평한 단색(그라데이션·빛 효과는 유지) · backdrop-filter·blur 애니메이션(느려짐).
- 이슈 카드 출처 줄의 '근거'·'기사 검색' 링크('원문'만), 요금의 '확인 필요' 배지·오른쪽 정렬 합계 띠.
- Google 뉴스 내부 주소 변환(batchexecute)·세계은행 웹페이지에 든 키 같은 비공식 길.

## 구조
- 화면: GitHub Pages `index.html` + `assets/app.js`(업체·관리) · `geo.js`(수원국) · `style.css` · `firebase-config.js`. 저장소 larc30/edcf-integrity-monitor(public).
- 데이터: Firebase Firestore(프로젝트 edcf-monitor, Blaze). 검사: GitHub Actions 가 `monitor/`(Python) 실행.
- Firebase 함수(`functions/index.js`, asia-northeast3): `kickQueue`(requests 문서가 생기면 GitHub 의 queue 작업을 깨움 · dartlookup 은 직접 처리) · `dartFind`(화면이 직접 부르는 DART 조회, 등록 계정만) · `weeklyDart`(월 05:00 예비 기업목록 갱신).
- 실행 길: 화면 버튼 → Firestore `requests` → kickQueue → `run.process_queue`. 예비 = monitor.yml 의 10분 예약(늦어질 수 있음). Apps Script(`tools/relay.gs`)는 `daily()` 트리거(07~08시)가 아침 실행을 맡음(GitHub 예약 22:30 UTC 는 자주 늦어 보조 · 둘 다 돌아도 `meta/status.last_daily_at` 으로 하루 한 번 · GitHub 예약은 한국시간 6~10시(9:59까지)에 온 것만 아침 실행으로 인정: 2026-12-03 하루 늦게 새벽 2:39에 와서 Apps Script 실행을 막았음). 둘 다 빠지면 요청 확인 작업(queue)이 8~18시에 `last_daily_at` 을 보고 하루 한 번 대신 돌림(run._missed_daily · `meta/status.daily_retry_at`: 2026-12-31 GitHub 가 막힌 사이 기다리던 아침 실행이 요청 확인에 밀려 취소됐음). Apps Script 의 5분 tick(평일 08~19시, 요청 확인만)은 켜 둠(2026-12-03 사용자: 그냥 둠 · 함수가 실패했을 때 버튼 요청의 예비 · 설정 화면에는 그 줄 없음).
- 데모: `index.html?demo=1`(demo/fb-*.js 가짜 Firebase + demo/data.js 가상 데이터). `&guest` 팀원, `&teamadmin` 팀 관리자. demo/mail.js 는 tools/demo 로 만듦.
- 화면 파일을 고치면 캐시 번호를 올림: index.html 의 `style.css?v=` · `app.js?v=`, app.js 9번째 줄의 `geo.js?v=`.

## 계정 · 권한
- Google 로그인. 슈퍼관리자 4명 고정: `firebase-config.js SUPER_ADMINS` ↔ `firestore.rules superAdmins()` ↔ `functions/index.js SUPERS` 세 곳을 같게.
- 그 밖은 `users/{메일}{role admin|member, team}`: 팀 관리자·팀원(예전 방식 meta/access 명단으로는 못 들어옴: 2026-12-01 규칙에서 뺌). 설정 > 계정·권한에서 관리(슈퍼: 모두 / 팀 관리자: 자기 팀 팀원만). 팀 = TEAMS{ict 정보통신팀, water 수자원에너지팀, transport 교통팀, health 보건팀}.
- 사업은 한 팀에만(projects.team). '우리 팀' = p.team == 내 팀. 팀 관리자는 자기 팀 사업만 등록·수정·삭제·업체 연결, 업체 기본정보는 팀 관리자 누구나.
- 이슈 ✓/✕ 는 자기 팀 사업에 참여한 업체만(팀원도 가능 · 규칙이 companies.teams 로 확인, app 의 syncCompanyTeams). 수원국 이벤트 ✓/✕ 는 관리자만. 메일·키워드·고급은 슈퍼만(.super-only).
- 관리자 모드(상단 주황 버튼, 관리자만): 업체 관리 · 사업 관리 · 설정. 화면에서만 막은 것이고 실제 권한은 규칙.

## Firestore
projects{name,country,team,owner,status(done=완료),lat,lng,site,site_en,alert_lv} · companies{name,name_official,name_en,aliases,ceo,biz_no,corp_code,country,category,engagements:[{project_id,role,stage,order}],teams,last_check,last_news_at,last_deep_at,name_change…} · findings{company_id,source_type(news/official),title,url,published_at,level(red/orange/yellow/none),category,summary,rationale,analyzer,dedup_key,relevant,status(new/reviewed/dismissed),review_reason,review_note,same_as,auto_same,valid_until,first_seen_ms,reported_at} · seen/{업체id} · edcf_sanctions · keywords · recipients · users · requests · runs · dart_master(압축한 기업 이름 목록) · meta/status · settings · geo · geo_reviews · usage · ai_guide · mdb_korea · progress · history.

## 등급
- 업체: **경고**(red) = 지금 유효한 제재(입찰참가자격 제한 · MDB · EXIMIIS 등록 · 기간 중인 영업정지) / **주의**(orange) = 제재로 이어질 진행 중 사안(수사·기소·과징금·부도·회생·집행정지) / **정상**. 저장 값은 red/orange/yellow/none 그대로.
- **참고**(yellow)는 등급이 아니라 지난 이력(회색 배지, 접힌 '참고 이력'). 등급 계산·메일·미확인 수에 안 들어감.
- 기사로만 확인되는 기간 있는 처분: 종료일이 적혀 있고 오늘이 그 전일 때만 red. AI 가 `valid_until` 을 적고, 지나면 화면(app.js loadAll)·보고서(report.load_overview)가 orange 로 내려 보여 줌(끝난 지 1년 넘으면 yellow).
- 등급은 진행 중 사업에 참여 중인 업체에만. 사업이 모두 완료됐거나 미연결이면 어디서나 회색 '미참여'(이슈 기록은 상세에서 보임). 대시보드·보고서·메일 범위도 같음(app.js dashCompanies ↔ report.load_overview).
- 배지 색: 밝은 화면 경고 #D92D20/흰 · 주의 #F57C00/#2B1400 · 참고 #E2E8F0/#475569, 어두운 화면 #FF5A5F · #FF9F1C · #334155/#CBD5E1 (style.css .badge ↔ report.BADGE ↔ app.js BF).
- 수원국(geo.js siteRisk · GEO_RULES): 사업지마다 정하고 나라 등급 = 그 나라 사업 중 가장 높은 것.
  - 경고 = 사업지 여행경보 3·4단계 · 전 지역 특별여행주의보 · 예상 진도 6+ 지진(7일) · 50km 안 테러·분쟁(14일) · GDACS 빨강 300km(7일)
  - 주의 = 사업지 2단계 · 일부 지역 특별여행주의보 · 예상 진도 5 지진(7일) · 200km 안 테러·분쟁(14일) · 100km 안 홍수·태풍·산불·화산(7일) · 50km 안 시위·감염병·치안(7일) · GDACS 주황 300km(7일) · WHO 발표(같은 나라 30일)
  - 여행경보는 '사업지 단계'(siteAlert): 고른 단계(projects.alert_lv) → 핀·도시가 GEO_ZONES·문구 속 도시 30km 안(도시 이름 뒤에 구역 이름이 붙으면 그 구역만) → 사업명 글자 → 없으면 나머지 지역 단계.
  - 예상 진도 = siteMMI(Atkinson & Wald 2007). 정치·선거는 등급에 안 넣음. 다른 나라의 분쟁·테러·시위·치안·정치·감염병은 가까워도 잇지 않음(제목에 사업 나라가 같이 나오는 분쟁·테러만 예외 · concerns). 자리를 못 찾은 '나라 단위' 사건은 거리 규칙에서 빠짐.

## 스캔 (monitor/scanner.py · run.py)
| 언제 | 대상 | 업체명 검색 | 수원국 |
|---|---|---|---|
| 아침 자동(daily) | 진행 중 사업에 연결된 업체 | 함 | 함 |
| 업체 화면 [지금 스캔](task quick) | 같은 대상 | 안 함(light) | 안 함 |
| 수원국 화면 [지금 스캔](task geo) | · | · | 수원국만 |
| 업체 상세 [업체 스캔](task scan + 이름) | 그 업체 | 함 | 안 함 |
| 업체 관리 > 도구 > [전체 업체 스캔](task scan) | 등록된 모든 업체 | 함 | 함 |

- 한 번도 스캔 안 한 업체는 light 여도 업체명 검색(첫 스캔만 10년 범위).
- 제재 키워드 검색: TOPIC_QUERIES 31개 + 추가 키워드(12개까지)를 Google·네이버로 → 명단 전체와 대조(match_sweep, 이름 글자가 없는 기사는 먼저 거름).
- 업체명 검색(_queries): 업체명 / 업체명 + 제재 단어(KO_RISK_QUERY) / 업체명 + 추가 키워드. 네이버(최신순 100건)를 먼저 하고, Google 은 필요할 때만 = 첫 스캔 · 해외 업체 영문 검색 · 네이버가 못 덮음(100건이 모두 지난 검색일 이후 · 오류 · 키 없음) · 업체마다 주 1회 보완. 국내 업체 = 한국어 + 영어, 해외(country != "KR") = 영어.
- Google 뉴스는 몰리면 429·503 으로 막음(news._google_get): 호출 간격 0.6초 · 막히면 모든 스레드가 같이 쉼(20 → 40 → 60 → 60초) + 간격 두 배 · 한 실행에서 다섯 번째 막히면 그 실행에서는 더 부르지 않음(GoogleOff: 오류로 안 셈). 로그·실행 기록의 google{calls, blocks, codes, off, skipped}.
- 조달청(pps): 사업자번호로 '지금 유효한 제재'만 줌. 동시 2건 · 연결 끊김/지연/5xx/429 는 두 번 더, 그래도 안 된 업체는 스캔이 끝난 뒤 한 곳씩 최대 세 바퀴 다시(_pps_retry · 3분 한도 · 결과의 pps_retry{failed, recovered}: 2026-12-24 매일 3~7곳이 끊겨서) · 오늘 이미 정상 조회했으면 다시 안 부름. 같은 제재 번호에 정지·해제 줄이 있거나 기간 중인데 사라지면 주의(집행정지 확인).
- MDB: OpenSanctions 5종(비상업 라이선스) 이름 대조, 유사명은 국가가 같고 아주 비슷할 때만. EXIMIIS: 사업자번호 우선, '등록'이어도 기간이 끝났으면 참고(scanner._period_ended ↔ app.js edcfEnded).
- 업체명 일치: textutil.name_matches(짧은 이름은 독립 단어·업종 문맥 필요).
- 같은 사건 자동 처리(_inherit_review): AI 의 same_as 가 담당자가 처리한 기록을 가리키면 새 기사도 같은 상태(auto_same). 새 기사 등급이 더 높으면 새 이슈로 둠.
- 원문 주소: 같은 기사를 네이버에서도 찾으면 Google 주소 대신 언론사 주소로(_prefer_publisher_url). 주소는 http(s) 만(news._http).
- 아침 실행(run.main daily): DART 기업목록 받기(run.refresh_dart_master → Firestore dart_master)와 수원국 수집을 업체 스캔과 같이 돌리고(run._bg · _join), 메일은 둘 다 끝난 뒤. 업체명 변경 확인은 목록을 받은 뒤 한 번 더(scanner.recheck_names). 진행 상황 기록은 2초에 한 번(_throttled).
- 재판정(monitor/rejudge.py): 기준을 바꾼 뒤 한 번만 도는 일괄 재판정(REJUDGE_VERSION, 지금 3 · task daily·scan 을 직접 실행할 때만 붙음).
- 업체 식별(_identify): DART 에서 정확히 같은 이름이 1곳일 때만 사업자번호·영문명·대표자·업종 자동, 못 찾으면 30일 동안 다시 안 찾음. 업체명 변경 알림(companies.name_change)은 고유번호가 있는 업체만.

## AI 판정 (monitor/analyzer.py)
- 1차 Claude(config.CLAUDE_MODEL, 기본 Haiku) → 경고·주의로 본 기사만 REVIEW_MODEL(기본 Sonnet)이 더 엄격히 재판정('claude+review'). 키가 없거나 실패하면 RULE_KEYWORDS 규칙.
- 2차 판정 비교(2026-12-28 사용자, 비용 줄이기 검토: 2차를 Haiku 로 내려도 되는지 · monitor/reviewtest.py): 2027-01-04 까지 2차 대상 기사를 Haiku 에게도 물어 다른 것만 실행 기록(runs kind reviewtest)과 로그 '2차 비교'(건수 · pairs = 1차>Sonnet>Haiku)에 남김. 판정은 Sonnet 그대로. 첫날(12-29) 업체 6건 중 3건이 달랐는데 모두 이미 모은 사건의 중복 기사를 Haiku 가 낮춘 것 → 12-30 부터 Haiku 에게만 REVIEW_TEST_NOTE(중복이어도 등급 그대로)를 덧붙임. 끝나면 결과를 보고 정함 → 정한 뒤 reviewtest 코드(analyzer·run·app.js)는 걷어냄. Haiku 로 바꾸면 _review 의 '1차와 같은 모델이면 건너뜀' 조건도 고치고 REVIEW_TEST_NOTE 를 REVIEW_NOTE 에 합칠 것.
- AI 에 보내는 업체 정보는 업체명·영문명·별칭·보조키워드·대표자·국가만(참여 사업명·역할·단계는 2026-12-01 뺌: 판정에 안 쓰였음).
- 기준 요지: 다른 법인(모회사·계열사)의 처분은 참고 이하 · 확정된 처분은 시작 전이어도 경고 · 논란·소송 제기·대위변제는 참고 · 입찰·계약·청렴과 무관한 지배구조·공시 위반의 시정명령·과태료는 참고(담합·하도급·부당지원 과징금은 주의) · 칼럼·시황·특징주·기획 기사는 none.
- 계속 배우기: 모든 업체의 ✓/✕ 사례(analyzer.SHARED)와 그것을 요약한 판정 지침(meta/ai_guide.auto, 주 1회 · 비어 있으면 다음 스캔에서 다시)을 판정마다 함께 줌. ✕ 의 이유·메모도 예시에 감. 자동 정리·일괄 정리는 사례에서 뺌.
- 새 AI 호출을 넣을 때: max_tokens 4000 이상 + output_config effort(기본 모델이 '생각'에 토큰을 써서 한도가 작으면 글이 안 나옴).
- 수원국 이벤트 지침(EVENT_PROMPT)을 고치면 EVENT_AI_V 를 올림 → 예전 이벤트를 60건씩 다시 판정.

## 수원국 수집 (monitor/geo.py ↔ assets/geo.js)
- meta/geo 문서 하나(대시보드 읽기 1회): alerts(여행경보) · alert_log(변경 기록 30일) · events(1년 보관, 최대 300건) · rejected.
- 여행경보: 공공데이터포털 외교부 여행경보 + 특별여행주의보(DATA_GO_KR_KEY 같이 씀). 특별여행주의보는 발령 내용 칸(evacuate_rcmnd_remark 등)에 글이 있는 줄만 발령으로 봄.
- 여행경보 조정 글(2026-12-09): 공공데이터포털 '여행경보 조정'(CountryHistoryService2, 같은 키)에서 사업이 있는 나라마다 가장 최근 글을 하루 한 번 받아 meta/geo.alert_notes{나라: title·at·text·url} + AI 가 그 나라의 조정 사유를 한 줄(why)로 줄임(analyzer.alert_whys · 글이 바뀐 나라만 다시 물음) → 나라를 펼치면 지역 줄 아래 '조정' 날짜 + 사유 한 줄(글 제목·본문 앞부분은 마우스를 올리면 · 원문 링크는 안 닮: 2026-12-09 사용자). 나라마다 끊기면 네 번 더(2분 30초 한도), 못 받은 나라는 저장본을 두고 다음 실행에서 다시(alert_notes_failed · 2026-12-24: 재시도가 없어 12-18부터 매일 통째로 실패했음). 칸 이름은 넓게 읽고 실행 결과 alert_note_keys(칸 이름별 줄 수)로 확인.
- 지진: USGS 규모 5.5 이상(QUAKE_MIN), 화면에서도 실시간으로 한 번 더(못 받으면 저장본, 10분 뒤 재시도). GDACS: 태풍·홍수·화산·산불 주황·빨강. WHO Disease Outbreak News(제목은 AI 로 한국어 한 줄).
- 뉴스: 사업이 있는 나라마다 Google·네이버 '나라 이름 + 사건 단어'(NEWS_QUERY_WORDS + 치안용 CRIME_QUERY_WORDS: 네이버는 따로 한 번 더), 최근 14일, 제목에 나라 이름이 있는 것만(더 긴 나라 이름의 일부로만 나오면 뺌: 인도 ↔ 인도네시아) → AI 가 사업에 영향 줄 사건만 남기고 종류(지금 벌어지는 일 기준)·요약·지명(place)·같은 사건(same)을 줌 → 2차 판정. 칼럼·해설·전망은 제외.
- 치안(crime, 2026-12-09 사용자 결정): 갱단·마약 조직·무장 괴한의 총격·습격·납치. 테러와 따로 두고 시위·감염병과 같은 기준(50km 안 7일 주의), 이벤트 요약에서는 '분쟁·테러·치안' 묶음. 경찰 단속·개인 범죄는 AI 가 거름.
- 사건의 자리: 제목 속 도시 → AI 지명을 cities.json 에서 찾음(줄여 적은 이름은 그 이름으로 시작하는 가장 큰 도시) → 못 찾으면 나라 단위(지도에 안 찍고 거리 규칙에서 빠짐).
- 담당자 판단: meta/geo_reviews.r{이벤트 id}. ✕ 는 목록·지도·등급에서 바로 빠지고 최근 사례가 AI 예시로 감.
- 나라 192개: 수원국 101개국 + 그 밖 91개국(2026-11-30 사용자: 수원국이 아니어도 나라와 주요 도시는 고를 수 있게 · geo.js 의 '// 수원국이 아닌 나라' 줄 아래). app.js COUNTRY ↔ geo.js GEO_COUNTRY·ISO_NUM ↔ geo.py COUNTRY 세 곳을 같게(GEO_CITY·geo.py CITY 의 한글 도시는 수원국 것만: 사업명 글자와 맞춰 보는 데 쓰여 짧은 이름을 함부로 넣지 않음). 나라를 더하면 `tools/build_cities.py` 로 assets/cities.json 을 다시 만듦(GeoNames · 수원국은 인구 1천 이상, 그 밖 나라는 5만 이상 + 작은 나라도 큰 도시 세 곳 · 192개국 68,195곳 2.2MB, 도시 칸을 처음 누를 때만 받음) + app.js 의 `cities.json?v=` 올림. 핀이 어느 나라인지는 세계 지도 경계로 판단(geo.js countryAt: world-50m.json 의 나라 경계 안인지 · 속령은 본국으로, 예: 프랑스령 기아나 = 프랑스), 바다·작은 섬이라 경계에 안 잡히면 100km 안 도시의 나라(ccAt). 핀이 수원국 밖인지(siteMismatch)도 같은 순서. 가장 가까운 도시로 어림하던 방식은 국경 근처·속령에서 틀려서 바꿈(2026-11-30).

## DART
- 이름 목록: 화면이 Firestore dart_master(아침 실행이 매일 갱신)를 읽고, 못 읽으면 저장소 파일 data/corp_master.json(weeklyDart 가 주 1회 갱신), 그것도 안 되면 함수.
- 업체 추가·수정 창: 적는 동안 화면이 후보 100곳(정확 일치 → 그 글자로 시작 → 상장사 → 짧은 이름, 영문자를 한글로 읽은 이름도 맞춤 · functions searchMaster ↔ dart.search_by_name ↔ app.js dartSearchLocal). 후보를 누르면 이름만 들어가고, [DART 검색]을 눌러야 그 한 곳을 함수 dartFind 로 조회(1.2초 안에 답이 없으면 요청 문서 길도 같이). 연결된 업체는 [DART 다시 조회].
- DART 는 사업자번호로 못 찾음(이름으로 찾은 뒤 번호로 거름). 일괄 조회(task dartfill)·스캔의 자동 채움은 정확히 같은 이름 1곳만, 여러 곳이면 [DART 동명 기업 고르기].

## 화면: 업체 리스크
- 윗줄 세 칸 2.2 : 4.1 : 5.7(왼쪽 최소 17.5em) = 왼쪽(업체 등급 · 최근 7일 · 공식 제재 명단) | 레이더 | 사업 목록. 윗줄 최소 높이 38rem(수원국 화면과 같게). 아랫줄 '확인이 필요한 이슈' 전체 폭 2열(1400px 이상).
- 등급 칸(#kboard ↔ 수원국 #gboard 같은 모양): 경고·주의 줄은 옅은 등급 색 면, 숫자 2.25rem, 이름 fs-lg. 업체 쪽은 업체 이름 줄 없음(레이더 아래 이름 줄과 겹침), 수원국 쪽은 나라 이름을 들어가는 만큼.
- 최근 7일: 그날 새로 잡힌 경고·주의 이슈 수(first_seen_ms, 같은 사건은 1건 · 업체 수가 아니라 사건 수 · 처리한 것도 세고 관련 없음만 뺌), 위아래 두 줄 선 그래프(LH 44 · GAP 10), 아래 범례. 요일 칸이나 제목 옆 '새로 잡힌 이슈'(오늘)를 누르면 그날 잡힌 이슈가 오른쪽 창(openDayList · 그래프와 같은 계산 dayGroups, 줄을 누르면 업체 이슈 창 → [← 새로 잡힌 이슈]).
- 레이더: 유리 돔(RADAR_FX) 365px. 경고 업체만 이름표(10개까지, 바깥에 두고 선으로 이음), 주의는 점. 아래 범례 + 이름 줄(#radarNames: 경고 한 줄 · 주의 두 줄까지 · [외 N]).
- 사업 목록: '리스크 업체 참여 N'은 카드(사업명 / 역할마다 묶음 상자: 역할 색 이름 + 경고·주의 업체 이름 칩 + '정상 N'), '이상 없음 N'은 한 줄씩. 누르면 사업 상세(오른쪽 창, 역할별 상자).
- 이슈 카드: 업체별로 따로. [✓ 관련 있음] [✕ 관련 없음](이유 필수: DISMISS_REASONS) → 처리하면 결과 표시 + [되돌리기](자동 처리된 같은 사건도 함께 풂). 출처 줄에는 '원문'만, 근거는 요약에 마우스를 올리면. '같은 내용 N건 더'는 글자 버튼. 목록 아래 접힌 줄: 참고 이력 · 관련 있음으로 처리한 이슈.
- 기간(이슈·이벤트 공통): 전체 · 24시간 · 최근 7일 · 최근 30일('30일 이전'은 2026-12-01 사용자가 뺌: 전체로 봄). 공식 제재 기록은 기간과 무관하게 항상. 버튼의 숫자 = 그 버튼을 눌렀을 때 목록에 나올 건수. 업체 화면 '전체'에는 30일 넘은 뉴스 묶음이 있을 때만 맨 위에 '30일 지난 기사 N건 [모두 관련 있음]'(bulkReview: 등급은 그대로, AI 사례에는 안 씀).
- [판단 가이드](GUIDE_HTML · GUIDE_CASES · GUIDE_REASONS): 위 등급 세 칸 / 아래 왼쪽 처리 버튼 네 줄 + 관련 없음 이유 다섯 줄 / 오른쪽 상황별 판단 열두 줄(상황 | 칩 | 덧붙임). 인쇄는 A4 가로 한 장(GUIDE_PRINT_CSS).
- [DART 동명 기업 고르기] 창: 목록만 스크롤하고 버튼 줄은 아래 고정(팝업 자체는 안 움직임).
- 공식 제재 명단 창: 출처별 세 칸(EDCF · 조달청 · MDB), 지금 볼 것만 펼치고 과거 기록은 접음, EXIMIIS 올리기. MDB 한국 국적·붙여넣기 창에는 [← 공식 제재 명단].
- 업체 상세(오른쪽 창)는 보기 전용: 이슈 → 업체 정보 → 참여 사업 → 검사 결과(✓ ! ✕ – 는 '검사를 했는지'만). 동작은 [업체 스캔] · [보고서](HWPX) · [정보 수정](팝업) · 이슈 ✓/✕.
- 상단: 로고 · 화면 스위치 · 업체 검색(#coFind) · 관리자 모드 · 계정 메뉴(글자 크기 · 밝기 · 가벼운 모드 · 사용 매뉴얼 PDF/동영상 · 로그아웃).

## 화면: 수원국 리스크
- 2.2 : 5.8 : 4 = 왼쪽(수원국 등급 · 이벤트 요약 GEO_GROUPS) | 지도 | 나라 목록. 아래 '확인이 필요한 이벤트' 2열(처리 전 것만 · 접힌 줄: 관련 있음으로 처리한 이벤트 · 관련 없음).
- 아래 이벤트 목록을 거르는 것(2026-12-01 사용자와 정함): 등급 칸 = 오른쪽 창(목록은 안 거름) · 이벤트 요약의 종류 = 그 종류만 · 나라 줄이나 그 나라 사업 = 그 나라만 · 기간 버튼. 거르는 조건은 제목 옆 칩(#evChips .ev-fc: 나라 · 종류, ✕ 로 풂)으로 보이고 기간 숫자도 그 조건 기준. 나라 줄의 '새 사건 N'을 누르면 그 나라를 고르고 아래 목록으로 내려감. 나라 카드 안에 기사를 넣는 방식은 안 함(아래 목록과 중복). 자리가 없는 나라 단위 사건 카드를 누르면 그 나라로.
- 세 단계가 지도와 목록에서 같게: 전체 지도 → 나라(목록에서 펼침 = 지도 확대) → 사업(사업지 레이더 + 600km 안 사건까지 거리선). 뒤로 버튼(#mapAll)은 한 단계씩.
- 나라 목록: 등급 순(같은 등급은 새 사건·여행경보 변경이 있는 나라 먼저), 한 줄로 접어 둠. 나라 줄 = 이름 · 여행경보 칩(옅은 면) · '새 사건 N' · 등급. 수원국이 빈 사업은 맨 아래 '수원국 없음'.
- 지도: Leaflet + assets/world-50m.json(바깥 지도 서비스 없음, 라이브러리는 처음 열 때만 받음 ensureGeoLibs). 멀리서는 나라 핀(사업 수 알약), 확대(PIN_ZOOM 4.5)하면 사업 핀(물방울 모양 · 같은 도시는 옆으로 벌림), 사업지 미지정은 회색 점선 알약. 이름표 겹침 정리(declutter: 한 번 재고 계산으로 자리 정함 · 정리 전과 확대 중에는 이름표를 숨김 #geoMap.dc-wait). 경고·주의 나라만 색을 섞어 칠함. 좌우 복사본(±360도). 지도 전체 범위는 보는 범위와 무관하게 진행 중 모든 사업.
- 이벤트 묶기(groupEvents): AI same + 제목 유사도, 자연재해·감염병은 같은 나라·같은 종류·이틀 안이면 하나. 목록·건수·지도에만 적용(등급 계산은 원래 목록).
- 등급 칸을 누르면 오른쪽 창(openGeoList): 나라마다 카드(여행경보 칩 + 최근 사건 3건 + 사업 수), 누르면 그 나라로.

## 화면: 관리자 모드
- 업체 관리: 보기 탭 · 검색 · 필터(팀·사업·업종 + [상세 필터]) · 오른쪽 위 [도구 ▾](일괄 등록 · DART 일괄 조회 · 전체 업체 스캔(슈퍼)) · [+ 업체 추가]. 할 일 버튼은 있을 때만([사업자번호 중복 N] 합치기 · [업체명 변경 N] · [DART 동명 기업 고르기]).
- 업체 추가·수정은 같은 팝업(openCompanyForm), 칸도 같음. 규칙: 새 업체는 사업자등록번호 필수(해외 업체 제외) + 검증번호(bizValid) · 사업자번호는 업체마다 하나(bizOwner) · 업체명 검사(nameProblem) · 법인 표기는 (주)·주식회사만(㈜ 는 막거나 바꿈), name 은 법인 표기를 뗀 짧은 이름 · 적은 그대로는 name_official · 한글 사이 공백은 붙임 · 같은 이름·번호가 있으면 바로 알림 + [열기] · 수정 창에서는 슈퍼관리자에게 [이 업체로 합치기]도(지금 고치는 업체의 참여 사업·이슈를 그 업체로 옮기고 삭제 = mergeCompanies, 예: 사업자번호가 빈 '디비아이엔씨'에 'DB'의 번호를 적으면 뜸). 참여 사업 표(#coEngs)에서 여러 사업 연결(사업·역할·단계를 모두 골라야 연결, [저장]을 눌러야 반영).
- 역할 = F/S · 컨설턴트 · 본구매(다른 표기는 normRole 로 맞춤), 단계 = 계약(화면 표기 '계약체결') · 우선협상 · 입찰중.
- 사업 관리: [목록]·[카드] 보기 + 팀·상태·수원국 필터·검색. 수정은 두 보기 모두 사업명 옆 연필(.pl-edit, 항상 보임 · 고칠 수 있는 사업만), 삭제는 수정 창의 [사업 삭제]로만. 목록에서는 사업명(또는 맨 앞 펼치기 버튼)을 누르면 펼침, 카드에서는 사업명에 동작 없음(이미 펼쳐져 있음 · 다른 팀 사업만 예전처럼 사업 상세). 기준(2026-11-30 사용자와 정함): 이름을 누르면 그 항목의 내용이 열림(업체 = 업체 정보 창, 사업 = 참여 업체 칸) · 수정은 연필. 업체 관리 표의 등급 배지·미확인 숫자를 누르면 그 업체의 이슈 창(오른쪽 창 openCompany, 2026-12-02). 업체를 역할 칸으로 끌어다 놓아 연결, 맨 위 = 대표사([대표] 버튼).
- 사업 등록·수정 창(openProjectEdit): 왼쪽 입력(수원국 | 담당 팀 / 사업명 / 담당자 / 사업지 도시·좌표 | 지도 이름 / 사업 완료 · 핀 상태) + 오른쪽 지도. 수원국은 필수. 수원국 · 도시 · 핀 가운데 마지막에 바꾼 것을 나머지가 따라감(2026-11-30 사용자 결정): 도시를 고르면 핀과 수원국이 그 도시로, 핀을 놓으면(지도·좌표) 수원국이 그 나라로 바뀌고 고른 도시는 비움(autoCountry · dropCity · 고른 도시에서 30km 안이면 도시·지도 이름은 그대로), 수원국을 바꾸면 지도가 그 나라로 가고 다른 나라의 핀·도시는 지움. 도시 찾기는 고른 수원국의 도시를 먼저 보여 주되 다른 나라 것도 찾음(assets/cities.json + [온라인 지도에서 찾기]). 저장 때 핀이 수원국에서 멀면 확인 창.
- 설정: 리스크 키워드(전체 폭, 추가는 위 · 기본 31은 접음) / 계정·권한 | 메일 받는 사람(같은 모양의 목록 .lst-box, 메일 주소 검사 mailOk) / 고급(API 연결 · 이번 달 요금 · 실행 기록 · 처음부터 펼쳐 둠: 2026-12-03 사용자 · 슈퍼관리자만 보임).
- 요금(monitor/usage.py ↔ app.js renderUsage, meta/usage): 추정치. Claude 이번 달은 콘솔·청구와 같은 UTC 달(claude · claude_days), '오늘'은 한국 날짜·모델별(claude_kdays)로 적고 보여 줌(2026-12-03 · 나머지는 한국시간). Claude 칸 = 이번 달 금액 + 두 줄(Firebase 칸과 같은 짜임): 오늘 금액과 모델별 호출 수 / 잔액(적어 두었으면) 또는 이번 달 호출 수 · 보정일·잔액 기준일·이번 달 호출 수는 마우스를 올리면(2026-12-03 사용자: 칸이 깔끔하지 않음). 단가는 app.js AI_PRICE 한 곳. Claude 금액 옆 연필 버튼(슈퍼관리자 · 콘솔 링크와 모양을 다르게 2026-12-03) = 팝업 두 칸: 콘솔 이번 달 지출(차이를 claude_adj 로 보정) · 남은 크레딧(claude_balance{usd, base=그때까지 claude_kdays 누적 추정, at}). 잔액 줄 '잔액 약 $N' = usd − (지금 누적 − base), 1달러 미만이면 주황(2026-12-03 사용자: 자동 충전 대신 · 메일 알림은 안 함 · RADAR 밖에서 쓴 금액은 모름). 실제 청구액 자동 조회 코드는 있으나 관리자 키가 없어 안 씀.
- [연결 확인](monitor/conncheck.py): requests{task:'check'} → 각 API를 가볍게 실제 호출 → meta/status.conn_check.

## 메일 · 보고서
- 메일(monitor/report.py, v5)과 PDF 보고서(app.js buildReport)는 같은 틀(남색 머리 · 등급 세 칸 · 옅은 남보라 띠 제목 · 옅은 등급 색 면, 로고), 내용은 다름: 메일 = 오늘 새로 나온 것, 보고서 = 지금 상태. 한쪽 모양을 바꾸면 다른 쪽도 같이 볼 것.
- 메일 본문에는 업체 이름·기사 요약·참여 사업이 들어감(2026-12-01 건수만 싣게 바꿨다가 12-02 사용자가 팀과 합의해 예전대로 되돌림 · 건수만 싣는 판은 PR #182 의 report.py). 새 이슈가 없는 날에도 보냄.
- 메일 제목 '[EDCF RADAR] MM/DD 경고 N · 주의 N'. 같은 업체의 뉴스를 7일 안에 이미 보냈으면 생략(등급이 오르면 보냄). 자동 처리(auto_same)는 뺌. 전날 대비 숫자는 범위가 10% 넘게 달라진 날에는 안 붙임. 설정 > 메일 [미리보기 · 보내기].
- PDF 보고서: ① 경고·주의 업체(업체마다 한 줄) ② 경고·주의 업체가 있는 사업(수원국 리스크 칸 포함). 기사 목록은 '자세한 목록 포함'에서만.
- 업체별 HWPX 보고서(app.js companyHwpx, 양식 틀 assets/hwpx-company.json ← tools/build_hwpx.py): 재무현황·캡처 그림은 안 채움, 캡처 자리는 조회 결과를 글로. 한글에서 열리는지는 사용자 확인.
- 사용 매뉴얼: manual/ 의 PDF·동영상(가상 데이터), 만드는 스크립트 tools/manual/. 화면이 크게 바뀌면 다시 만듦. 동영상은 음성 포함(2026-12-08 · 순서는 tools/manual/README.md '음성' · 사용자가 정한 것: 문장 사이를 같은 템포로, 음성에 누르기·자동 크기 맞춤 안 씀).

## 같은 기준을 두 곳에서 유지
- TOPIC_QUERIES: monitor/scanner.py ↔ assets/app.js
- 업종 6종: monitor/category.py ↔ app.js CATS·CAT_RULES ↔ functions fromKsic
- 이슈 묶기: monitor/grouping.py ↔ app.js groupFindings(같은 업체 사건 = 같은 분류·3일 안 · 한쪽 분류가 비면 요약 40% 이상 일치·3일 안 · 제목 60% 이상 · AI same_as)
- 역할 순서·이름: app.js ROLES·ROLE_ORDER·normRole ↔ report.ROLE_ORDER·norm_role
- 업체명 정규화: monitor/textutil.norm ↔ functions norm
- 조달청 요약에서 안내 문구 떼기: app.js sumText ↔ report._sum
- 수원국 나라·도시·이벤트 종류: monitor/geo.py COUNTRY·CITY·EVENT_WORDS ↔ assets/geo.js GEO_COUNTRY·GEO_CITY·GEO_TYPES ↔ app.js COUNTRY

## 화면 규격
- 다크 기본. 글자 크기는 var(--fs-xs·sm·base·md·lg·xl)만(12px 는 칩·배지·개수에만, 보조 글자는 13px).
- 높이: --h-l 40px(화면 제목 줄 버튼 · 팝업 입력칸·아래 버튼 · 상단 검색) / --h-m 34px(작은 버튼 · 필터 줄) / --h-s 28px(목록 줄 안 버튼). 필터 묶음(.seg) 38px. 모서리 --r-l 10 · --r-m 9 · --r-s 8px. 대시보드 맨 위 줄(지금 스캔·보고서·범위)은 44px.
- 그라데이션은 큰 주 버튼과 제목에만, 작은 주 버튼은 강조색 면. 업체 리스크는 보라·하늘, 수원국은 하늘·초록, 관리자는 주황.
- 알약 네 가지: 등급 배지(.badge 둥근 끝 13px/750, 앞의 점 없음) · 속성 태그(역할·단계·분류·여행경보 등: 모서리 6px 12px/700 옅은 면) · 업체 이름 칩(모서리 8px 13px/600) · 개수(.count).
- 수정·삭제는 아이콘 버튼(.ibtn 28px, 휴지통 TRASH). 묶어서 구분하는 목록은 옅은 면 위에 줄마다 둥근 칸(공책 같은 줄 선 대신), 데이터 열이 여럿인 표만 줄 선.
- 창: 상세는 오른쪽 창(drawer), 등록·설정은 팝업. 닫기는 오른쪽 위 X 하나. 입력 칸이 있는 팝업은 바깥을 눌러도 안 닫힘. 팝업 입력칸 15px/500, 줄 사이 14px · 칸 사이 12px · 칸 제목과 6px.
- 설명 글은 word-break: keep-all. i 설명은 '한 줄 + 표' 틀로 짧게.
- 휴대폰(760px 이하)은 style.css 맨 아래 블록. 표는 줄마다 한 칸으로, 가로 넘침 없게.
- 가벼운 모드(html.lite)에서는 움직임을 끔. 움직임은 transform·opacity 만(깜빡임과 회전을 한 요소 안팎에 겹치지 말 것: 느린 PC 에서 주 스레드를 씀).

## 스타일·코드를 고칠 때
- style.css 는 뒤에 붙인 규칙이 앞을 이김 → 새 규칙은 맨 아래에 붙이고, 배치 규칙을 붙일 때는 좁은 화면용 규칙도 같이.
- 새 클래스 이름은 먼저 grep 으로 이미 쓰는 이름인지 확인. 스타일은 무늬(정규식)로 지우지 않고 줄을 정확히 집어서. 올리기 전에 `git diff origin/main -- assets/style.css | grep '^-'` 로 지워진 줄을 확인.
- 안 쓰는 것 걷어내기: `python3 tools/cleanup/deadcss.py . [--apply]`(뒤에 cssom.js 로 남은 규칙이 그대로인지 확인) · `python3 tools/cleanup/deadjs.py .` · 파이썬은 vulture·pyflakes.
- app.js 는 `node --check` 가 못 잡는 오류가 있었음(템플릿 안 한 줄 코드의 // 주석) → 고친 뒤 데모 화면을 실제로 띄워 오류가 없는지 볼 것. 지도를 고쳤으면 수원국 화면을 먼저 연 뒤 사업 등록 창도 열어 볼 것.

## JG css 확인 (사용자가 이 말만 하면 알아서 점검)
사용자가 'JG css 확인해줘'(화면 이름을 붙이기도 함: 업체 화면 · 수원국 화면 · 전체)라고 하면 아래를 그대로 함. 묻지 말고 점검 → 고칠 것 고침 → 캡처와 함께 보고(합치기 전).
1. `python3 -m http.server 8765 &` 뒤 `node tools/uicheck/check.js [home|geo|all] <캡처 폴더>`: 사업 190개로 부풀린 데모를 1680·1280 폭, 어두운·밝은 화면, 우리 팀·EDCF 전체로 띄워 글자 크기 · 버튼/입력칸 높이 · 카드 여백 · 카드 제목 위치 · 가운데 세 칸의 위아래 끝 · 카드 밖 넘침 · 두 줄로 떨어진 줄을 재고 어긋난 것을 뽑음.
2. 캡처를 직접 보고 사용자가 늘 보는 것을 확인: 글자 크기 · 얼라인(왼쪽 끝·오른쪽 끝·가운데) · 줄 맞춤(같은 줄의 높이·기준선) · 중복 콘텐츠(같은 말이 두 곳에) · 레이아웃(두 대시보드가 같은 틀) · 밸런스(칸 높이·여백·빈 곳) · 규격 · 화면에 설명 문구가 붙지 않았는지.
3. 업체 화면과 수원국 화면에서 같은 부품(등급 칸 · 범위 버튼 · 카드 제목 · 필터 묶음 · ✓/✕ 버튼)이 같은 모양·크기인지 나란히 비교.
4. '전체'라고 하면 `node tools/uicheck/audit.js http://localhost:8765 <캡처 폴더>`도 돌림(화면·팝업·오른쪽 창 27곳, `THEME=light` 를 붙이면 밝은 화면). '규격에서 벗어난 묶음 0개'가 기준.
4-1. '전체'일 때는 휴대폰도: `node tools/uicheck/mobile.js http://localhost:8765 <캡처 폴더>`(33곳 · `THEME=light`). '어긋난 묶음 0개'가 기준이고, 캡처도 직접 봄(도구는 넘침·가림만 잡음). 아이패드는 같은 도구에 `DEVICE='iPad Air 11 landscape'`(가로 1180×748) · `DEVICE='iPad Air 11'`(세로 820×1106)를 붙임(2026-12-08 시연용 점검 · 가로는 PC 틀, 세로는 한 줄 틀에 왼쪽 카드만 나란히 · 작은 버튼 .co-iss·.kx 는 알고 있는 것).
5. 고친 뒤 도구를 다시 돌려 0개와 화면 오류 없음을 확인. 지워진 스타일 줄이 없는지, 손대지 않은 관리 화면·팝업이 그대로인지(`tools/uicheck/screens.js` + `compare.py`)도 같이 봄. 정해 둔 예외(등급 숫자 36px · i 표시 11px · 핀 번호)는 도구에 들어 있음. 새 예외는 도구에 넣고 이 절에 적음.

## 테스트
- Python: store·news·sanctions·dart·pps 를 메모리 가짜로 바꿔 scanner.run_scan, run.main 은 가짜 함수로 순서만 확인. 지어낸 이름만.
- 화면: Playwright 로 `?demo=1`. 속도는 `tools/uicheck/idle.js`(CPU 를 느리게 해 가만히 있을 때의 주 스레드 사용량).

## 자료
- 발표 자료(Slides Artifact) = 「EDCF RADAR 보고」 https://claude.ai/artifact/9hpmrofwVoEppieyJVuFYt (11장 · 2026-12-09 기준 최신). 순서: 배경 설명 → 시연(동영상) → 시스템 설명, 시연 대본은 발표 메모에 안 넣음. 사용자가 직접 고친 판이 있으므로 고칠 때는 반드시 Artifact read 로 최신본을 받아 그 위에서. 밝은 톤, 화면 캡처는 다크, 가운뎃점(·)과 ● 안 씀. 내려받은 파일에서 글자 옆 알약이 붙어 보이므로 한 줄 안의 표시는 색 글자로. 예전 판 「EDCF RADAR 소개」(P8sKcUGGNPhx8tiRM22g61, 11월 18일)는 안 씀.
- 설계도(Artifact): https://claude.ai/artifact/JtxkBSsA5KA4Z2b57Nd8tU · 새로 세우는 순서: docs/HACKATHON.md · 함수 배포: docs/INSTANT.md
- 팀 매뉴얼 기준: 필요자료 = 사업자번호·영문명. ① EXIMIIS 부정당업자 ② MDB 5곳 영문명 조회 후 국적 한국 확인 ③ 나라장터 부정당제재(제재정지면 확인 필요).

## 확인할 것 · 남은 일
- 다음 아침 실행 로그: 걸린 시간(2026-11-27 기준 676초 = 스캔 402 + 기업목록 202 + 그 밖 → 같이 돌리게 바꾼 뒤 줄었는지) · google{blocks, off, skipped} · errors · 수원국 news_errors. Google 차단이 이어지면 다음 수단 = 업체명 Google 보완을 더 드물게, 또는 Google 검색을 함수(다른 IP)로.
- 알고 있는 한계: 세계은행 제재 API 는 구독 키가 필요해 직접 연결 불가(OpenSanctions 로 대조) · 여행경보 발령 사유는 조정 글에만 있음(바뀐 적이 없는 나라는 글이 없음) · 사업자번호 → 상호 무료 API 없음 · HWPX 재무현황은 데이터 없음.
- 다음 후보(요청 시): 뉴스 키워드 AI 추천 · 집행정지 기사로 조달청 경고 기록을 주의로 내리는 연결 · 팀별 보고서 양식 · 계정이 많아질 때의 계정 화면 개편 · '관련은 있는데 등급이 틀림' 표시 · 지도 첫 화면을 굵은 지도(110m)로 먼저.
- 안 하기로 한 것: 브라우저 저장 + 바뀐 것만 읽기(다른 사람의 판단이 늦게 보일 수 있음) · 겹친 스타일 규칙 합치기 · app.js 나누기(이득이 작음) · 실제 청구액 자동 조회(관리자 키 없음).
