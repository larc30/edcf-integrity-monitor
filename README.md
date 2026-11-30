# EDCF RADAR — 업체 · 수원국 리스크 모니터링

> RADAR = Risk Alert & Debarment Auto-Reporter

EDCF 사업에 참여하는 업체(F/S · 컨설턴트 · 본구매)의 제재·수사 이슈와 수원국의 안전 이슈를 매일 자동으로 점검해, 대시보드와 아침 메일로 알려 주는 시스템입니다.

```
[GitHub Pages: 대시보드]  ⇄  [Firebase Firestore]  ⇄  [GitHub Actions: monitor/ (Python)]
                                   ⇅
                    [Firebase 함수: 즉시 실행 · DART 찾기]
```

- **화면**: GitHub Pages(`index.html`, `assets/`). Google 로그인 뒤 등록된 계정만 볼 수 있습니다. 가상 데이터로 보는 데모는 주소 끝에 `?demo=1`.
- **데이터**: Firebase Firestore
- **검사**: GitHub Actions 가 `monitor/`(Python)를 실행: 뉴스 수집 → AI 판정 → 공식 제재 명단 대조 → 수원국 정보 수집 → 메일
- 사용 방법은 화면 오른쪽 위 계정 메뉴의 **사용 매뉴얼**(PDF · 동영상)을 보세요. 새로 세우는 순서는 [docs/HACKATHON.md](docs/HACKATHON.md), 바뀐 기록은 [docs/HISTORY.md](docs/HISTORY.md).

## 무엇을 확인하나

| 구분 | 출처 |
|---|---|
| 뉴스 | 네이버 검색 API · Google 뉴스 (제재 키워드 검색 + 업체명 검색) → Claude 가 관련 여부·등급 판정 |
| 공식 제재 명단 | EDCF 부정당업자(EXIMIIS 명단을 화면에서 올림) · 조달청 나라장터 부정당제재 · MDB 5곳(World Bank · ADB · AfDB · IDB · EBRD) |
| 업체 식별 | DART 기업개황(사업자번호 · 대표자 · 영문명 · 업종) |
| 수원국 | 외교부 여행경보 · USGS 지진 · GDACS 재난 · WHO 발표 · 나라별 뉴스 |

## 등급

| 등급 | 기준 |
|---|---|
| 경고 | 지금 유효한 제재 (입찰참가자격 제한 · MDB 제재 · EDCF 부정당업자 등록 · 기간 중인 영업정지) |
| 주의 | 제재로 이어질 수 있는 진행 중 사안 (수사 · 기소 · 과징금 · 부도 · 회생 · 집행정지) |
| 정상 | 그 밖 |

'참고'는 등급이 아니라 지난 이력 표시입니다. '정상'은 "문제가 없다는 보장"이 아니라 "확인한 범위에서 발견되지 않음"이며, 업체마다 무엇을 확인했는지(검사 결과)가 기록됩니다. 뉴스로 잡힌 이슈는 담당자가 **✓ 관련 있음 / ✕ 관련 없음**으로 판단하고, 그 판단이 다음 AI 판정의 예시가 됩니다.

## 스캔 종류

| 언제 | 대상 |
|---|---|
| 매일 아침 자동 | 진행 중 사업에 연결된 업체(업체명 검색 포함) + 수원국 → 메일 |
| 업체 화면 [지금 스캔] | 진행 중 사업에 연결된 업체 (제재 키워드 기사 + 공식 명단) |
| 수원국 화면 [지금 스캔] | 수원국 정보만 |
| 업체 상세 [업체 스캔] | 그 업체만 |
| 업체 관리 > 도구 > [전체 업체 스캔] | 등록된 모든 업체 + 수원국 |

화면의 버튼은 Firestore `requests` 에 요청을 남기고, Firebase 함수(`kickQueue`)가 그 순간 GitHub Actions 를 깨웁니다. 회사망에서 GitHub 가 막혀 있어도 동작합니다.

## 처음 설정 (한 번만)

