# 시연 동영상 음성. Google Cloud Text-to-Speech(키는 작업 환경의 네트워크 시크릿, 헤더 X-Goog-Api-Key)
#   python3 voice.py make  → video.js 의 자막을 읽기용 문장으로 바꿔 vid/voice/NN.wav + vid/voice.json(문장별 길이)
#   python3 voice.py mix   → 녹화가 남긴 vid/caps.json · vid/marks.json 의 시각에 맞춰 vid/voice.wav, vid/out.mp4 에 얹어 vid/out_voice.mp4
import base64, json, os, re, subprocess, sys, urllib.request, wave, array

HERE = os.path.dirname(os.path.abspath(__file__))
VID = os.path.join(HERE, 'vid')
VOICE = os.environ.get('TTS_VOICE', 'ko-KR-Chirp3-HD-Erinome')
RATE = float(os.environ.get('TTS_RATE', '1.05'))
SR = 24000
LEAD = 0.15  # 자막이 뜬 뒤 말이 시작될 때까지

# 제목 · 끝 카드에서 읽는 말(자막 없음)
MARKS = {'intro': '이디씨에프 레이더, 사용 안내입니다.', 'outro': '감사합니다. 자세한 내용은 사용 매뉴얼을 참고해 주세요.'}
# 자막 그대로 읽으면 어색한 줄은 통째로 바꿈(자막의 앞부분으로 찾음)
WHOLE = {
    '뒤로 버튼은': '뒤로 버튼은 한 단계씩 되돌아갑니다. 사업, 나라, 전체 지도 순서입니다.',
    '단계(계약체결': '계약체결, 우선협상, 입찰중 가운데 단계를 고르고, 휴지통으로 사업에서 뺄 수 있습니다.',
    '참여 사업은 사업': '참여 사업은 사업, 역할, 단계를 고르고, 더하기 버튼을 눌러 연결합니다.',
    '[+ 업체 추가]': '업체 추가에서 업체명과 사업자등록번호를 적고, 참여 사업을 연결합니다.',
    '창은 오른쪽 위': '창은 오른쪽 위 엑스 버튼으로 닫습니다.',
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
    body = {'input': {'text': text}, 'voice': {'languageCode': 'ko-KR', 'name': VOICE}, 'audioConfig': {'audioEncoding': 'LINEAR16', 'sampleRateHertz': SR, 'speakingRate': RATE}}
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
            if x.get('voice') == VOICE and x.get('rate') == RATE: old[x['read']] = open(os.path.join(VID, 'voice', x['file']), 'rb').read()
    except Exception: pass
    out, chars = [], 0
    items = [('cap', c) for c in captions()] + [(k, None) for k in MARKS]
    for i, (kind, cap) in enumerate(items):
        read = read_text(cap) if kind == 'cap' else MARKS[kind]
        f = os.path.join(VID, 'voice', f'{i:02d}.wav' if kind == 'cap' else f'{kind}.wav')
        if read in old: open(f, 'wb').write(old[read])
        else: synth(read, f); chars += len(read)
        out.append({'kind': kind, 'text': cap, 'read': read, 'file': os.path.basename(f), 'dur': round(len(samples(f)) / SR, 3), 'voice': VOICE, 'rate': RATE})
    json.dump({'voice': VOICE, 'rate': RATE, 'caps': [x for x in out if x['kind'] == 'cap'], 'marks': {x['kind']: x for x in out if x['kind'] != 'cap'}, 'all': out},
              open(os.path.join(VID, 'voice.json'), 'w'), ensure_ascii=False, indent=1)
    print('문장', len(out), '· 새로 만든 글자 수', chars, '· 말 길이 합', round(sum(x['dur'] for x in out), 1), '초')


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
        for k in range(len(a)):
            y = buf[s + k] + a[k]; buf[s + k] = 32767 if y > 32767 else -32768 if y < -32768 else y
        place_end = t + x['dur']
        over.append((t, place_end, x['read'][:16]))
    over.sort()
    bad = [(round(a[1] - b[0], 2), a[2]) for a, b in zip(over, over[1:]) if a[1] > b[0] - 0.05]
    with wave.open(os.path.join(VID, 'voice.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(buf.tobytes())
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(VID, 'out.mp4'), '-i', os.path.join(VID, 'voice.wav'), '-map', '0:v', '-map', '1:a',
                    '-c:v', 'copy', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', os.path.join(VID, 'out_voice.mp4')], check=True)
    print('말이 겹치는 곳:', bad or '없음', '· 길이', round(total, 1), '초')


if __name__ == '__main__':
    {'make': make, 'mix': mix}[sys.argv[1]]()
