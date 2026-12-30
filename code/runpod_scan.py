"""Scan chapters on a rented Runpod card and bring the results back. The app's Cloud page runs this for you; by hand:
    uv run --no-sync --with boto3 python code/runpod_scan.py start files.txt --cap 1 --card L40S
    uv run --no-sync --with boto3 python code/runpod_scan.py follow      reconnect to the last scan
    uv run --no-sync --with boto3 python code/runpod_scan.py clean       delete storage that was left behind
Storage costs money on Runpod, so it only exists during a scan. Chapters go there in parts, each is removed once the card is done with it, and at the
end the storage itself is deleted, but only when every finished result is here. The files in library/ are never touched."""
import os,sys,json,time,gzip,threading,argparse
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import runpod_side as P,cloud_follow as F; from cloud_send import send
PART=4e9; GB=10; say=lambda **k:print('@'+json.dumps(k),flush=True)
def cut(L,size,most=PART):
    """very large scans in parts that fit the storage two at a time"""
    O=[[]]; b=0
    for x in L:
        if O[-1] and b+size(x)>most: O.append([]); b=0
        O[-1].append(x); b+=size(x)
    return O
class Parts:
    """all parts of a scan, as one call that cloud_follow.py can follow"""
    def __init__(s,job,vol,root): s.job,s.vol,s.root=job,vol,root; s.dead=set(); s.off=threading.Event(); s.why=None; s.told=None
    def over(s,p):
        if p['id'] in s.dead: return True
        r=P.state(s.job['endpoint'],p['id'])
        if r is None or r['status'] in P.OVER: s.dead.add(p['id']); return True
        p['now']=r['status']; return False
    def get(s,timeout=0):
        L=[p for p in s.job['parts'] if p['id']]
        O=[s.over(p) for p in L]; t=dict(queued=any(not o for o in O) and not any(p.get('now')=='IN_PROGRESS' for p,o in zip(L,O) if not o),part=min(sum(O)+1,len(s.job['parts'])),parts=len(s.job['parts']))
        if L and t!=s.told: s.told=t; say(**t)
        if not all(O) or (len(L)<len(s.job['parts']) and not s.off.is_set()): raise TimeoutError
    def cancel(s,**_):
        s.off.set()
        for p in s.job['parts']:
            if p['id'] and not s.over(p): P.cancel(s.job['endpoint'],p['id'])
    def spent(s):
        try: return json.loads(b''.join(s.vol.read_file(f"/jobs/{s.job['id']}.json")))['spent']
        except FileNotFoundError: return 0.
    def feed(s,nap=5):
        """sends the parts one after another. A part is only started when all of it is there, and there are never more than two on the storage"""
        J=s.job; slow=nap
        for i,p in enumerate(J['parts']):
            while not p['id'] and not s.off.is_set():
                try:
                    if i>1 and not s.over(J['parts'][i-2]): time.sleep(nap); continue
                    if i>1: [s.vol.remove(x) for x in J['parts'][i-2]['files']]
                    send(s.vol,p['files'],s.root,lambda **k:say(**{a:b for a,b in k.items() if a!='step' or i==0}))
                    left=J['cap']-s.spent()
                    if left<=0: s.off.set(); return
                    if s.off.is_set(): return
                    secs=min(86400,left/J['rate']+600); p['id']=P.submit(J['endpoint'],'scan',dict(job=J['id'],files=p['files'],cap=J['cap'],redo=p['files'],rate=J['rate'],sent=time.time(),bodies=J['bodies'],joints=J['joints'],part=i,last=i==len(J['parts'])-1),secs); F.save(J); slow=nap
                    if i==0: say(step='start')
                except P.AuthError as e: s.why=str(e); s.off.set(); return
                except Exception as e:
                    s.why=f'{type(e).__name__}: {e}'[:200]; print('sending',s.why,flush=True); time.sleep(slow); slow=min(120,slow*2)
def good(f):
    try: json.load(gzip.open(f"{F.DIR}/{F.key(f)}.json.gz",'rt')); return True
    except Exception: return False
