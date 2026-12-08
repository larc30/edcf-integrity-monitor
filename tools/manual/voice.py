# 시연 동영상 음성. Google Cloud Text-to-Speech(키는 작업 환경의 네트워크 시크릿, 헤더 X-Goog-Api-Key)
#   python3 voice.py make  → video.js 의 자막을 읽기용 문장으로 바꿔 vid/voice/NN.wav + vid/voice.json(문장별 길이)
#   python3 voice.py mix   → 녹화가 남긴 vid/caps.json · vid/marks.json 의 시각에 맞춰 vid/voice.wav, vid/out.mp4 에 얹어 vid/out_voice.mp4
import base64, json, os, re, subprocess, sys, urllib.request, wave, array

HERE = os.path.dirname(os.path.abspath(__file__))
VID = os.path.join(HERE, 'vid')
VOICE = os.environ.get('TTS_VOICE', 'ko-KR-Chirp3-HD-Erinome')
RATE = float(os.environ.get('TTS_RATE', '1.05'))
GAIN = float(os.environ.get('TTS_GAIN', '-4'))  # 원음을 조금 작게 받음: 그대로 받으면 큰 소리가 끝까지 차서 깨짐(지직거림)
SR = 24000
FADE = int(SR * 0.008)  # 문장 앞뒤 0.008초를 부드럽게(끊기는 소리 방지)
LEAD = 0.15  # 자막이 뜬 뒤 말이 시작될 때까지

# 제목 · 끝 카드에서 읽는 말(자막 없음)
MARKS = {'intro': '이디씨에프 레이더, 사용 안내입니다.', 'outro': '감사합니다. 자세한 내용은 사용 매뉴얼을 참고해 주세요.'}
# 자막 그대로 읽으면 어색한 줄은 통째로 바꿈(자막의 앞부분으로 찾음)
# 늘어놓는 말은 '가, 나, 다'로 읽으면 딱딱해서 '가와 나, 그리고 다'처럼 풀어 씀
WHOLE = {
    '뒤로 버튼은': '뒤로 버튼은 한 단계씩 되돌아갑니다. 사업에서 나라로, 나라에서 전체 지도로 돌아갑니다.',
    '단계(계약체결': '단계는 계약체결과 우선협상, 입찰중 가운데에서 고르고, 휴지통을 누르면 사업에서 뺄 수 있습니다.',
    '참여 사업은 사업': '참여 사업은 사업과 역할, 단계를 차례로 고르고, 더하기 버튼을 눌러 연결합니다.',
    '[+ 업체 추가]': '업체 추가에서는 업체명만 적으면, 다트에 등록된 기업이 후보로 나옵니다.',
    '[DART 검색]을': '다트 검색을 누르면 사업자등록번호와 대표자, 영문명과 업종을 다트에서 가져와 채웁니다.',
    '창은 오른쪽 위': '창은 오른쪽 위 엑스 버튼으로 닫습니다.',
    '업체를 누르면 이슈': '업체를 누르면 이슈와 업체 정보, 그리고 참여 사업과 검사 결과를 볼 수 있습니다.',
    '공식 제재 명단에서는': '공식 제재 명단에서는 엑시미즈와 조달청, 엠디비 명단에 걸린 업체를 출처별로 봅니다.',
    '수원국 리스크 화면입니다': '수원국 리스크 화면입니다. 사업지 주변의 여행경보와 재해, 그리고 분쟁과 감염병 소식을 지도로 봅니다.',
    '오른쪽 위 [관리자 모드]': '오른쪽 위 관리자 모드를 켜면, 업체 관리와 사업 관리, 그리고 설정 탭이 나옵니다.',
    '업체 관리입니다': '업체 관리입니다. 보기 탭과 검색, 그리고 필터로 업체를 찾습니다.',
    '수원국 · 사업명': '수원국과 사업명, 담당을 적고, 사업지 도시를 고릅니다.',
    '설정에서는': '설정에서는 리스크 키워드와 계정 권한, 그리고 메일 받는 사람을 관리합니다.',
    '사업을 누르면 사업지': '사업을 누르면 사업지 둘레 오백 킬로미터 안의 사건과 거리, 그리고 등급 근거가 보입니다.',
}
WORDS = [('제재 · 수사', '제재와 수사'), ('경고 · 주의 업체', '경고와 주의 업체'), ('계정 · 권한', '계정과 권한'), ('[미리보기 · 보내기]', '미리보기와 보내기'), ('[관련 있음] · [관련 없음]', '관련 있음과 관련 없음'),
         ('EXIMIIS', '엑시미즈'), ('MDB', '엠디비'), ('DART 에서', '다트에서'), ('DART', '다트'), ('PDF 로', '피디에프로'), ('PDF', '피디에프'), ('AI가', '에이아이가'),
         ('500km', '오백 킬로미터'), (' (관리자 계정)', ''), (' (관리자)', ''), (' · ', ', '), ('[', ''), (']', '')]


def read_text(cap):
    for k, v in WHOLE.items():
        if cap.startswith(k): return v
    t = cap.replace('\n', ' ')
    for a, b in WORDS: t = t.replace(a, b)
    return re.sub(r'\s+', ' ', t).strip()


def captions():
    src = open(os.path.join(HERE, 'video.js'), encoding='utf-8').read()
    return [c.replace('\\n', '\n').replace("\\'", "'") for c in re.findall(r"v\.cap\('((?:[^'\\]|\\.)*)'\)", src) if c]


