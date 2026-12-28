"""Orion AI Italian voice. Only local phonemization, inference and playback."""
import json
from pathlib import Path
import re
import subprocess
import sys
import textwrap

BASE = Path(__file__).resolve().parent
RATE = 24000
SPEED = .965
PAIRS = (('tʃ','ʧ'), ('dʒ','ʤ'), ('ts','ʦ'), ('dz','ʣ'))

def plain(text):
    text = re.sub(r'https?://\S+|[*#`_]', ' ', text)
    text = re.sub(r'\bAI\b', 'a i', text)
    text = re.sub(r'\bFileHub\b', 'Fàil hab', text, flags=re.I)
    text = re.sub(r'\bDocSuite\b', 'Doc suìt', text, flags=re.I)
    return text.replace('…','...').strip()

def phonetics(phrase):
    # Keep the punctuation used for phrasing but leave decimals together.
    pieces = re.split(r'([;:!?]+|(?<!\d)[,.]+|[,.]+(?!\d))', phrase)
    ipa = []
    for i, part in enumerate(pieces):
        if not part.strip():
            continue
        if i % 2:
            ipa.append(part[0] + ' ')
            continue
        raw = subprocess.check_output(
            ['espeak-ng','-v','it','-q','--ipa','--stdin'],
            input=part.strip().encode(),timeout=8).decode()
        sounds = ' '.join(re.sub(r'\([a-z-]+\)', '',raw).split())
        for old, new in PAIRS:
            sounds = sounds.replace(old,new)
        ipa.append(sounds)
    return ''.join(ipa).strip()

def segments(text):
    # Short first phrase for fast playback, preserving intonation for short replies.
    if len(text)>175:
        lead = re.search(r'[.!?]\s+',text[:68])
        if lead and lead.start() >= 7:
            yield text[:lead.end()].strip()
            text = text[lead.end():]
    for paragraph in text.splitlines():
        p = ' '.join(paragraph.split())
        while len(p)>175:
            cuts = [m.end() for m in re.finditer(r'[.!?;:] (?=\S)',p[:176])]
            if not cuts:
                cuts = [m.end() for m in re.finditer(', ',p[:176])]
            end = cuts[-1] if cuts else p.rfind(' ',0,175)
            if end <= 0:
                end = 175
            yield p[:end].strip()
            p = p[end:].strip()
        if p:
            yield p

def frames(text):
    import numpy as np
    import onnxruntime as rt
    options = rt.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    options.log_severity_level = 3
    voice = rt.InferenceSession(str(BASE/'model_quantized.onnx'),options,
                                providers=['CPUExecutionProvider'])
    style = np.fromfile(BASE/'im_nicola.bin',dtype='<f4').reshape(-1,256)
    vocab = json.loads((BASE/'tokenizer.json').read_text())['model']['vocab']
    for phrase in segments(text):
        ipa = phonetics(phrase)
        if not ipa:
            continue
        if ipa[-1] not in '.,:;?!':
            ipa += '.'
        for chunk in textwrap.wrap(ipa, min(320,len(style)-1)):
            tokens = [vocab[c] for c in chunk if c in vocab and c != '$']
            if not tokens:
                continue
            n = len(tokens)
            result = voice.run(None, {
                'input_ids': np.array([[0]+tokens+[0]],np.int64),
                'style':style[n:n+1],
                'speed':np.array([SPEED],np.float32)
            })[0].reshape(-1)
            level = float(np.max(np.abs(result)))
            if np.isfinite(level) and level > .001:
                output = result * min(50000., 28700. / level)
                yield output.astype('<i2').tobytes() + bytes(4800)

def main():
    text = plain(sys.stdin.read(6000))
    if not text:
        return
    if '--sample' in sys.argv:
        for chunk in frames(text):
            sys.stdout.buffer.write(chunk)
        return
    played = False
    try:
        with subprocess.Popen(['pacat','--raw','--playback','--format=s16le',
                               '--rate='+str(RATE),'--channels=1','--latency-msec=150'],
                              stdin=subprocess.PIPE) as speaker:
            for chunk in frames(text):
                speaker.stdin.write(chunk)
                speaker.stdin.flush()
                played = True
    except Exception as exc:
        print('Sintesi vocale non disponibile:',type(exc).__name__,file=sys.stderr)
        if not played:
            subprocess.run(['espeak-ng','-v','it+m3','-s','155','--stdin'],input=text.encode())

if __name__ == '__main__':
    main()