1. **Firestore 규칙**: Firebase 콘솔 → Firestore Database → 규칙 탭에 `firestore.rules` 내용을 붙여 넣고 [게시]
2. **GitHub Secrets** (Settings → Secrets and variables → Actions)

   | 이름 | 값 | |
   |---|---|---|
   | `FIREBASE_SERVICE_ACCOUNT` | Firebase 서비스 계정 JSON 내용 전체 | 필수 |
   | `NAVER_APIHUB_KEY_ID` / `NAVER_APIHUB_KEY` | NAVER API HUB 검색 API 인증 정보 | 권장 |
   | `ANTHROPIC_API_KEY` | Claude API 키 (없으면 키워드 규칙으로 판정) | 권장 |
   | `DART_API_KEY` | DART OpenAPI 인증키 | 권장 |
   | `DATA_GO_KR_KEY` | 공공데이터포털 일반 인증키(Decoding). 아래 세 서비스에 활용신청 | 권장 |
   | `SMTP_USER` / `SMTP_PASSWORD` | Gmail 주소 / 앱 비밀번호 | 메일을 보낼 때 |

   공공데이터포털 활용신청: 조달청_나라장터 사용자정보 서비스(15129466) · 외교부_국가·지역별 여행경보 · 외교부_국가·지역별 특별여행주의보
3. **GitHub Pages**: Settings → Pages → Deploy from a branch → `main` / `(root)`
4. **Firebase 로그인 도메인**: Authentication → 설정 → 승인된 도메인에 Pages 주소 추가
5. **Firebase 함수**(즉시 실행 · DART 찾기 · 주 1회 기업목록): [docs/INSTANT.md](docs/INSTANT.md)
6. **매일 아침 실행**: Google Apps Script 에 [`tools/relay.gs`](tools/relay.gs)를 붙여 넣고 `daily` 함수를 매일 오전 7~8시 트리거로 등록 (GitHub 자체 예약은 자주 늦어져 보조로만 씀 · 둘 다 돌아도 하루 한 번만 실행)
7. **계정**: 슈퍼관리자는 `firestore.rules` · `assets/firebase-config.js` · `functions/index.js` 세 곳에 같은 목록으로 고정. 팀 관리자·팀원은 화면의 설정 > 계정·권한에서 추가
8. **업체·사업 등록**: 관리자 모드 → 업체 관리 [도구 > 일괄 등록], 사업 관리에서 사업을 만들고 업체를 역할 칸으로 끌어다 놓기, 공식 제재 명단 창에서 EXIMIIS 명단 올리기

## GitHub Actions 작업 (Actions → 업체 모니터링 → Run workflow)

| 작업 | 내용 |
|---|---|
| `daily` | 아침 실행과 같음 (스캔 + 수원국 + 메일) |
| `scan` | 스캔 + 메일 미리보기 갱신. `companies` 에 업체명을 적으면 그 업체만, 비우면 모든 업체 |
| `queue` | 화면에서 남긴 요청 처리 (요청이 없으면 바로 끝남) |
| `report-test` / `report` | `test_to` 로 테스트 메일 1통 / 받는 사람 전체에게 보내기 |
| `preview` | 메일 미리보기만 갱신 |
| `dart` | DART 기업목록을 `data/corp_master.json` 으로 저장 (매주 월요일 자동) |

공개 저장소라 실행 로그에는 건수만 남깁니다(업체명·사업자번호·메일 주소 없음). 오류 내용은 화면의 설정 > 고급 > 실행 기록에서 봅니다.

## 구조

```
index.html, assets/        화면 (app.js 업체 · geo.js 수원국 · style.css)
demo/                      데모용 가짜 Firebase 와 가상 데이터
firestore.rules            Firestore 보안 규칙
functions/                 Firebase 함수 (kickQueue · dartFind · weeklyDart)
monitor/                   검사 프로그램 (GitHub Actions)
  run.py                   진입점
  scanner.py               업체 스캔: 수집 → 걸러내기 → 판정 → 명단 대조
  analyzer.py              Claude 판정 / 키워드 규칙
  geo.py                   수원국 정보 수집
  report.py                아침 메일
  sources/                 news(네이버 · Google) · sanctions(MDB) · pps(조달청) · dart
tools/                     화면 점검(uicheck) · 정리(cleanup) · 매뉴얼(manual) · 데모 · relay.gs
manual/                    사용 매뉴얼 PDF · 동영상
.github/workflows/monitor.yml
```

## 참고

- MDB 제재 명단은 OpenSanctions 공개 데이터셋을 씁니다. **비상업적 이용 라이선스(CC BY-NC)**이므로 정식 도입 때 라이선스를 확인해야 합니다.
- `assets/firebase-config.js` 의 apiKey 는 웹용 공개 값입니다. 데이터 보호는 로그인과 보안 규칙으로 합니다.
- 공개 저장소는 60일 동안 커밋이 없으면 GitHub 가 예약 실행을 멈춥니다. 그럴 때는 Actions 탭에서 다시 켭니다.

## 자료 출처

- 세계 지도: Natural Earth (공개 자료)
- 도시 목록(`assets/cities.json`): GeoNames, CC BY 4.0
