"""Your own Modal storage as a mailbox between your computers: finished results go in, and every computer with the same Modal account takes out what it's missing.
The app runs this every few minutes. No graphics card is used, and nothing is ever deleted there. How long scans took travels the same way (/stats), without names of series or chapters. By hand:
    MODAL_ENVIRONMENT=manga-gpu uv run --no-sync --with modal python code/cloud_share.py want.txt      # want.txt: the chapters in this library
Results that belong to a chapter of want.txt land in cache/cloud. All others land in cache/cloud/shared: the app looks whether a chapter
with the same pages is here under another name."""
import os,sys,json,gzip,hashlib; from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import cloud_follow as F
def fetch(vol,k,p):
    """whole or not at all"""
    os.makedirs(os.path.dirname(p),exist_ok=True); q=p+'.share'
    with open(q,'wb') as o: [o.write(c) for c in vol.read_file('/results/'+k)]
    with gzip.open(q,'rt') as g: f=json.load(g)['file']
    os.replace(q,p); return f
def timings(vol,D,S,keep,say):
    T=D+'/stats'; os.makedirs(T,exist_ok=True); mine=os.environ.get('MANGA_ME',''); p=f'{T}/{mine}.json'
    try: far={os.path.basename(e.path):e.mtime for e in vol.listdir('/stats') if e.path.endswith('.json')}
    except Exception as e:
        if not F.missing(e): raise
        far={}
    if mine and os.path.exists(p):
        h=hashlib.sha1(open(p,'rb').read()).hexdigest()
        if S.get('stats')!=h or mine+'.json' not in far:
            with vol.batch_upload(force=True) as u: u.put_file(p,f'/stats/{mine}.json')
            S['stats']=h; keep()
    for k,m in far.items():
        q=f'{T}/{k}'
        if k==mine+'.json' or os.path.exists(q) and S.get('stats/'+k)==m: continue
        b=b''.join(vol.read_file('/stats/'+k)); json.loads(b); open(q+'.part','wb').write(b); os.replace(q+'.part',q); S['stats/'+k]=m; say(stats=k)
def share(vol,L,say):
    D=F.DIR; M=D+'/share.json'
    try: S=json.load(open(M))
    except (OSError,ValueError): S={}
    try: H={os.path.basename(e.path):e for e in vol.listdir('/results') if e.path.endswith('.json.gz')}
    except Exception as e:
        if not F.missing(e): raise
        H={}
    def keep():
        with open(M+'.part','w') as o: json.dump(S,o)
        os.replace(M+'.part',M)
    # out: what Runpod found for this computer. Modal's own results are there already. S notes when a file was last looked at, so nothing goes round in circles
    up=[]
    for k in sorted(os.listdir(D)):
        p=f'{D}/{k}'; m=k.endswith('.json.gz') and os.path.getmtime(p)
        if not m or S.get(k)==m: continue
        try: o=json.load(gzip.open(p,'rt'))
        except (OSError,ValueError,EOFError): continue
        if o.get('provider')!='Runpod' or o.get('via') or k in H and (H[k].size==os.path.getsize(p) or H[k].mtime>m): S[k]=m; continue
        up.append((k,p,m))
    for i in range(0,len(up),50):
        with vol.batch_upload(force=True) as u: [u.put_file(p,'/results/'+k) for k,p,_ in up[i:i+50]]
        S.update({k:m for k,_,m in up[i:i+50]}); keep()
    if up: say(sent=len(up))
    # timings: every computer puts in its own list, and reads those of the others
    try: timings(vol,D,S,keep,say)
    except Exception as e: print('share timings',type(e).__name__,e,flush=True)      # results are more important, and go on
    # in: what this computer doesn't have, or what was improved since
    N={F.key(f)+'.json.gz':f for f in L}; sent={k for k,_,_ in up}; W=[]
    for k,e in H.items():
        p=f'{D}/{k}' if k in N else f'{D}/shared/{k}'
        if k in sent or os.path.exists(p) and e.mtime<=os.path.getmtime(p) or k in N and os.path.exists(p) and e.size==os.path.getsize(p): continue
        W.append((k,p))
    def one(w):
        try: fetch(vol,*w); return w
        except Exception as x: print('share',w[0],repr(x),flush=True)      # next time
    with ThreadPoolExecutor(8) as ex:
        for w in ex.map(one,W):
            if w and w[0] in N: S[w[0]]=os.path.getmtime(w[1]); say(file=N[w[0]])
            elif w: say(other=w[0])
    keep()
if __name__=='__main__':
    import modal; say=lambda **k:print('@'+json.dumps(k),flush=True); vol=modal.Volume.from_name(F.VOL,environment_name=os.environ.get('MODAL_ENVIRONMENT') or 'manga-gpu')
    try: share(vol,[x.strip() for x in open(sys.argv[1]) if x.strip()],say)
    except BrokenPipeError: os._exit(0)
    except Exception as e: print('share',type(e).__name__,e,flush=True); sys.exit(1)
