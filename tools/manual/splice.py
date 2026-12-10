# 따로 찍은 장면을 완성본 사이에 끼움 (완성본의 화면 · 목소리는 그대로 두고 새 장면만 더함)
#   python3 splice.py <완성본.mp4> <끼울 프레임 번호> <결과.mp4> [목소리 배율] [완성본을 다시 잇는 프레임 번호]
# 다시 잇는 번호를 주면 완성본의 그 사이(끼울 번호 ~ 그 번호 앞)는 빼고 새 장면으로 바꿈(예: 창을 닫는 동작을 새 장면이 대신할 때 · 말이 없는 구간만)
# 먼저: python3 voice.py make → PACE=calib node seg_hwpx.js → node seg_hwpx.js → ./burn.sh vid/seg_raw.mp4 vid/seg.ass vid/seg_out.mp4
# 끼울 자리는 자막이 바뀌는 순간(말이 없는 곳). 새 목소리 크기는 완성본과 같은 문장을 다시 만들어 크기 비율을 재서 맞춤(2026-12-09: 1.35)
import array, json, os, subprocess, sys, wave

HERE = os.path.dirname(os.path.abspath(__file__)); VID = os.path.join(HERE, 'vid')
FPS, SR, LEAD, FADE = 25, 48000, 0.15, 0.008


def pcm(src, out):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-vn', '-ac', '1', '-af', f'aresample={SR}:resampler=soxr', '-c:a', 'pcm_s16le', out], check=True)
    with wave.open(out) as w: a = array.array('h'); a.frombytes(w.readframes(w.getnframes())); return a


def main(orig, cut, out, gain=1.35, back=None):
    cut = int(cut); gain = float(gain); back = int(back) if back else cut
    seg = json.load(open(os.path.join(VID, 'seg.json'))); voice = json.load(open(os.path.join(VID, 'voice.json')))
    f1, f2 = round(seg['t1'] * FPS), round(seg['t2'] * FPS)
    o = pcm(orig, os.path.join(VID, 'orig.wav'))
    mid = array.array('h', bytes(2 * int((f2 - f1) / FPS * SR)))
    for c in seg['caps']:
        x = next(v for v in voice['caps'] if v['text'] == c['text'])
        a = pcm(os.path.join(VID, 'voice', x['file']), os.path.join(VID, '_v.wav')); s = int((c['start'] - seg['t1'] + LEAD) * SR); n = int(FADE * SR)
        for k in range(n): a[k] = int(a[k] * k / n); a[-1 - k] = int(a[-1 - k] * k / n)
        for k in range(min(len(a), len(mid) - s)):
            y = int(a[k] * gain); mid[s + k] = max(-32768, min(32767, y))
    at = int(cut / FPS * SR)
    quiet = max(abs(v) for v in o[at - SR // 10:at + SR // 10])  # 이음매 앞뒤 0.1초가 조용한지
    at2 = int(back / FPS * SR); gone = max([abs(v) for v in o[at:at2]] or [0])  # 빼는 구간에 말이 없는지
    whole = o[:at] + mid + o[at2:]
    with wave.open(os.path.join(VID, 'spliced.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(whole.tobytes())
    # 같은 파일을 세 번 따로 엶(한 입력을 trim 으로 둘로 나누면 뒤쪽을 기다리는 동안 앞쪽 프레임이 메모리에 쌓여 죽음)
    t = lambda f: f'{f / FPS:.3f}'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-t', t(cut), '-i', orig, '-ss', t(f1), '-t', t(f2 - f1), '-i', os.path.join(VID, 'seg_out.mp4'), '-ss', t(back), '-i', orig,
                    '-i', os.path.join(VID, 'spliced.wav'), '-filter_complex', '[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]',
                    '-map', '[v]', '-map', '3:a', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-threads', '2', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out], check=True)
    print('끼운 길이', round((f2 - f1) / FPS, 2), '초 · 자리', round(cut / FPS, 2), '초 · 이음매 소리 크기', quiet, '/ 32767 · 뺀 구간', round((back - cut) / FPS, 2), '초 소리 크기', gone, '· 새 목소리 가장 큰 소리', max(max(mid), -min(mid)))


if __name__ == '__main__':
    main(*sys.argv[1:])