def clean(job,vol,nap=5,tries=24):
    """stops what still runs, brings home what is finished, then deletes the storage. Returns True when nothing is left that costs money"""
    ep=job['endpoint']
    for p in job['parts']:
        if p['id']:
            r=P.state(ep,p['id'])
            if r and r['status'] not in P.OVER: P.cancel(ep,p['id'])
    v=job.get('volume') or P.find('manga-'+job['id'])
    if not v: job['clean']=True; F.save(job); return True
    vol=vol or P.Vol(v,job['dc']); K={F.key(f):f for f in job['files']}
    for e in vol.listdir('/results'):
        f=K.get(os.path.basename(e.path).split('.')[0])
        if f and e.path.endswith('.json.gz') and not(f in job['got'] and good(f)):
            F.bring(vol,f)
            if not good(f): raise OSError('A finished result did not arrive whole.')
            f in job['got'] or job['got'].append(f); F.save(job); say(step='found',file=f)
    P.ask('PATCH',f'{P.API}/serverless/{ep}',dict(mounts=dict(network=[]),dataCenterIds=[],workers=dict(min=0,max=0,idleTimeout=5)))      # also sends the last worker home: storage that a worker still holds can't be deleted. aim() lets one in again
    for i in range(tries):
        try:
            if P.drop(v): job['volume']=None; job['clean']=True; F.save(job); return True
        except P.AuthError: raise
        except OSError as e: print('storage',e,flush=True)
        time.sleep(nap)
    return False
def tidy(job,vol=None,**k):
    try: ok=clean(job,vol,**k)
    except Exception as e: print('storage',repr(e),flush=True); ok=False
    say(storage=not ok)
    return ok
def go(job,root,nap=3):
    vol=P.Vol(job['volume'],job['dc']); c=Parts(job,vol,root); t=threading.Thread(target=c.feed,daemon=True); t.start()
    def each(f):
        if not good(f): raise OSError('A result did not arrive whole.')
        vol.remove(f)
    F.follow(vol,c,job,say,nap,each,'Runpod'); c.off.set(); t.join(60)
    if c.why and not job['got']: say(error='Sending to Runpod did not work. '+c.why)
    return tidy(job,vol)
def start(L,root,cap,card,again=False,bodies=True,joints='sdpose',part=PART):
    J=F.JOB
    if os.path.exists(J) and json.load(open(J)).get('volume') and not tidy(json.load(open(J))): say(error='Storage of the last Runpod scan could not be deleted yet. Try again in a few minutes.'); return
    s=P.stock().get(card)
    if not s or not s['where']: say(error=f'No {card} is free on Runpod right now. Choose another card, or try again later.',nocard=True); return
    dc=max(s['where'],key=lambda d:('LOW','MEDIUM','HIGH').index(s['where'][d])); ep=P.endpoint(); size=lambda x:os.path.getsize(f'{root}/{x}')
    job=dict(provider='Runpod',id=time.strftime('%Y%m%d-%H%M%S'),card=card,dc=dc,endpoint=ep,volume=None,files=L,parts=[dict(files=p,id=None) for p in cut(L,size,part)],pre=0,total=len(L),cap=cap,got=[],rate=s['hour']/3600,at=time.time(),bodies=bodies,joints=joints,model=joints)
    os.makedirs(F.DIR,exist_ok=True); os.path.exists(F.STOP) and os.remove(F.STOP); F.save(job)      # written down first: after a crash the storage can be found by its name
    try: job['volume']=P.make('manga-'+job['id'],dc,GB); F.save(job); P.aim(ep,card,s,dc,job['volume'],86400)
    except Exception as e: say(error=f'Runpod could not get ready. {e}'[:300]); job['over']='failed'; F.save(job); tidy(job); return
    say(step='send',card=card,where=dc,parts=len(job['parts'])); go(job,root)
if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('do',choices=('start','follow','clean')); a.add_argument('files',nargs='?'); a.add_argument('--cap',type=float,default=1.); a.add_argument('--card',default='L40S',choices=list(P.CARDS)); a.add_argument('--again',action='store_true'); a.add_argument('--joints',action='store_true',help='no 3D bodies'); a.add_argument('--model',default='sdpose'); a=a.parse_args(); root=F.ROOT
    try:
        if a.do=='start':
            L=[x.strip() for x in open(a.files) if x.strip() and os.path.exists(f'{root}/{x.strip()}')]
            if L: start(L,root,a.cap,a.card,a.again,not a.joints,a.model)
            else: say(error='No chapters to scan.')
        else:
            job=json.load(open(F.JOB))
            if job.get('provider')!='Runpod': say(error='The last scan was not on Runpod.')
            elif a.do=='follow' and not job.get('over') and job.get('volume'): go(job,root)
            else:
                job.get('over') or job.update(over='lost'); F.save(job); tidy(job)
    except BrokenPipeError: os._exit(0)
    except P.AuthError as e: say(error=str(e)); sys.exit(1)