def synth(text, out):
    body = {'input': {'text': text}, 'voice': {'languageCode': 'ko-KR', 'name': VOICE}, 'audioConfig': {'audioEncoding': 'LINEAR16', 'sampleRateHertz': SR, 'speakingRate': RATE, 'volumeGainDb': GAIN}}
    req = urllib.request.Request('https://texttospeech.googleapis.com/v1/text:synthesize', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'X-Goog-Api-Key': 'placeholder'})  # 값은 프록시가 바꿔 넣음
    with urllib.request.urlopen(req, timeout=90) as r: open(out, 'wb').write(base64.b64decode(json.load(r)['audioContent']))


def samples(f):
    with wave.open(f) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, f
        a = array.array('h'); a.frombytes(w.readframes(w.getnframes())); return a


def make():
    os.makedirs(os.path.join(VID, 'voice'), exist_ok=True)
    old = {}  # 이미 만든 문장은 번호가 바뀌어도 그대로 씀(다시 만들면 길이 · 억양이 조금 달라짐)
    try:
        for x in json.load(open(os.path.join(VID, 'voice.json')))['all']:
            if x.get('voice') == VOICE and x.get('rate') == RATE and x.get('gain') == GAIN: old[x['read']] = open(os.path.join(VID, 'voice', x['file']), 'rb').read()
    except Exception: pass
    out, chars = [], 0
    items = [('cap', c) for c in captions()] + [(k, None) for k in MARKS]
    for i, (kind, cap) in enumerate(items):
        read = read_text(cap) if kind == 'cap' else MARKS[kind]
        f = os.path.join(VID, 'voice', f'{i:02d}.wav' if kind == 'cap' else f'{kind}.wav')
        if read in old: open(f, 'wb').write(old[read])
        else: synth(read, f); chars += len(read)
        out.append({'kind': kind, 'text': cap, 'read': read, 'file': os.path.basename(f), 'dur': round(len(samples(f)) / SR, 3), 'voice': VOICE, 'rate': RATE, 'gain': GAIN, 'peak': max(abs(v) for v in samples(f))})
    json.dump({'voice': VOICE, 'rate': RATE, 'caps': [x for x in out if x['kind'] == 'cap'], 'marks': {x['kind']: x for x in out if x['kind'] != 'cap'}, 'all': out},
              open(os.path.join(VID, 'voice.json'), 'w'), ensure_ascii=False, indent=1)
    print('문장', len(out), '· 새로 만든 글자 수', chars, '· 말 길이 합', round(sum(x['dur'] for x in out), 1), '초 · 가장 큰 소리', max(x['peak'] for x in out), '/ 32767')


def mix():
    v = json.load(open(os.path.join(VID, 'voice.json')))
    caps = json.load(open(os.path.join(VID, 'caps.json')))
    marks = json.load(open(os.path.join(VID, 'marks.json')))
    assert len(caps) == len(v['caps']), (len(caps), len(v['caps']))
    place = [(c['start'] + LEAD, x) for c, x in zip(caps, v['caps'])] + [(m['t'], v['marks'][m['key']]) for m in marks]
    total = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', os.path.join(VID, 'out.mp4')]).decode())
    buf = array.array('h', bytes(2 * int(total * SR)))
    over = []
    for i, (t, x) in enumerate(sorted(place, key=lambda p: p[0])):
        a = samples(os.path.join(VID, 'voice', x['file'])); s = int(t * SR)
        if s + len(a) > len(buf): a = a[:len(buf) - s]
        for k in range(min(FADE, len(a) // 2)): a[k] = int(a[k] * k / FADE); a[-1 - k] = int(a[-1 - k] * k / FADE)
        for k in range(len(a)):
            y = buf[s + k] + a[k]; buf[s + k] = 32767 if y > 32767 else -32768 if y < -32768 else y
        place_end = t + x['dur']
        over.append((t, place_end, x['read'][:16]))
    over.sort()
    bad = [(round(a[1] - b[0], 2), a[2]) for a, b in zip(over, over[1:]) if a[1] > b[0] - 0.05]
    with wave.open(os.path.join(VID, 'voice.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(buf.tobytes())
    # 크기는 전체에 같은 배율 하나만(문장마다 크기가 출렁이지 않게): 평균 -17 LUFS. 그래서 -2dB 를 넘는 몇 군데만 부드럽게 눌러 줌(잘라 내지 않음)
    m = subprocess.run(['ffmpeg', '-hide_banner', '-i', os.path.join(VID, 'voice.wav'), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'], capture_output=True, text=True).stderr
    j = json.loads(m[m.rindex('{'):m.rindex('}') + 1]); gain = round(-17 - float(j['input_i']), 2)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(VID, 'out.mp4'), '-i', os.path.join(VID, 'voice.wav'), '-map', '0:v', '-map', '1:a',
                    '-c:v', 'copy', '-af', f'volume={gain}dB,alimiter=limit=0.79:attack=5:release=80:level=disabled,aresample=48000:resampler=soxr', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', os.path.join(VID, 'out_voice.mp4')], check=True)
    print('말이 겹치는 곳:', bad or '없음', '· 길이', round(total, 1), '초 · 소리 배율', gain, 'dB (원래 평균', j['input_i'], 'LUFS · 최대', j['input_tp'], 'dB)')


if __name__ == '__main__':
    {'make': make, 'mix': mix}[sys.argv[1]]()
