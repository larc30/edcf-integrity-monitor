# 사용 매뉴얼 만들기 (PDF · 자막 있는 시연 동영상)

데모 화면(`index.html?demo=1`, 가상 데이터)을 자동으로 띄워 찍습니다. 실제 계정의 메일 주소·아이디는 가상 이름으로 바꿔 찍힙니다(common.js).

준비
- 저장소 맨 위에서 `python3 -m http.server 8765`
- 글꼴: `tools/font/web` 에 Pretendard 를 풀어 둠 (저장소에는 넣지 않음)
  `npm pack pretendard@1.3.9` → `tar -xzf pretendard-1.3.9.tgz -C tools/font/web --strip-components=4 package/dist/web/variable package/dist/public/variable/PretendardVariable.ttf`
- Playwright(Chromium) · ffmpeg(libx264 · libass)

PDF 매뉴얼
1. `node tools/manual/figdefs.js` → `fig/` 에 번호 표시가 얹힌 화면 32장 (화면 요소 이름이 바뀌면 '못 찾음'으로 알려 줌)
2. `python3 tools/manual/manual.py` → `manual.html` (화면 하나 = 한 쪽 · 본문·번호별 설명은 이 파일에) · `node tools/manual/fitchk.js` 로 쪽마다 넘침·빈 곳 확인
3. `node tools/manual/topdf.js` → `manual.pdf`

시연 동영상
1. `mkdir -p tools/manual/vid && node tools/manual/video.js` → `vid/raw.mp4`(화면 녹화) + `vid/cap.ass`(자막). 시나리오와 자막 문구는 video.js 에
2. `tools/manual/burn.sh vid/raw.mp4 vid/cap.ass vid/out.mp4` → 1920×1080, 아래 자막 띠

음성(선택 · Google Cloud Text-to-Speech, 키는 작업 환경의 네트워크 시크릿: 호스트 texttospeech.googleapis.com · 헤더 X-Goog-Api-Key)
1. 녹화 전에 `python3 tools/manual/voice.py make` → 자막을 읽기용 문장으로 바꿔 `vid/voice/` 에 문장별 음성, `vid/voice.json` 에 길이. 읽는 법(EXIMIIS · DART 등)과 목소리 · 빠르기는 voice.py 위쪽에
2. `PACE=calib node tools/manual/video.js` 로 한 번 먼저 찍음 → `vid/pace.json`(문장마다 장면 속도를 음성 길이에 맞추는 배율). 자막이나 장면을 고쳤으면 다시
3. `node tools/manual/video.js` 는 voice.json 이 있으면 한 문장이 끝난 뒤 1초 쉬고 다음 장면으로 넘어감(음성 없이 찍으려면 `VOICE=0`)
4. burn.sh 뒤에 `python3 tools/manual/voice.py mix` → `vid/out_voice.mp4` (자막 시각에 맞춰 음성을 얹음 · 크기는 전체에 같은 배율 하나만, 누르기나 자동 크기 맞춤은 목소리가 깨져 들려서 안 씀)

장면 끼우기(완성본을 다시 찍지 않고 한 장면만 더할 때 · 2026-12-09 업체 보고서 내려받기)
1. 장면은 video.js 에 함수로 두고(`hwpxScene`: 검색으로 연 업체 상세가 열려 있는 상태에서 시작해 창을 닫고 끝남) 전체 녹화 순서에도 넣음
2. `python3 voice.py make` → `DEMO_NOW=<완성본을 찍은 시각> PACE=calib node seg_hwpx.js` → 같은 명령을 `PACE` 없이 한 번 더 → `./burn.sh vid/seg_raw.mp4 vid/seg.ass vid/seg_out.mp4` (모두 tools/manual 에서)
3. `python3 splice.py ../../manual/edcf-radar-video.mp4 <끼울 프레임 번호> vid/new.mp4 <목소리 배율> [다시 잇는 프레임 번호]`: 끼울 자리는 말이 없고 화면·커서가 멈춰 있는 프레임, 배율은 완성본에 있는 문장을 다시 만들어 크기 비율을 잰 값. 다시 잇는 번호를 주면 그 사이의 완성본은 빠짐(2026-12-10: 3420 ~ 3475 = 검색 장면의 창 닫기를 빼고 새 장면이 닫음, 배율 1.35)
- `DEMO_NOW` 는 완성본 화면의 '마지막 스캔' 시각 + 2시간(예: 2026-12-08T16:28:30+09:00). 날짜 표시가 같아야 이음매가 안 보임
- 한글에서 연 문서 화면은 `tools/manual/hwpx-doc-1.png`, `-2.png` 가 있을 때만 들어감: 데모에서 내려받은 파일을 한글에서 열어 PDF 나 그림으로 저장한 것(이 작업 환경에는 한글 글꼴이 없어 직접 못 그림)

만든 중간 파일(fig · vid · manual.html · manual.pdf)은 저장소에 넣지 않습니다. 완성본은 저장소 맨 위 manual/ 에 edcf-radar-manual.pdf · edcf-radar-video.mp4 로 바꿔 넣습니다(계정 메뉴의 [사용 매뉴얼]이 이 파일을 엶).
