"""Private wake phrase spotting. PCM from stdin, no network or disk recording."""
import ctypes as ct
import sys,json,time
from pathlib import Path
BASE=Path(__file__).resolve().parent
library=ct.CDLL(str(BASE/'libvosk.so'))
def api(name,returns,*args):
    f=getattr(library,'vosk_'+name)
    f.argtypes=args;f.restype=returns
    return f
p,b,i=ct.c_void_p,ct.c_char_p,ct.c_int
api('set_log_level',None,i)(-1)
model=api('model_new',p,b)
recognizer=api('recognizer_new_grm',p,p,ct.c_float,b)
words=api('recognizer_set_words',None,p,i)
accept=api('recognizer_accept_waveform',i,p,b,i)
result=api('recognizer_result',b,p)
reset=api('recognizer_reset',None,p)
def detector(folder,phrases):
    m=model(bytes(BASE/folder))
    if not m:raise RuntimeError('Modello vocale assente')
    r=recognizer(m,16000,json.dumps(phrases+['[unk]']).encode())
    if not r:raise RuntimeError('Riconoscimento non disponibile')
    api('model_free',None,p)(m)
    words(r,1)
    return r
def matches(data,phrase):
    tokens=data.get('result',[])
    return (len(tokens)==2 and data.get('text')==phrase and
        all(w['conf']>=.78 for w in tokens) and .13<=tokens[0]['end']-tokens[0]['start']<=1.2 and
        .25<=tokens[1]['end']-tokens[1]['start']<=1.65 and tokens[1]['start']-tokens[0]['end']<.62)
def listen(stream):
    models=[(detector('vosk-model-small-it-0.22',['ciao orion','ciao marco','ciao come stai']),'ciao orion'),
            (detector('vosk-model-small-en-us-0.15',['hi orion','hi there','hi how are you']),'hi orion')]
    print('ready',flush=True)
    import os
    parent=os.getppid()
    total=0
    while os.getppid()==parent and parent!=1:
        chunk=stream.read(3200)
        if not chunk:break
        total+=len(chunk)
        for r,phrase in models:
            if accept(r,chunk,len(chunk))==1 and matches(json.loads(result(r)),phrase):
                print(phrase,flush=True)
                for other,_ in models:reset(other)
                total=0;break
        if total>=32000*30:
            for r,_ in models:reset(r)
            total=0
    for r,_ in models:api('recognizer_free',None,p)(r)
def decode(raw,lang):
    name="vosk-model-small-en-us-0.15" if lang=="en" else "vosk-model-small-it-0.22"
    m=model(bytes(BASE/name))
    if not m:raise RuntimeError('Modello vocale assente')
    r=api('recognizer_new',p,p,ct.c_float)(m,16000)
    api('model_free',None,p)(m)
    if not r:raise RuntimeError('Modello vocale assente')
    phrases=[]
    try:
        for i0 in range(0,len(raw),4000):
            block=raw[i0:i0+4000]
            if accept(r,block,len(block))==1:phrases.append(json.loads(result(r))['text'])
        phrases.append(json.loads(api('recognizer_final_result',b,p)(r))['text'])
        return ' '.join(t.strip() for t in phrases if t.strip())
    finally:api('recognizer_free',None,p)(r)
if __name__=='__main__':
    if '--text' in sys.argv:print(decode(sys.stdin.buffer.read(384000),sys.argv[-1]))
    else:listen(sys.stdin.buffer)
