"""Follows a scan that is running on Modal and brings finished chapters back. The scan itself runs on Modal's side, so this can stop
(app closed, Mac asleep, crash, no internet) and be started again: it carries on from cache/cloud/job.json. The app does that by itself. By hand:
    MODAL_ENVIRONMENT=manga-gpu uv run --no-sync --with modal python code/cloud_follow.py            # reconnect to the last scan
    MODAL_ENVIRONMENT=manga-gpu uv run --no-sync --with modal python code/cloud_follow.py want.txt   # bring back finished chapters that never arrived
Looking and bringing back uses no graphics card. An empty file cache/cloud/stop makes it stop the scan on Modal."""
import os,sys,json,time,hashlib,threading
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); DIR=os.environ.get('MANGA_CLOUD_DIR') or ROOT+'/cache/cloud'; VOL='manga-library'
SLOT=os.environ.get('MANGA_SLOT','')      # several scans at once: each has its own job and stop file
JOB,STOP=f'{DIR}/job{SLOT}.json',f'{DIR}/stop{SLOT}'; key=lambda f:hashlib.sha1(f.encode()).hexdigest()[:16]
LOCK=threading.Lock()
def save(j):
    with LOCK:
        with open(JOB+'.part','w') as f: json.dump(j,f)
        os.replace(JOB+'.part',JOB)
def bring(vol,f):
    k=key(f)+'.json.gz'; p=f'{DIR}/{k}'
    with open(p+'.part','wb') as o: [o.write(c) for c in vol.read_file('/results/'+k)]
    os.replace(p+'.part',p)
def missing(e): return isinstance(e,FileNotFoundError) or type(e).__name__=='NotFoundError'
def status(call):
    """running, over (it ended or was stopped), or away (Modal can't be reached)"""
    try: call.get(timeout=0); return 'over'
    except Exception as e:
        n=type(e).__name__
        if n=='TimeoutError': return 'running'
        if n in('FunctionTimeoutError','OutputExpiredError','NotFoundError','InputCancellation','RemoteError','InternalFailure','ExecutionError','FunctionCallCancelledError'): return 'over'
        if n=='AuthError': raise
        return 'away'
def meter(r,job,rate):
    """what the card did with the time that was paid for"""
    D=[c for c in r['done'] if 'busy' in c]; w=sum(c['seconds'] for c in D)
    if not w: return None
    g=lambda k:round(sum(c[k]*c['seconds'] for c in D)/w); on=r['spent']/rate-20; return dict(wait=round(r.get('wait',0),1),load=round(r.get('load',0),1),between=round(max(0,on-w-r.get('load',0)),1),work=round(w,1),busy=g('busy'),idle=g('idle'),watts=g('watts'),memory=max(c['memory'] for c in D),of=D[0]['of'],pages=sum(c['pages'] for c in D),poses=sum(c['poses'] for c in D),card=r.get('card','L40S'),spent=round(r['spent'],3),at=time.strftime('%Y-%m-%d'))
def follow(vol,call,job,say,nap=3,each=None,who='Modal'):
    """each(chapter) is called when a result has arrived"""
    got=set(job['got']); r=dict(done=[],spent=0.); told=None; slow=nap; line=False
    while True:
        print('',flush=True)      # if the app is gone this fails, and following ends. The scan on Modal goes on
        if os.path.exists(STOP) and not job.get('stopped'):
            try: call.cancel(terminate_containers=True); job['stopped']=True; save(job)
            except Exception as e:
                if status(call)=='over': job['stopped']=True
                else: say(step='offline',spent=round(r['spent'],3)); time.sleep(5); continue
        st=status(call)
        try:
            r=json.loads(b''.join(vol.read_file(f"/jobs/{job['id']}.json")))
            if line: line=False; say(queued=False)
        except Exception as e:
            if not missing(e): st='away'
            elif who=='Modal' and st=='running' and not line and time.time()-job['at']>30: line=True; say(queued=True)      # a scan writes this file as soon as it has a card
        if st=='away':
            if told!='away': say(step='offline',spent=round(r['spent'],3)); told='away'
            time.sleep(slow); slow=min(60,slow*2); continue
        slow=nap; new=[c for c in r['done'] if c['file'] not in got]
        try:
            for c in new:
                bring(vol,c['file']); each and each(c['file']); got.add(c['file']); job['got']=sorted(got); save(job); told='chapter'
                say(step='chapter',file=c['file'],n=job['pre']+len(got),total=job['total'],spent=round(r['spent'],3),**{k:c[k] for k in('pages','poses','seconds') if k in c})
        except Exception as e:
            if missing(e): got.add(c['file']); r.setdefault('bad',[]).append(c['file']); continue
            told=None; time.sleep(slow); continue
        if told in(None,'away'): say(step='chapter' if r['done'] else 'start',n=job['pre']+len(got),total=job['total'],spent=round(r['spent'],3)); told='on'
        if r.get('end') or st=='over' or job.get('stopped'): break
        time.sleep(nap)
    end='stopped' if job.get('stopped') else r.get('end') or 'lost'; job['over']=end; save(job); os.path.exists(STOP) and os.remove(STOP)
    m=meter(r,job,job['rate'])
    if m: say(meter=m)
    n=job['pre']+len(got); left=job['total']-n; bad=r.get('bad',[])
    if end in('failed','lost') or bad: say(error=f"{len(bad)} chapter{'s' if len(bad)!=1 else ''} could not be scanned. The first: {bad[0]}" if bad else who+' ended the scan early. Start it again: finished chapters are kept, and it goes on with the rest.')
    say(step='done' if end=='lost' else {'failed':'done'}.get(end,end),n=n,total=job['total'],left=left,spent=round(r['spent'],2))
def collect(vol,L,say):
    """chapters that were finished on Modal but never arrived here, or were improved there since"""
    try: H={os.path.basename(e.path):e.mtime for e in vol.listdir('/results')}
    except Exception as e:
        if missing(e): return
        raise
    for f in L:
        k=key(f)+'.json.gz'; p=f'{DIR}/{k}'
        if k in H and (not os.path.exists(p) or H[k]>os.path.getmtime(p)): bring(vol,f); say(step='found',file=f)
if __name__=='__main__':
    import modal; say=lambda **k:print('@'+json.dumps(k),flush=True); env=os.environ.get('MODAL_ENVIRONMENT') or 'manga-gpu'; vol=modal.Volume.from_name(VOL,environment_name=env)
    try:
        if len(sys.argv)>1: collect(vol,[x.strip() for x in open(sys.argv[1]) if x.strip()],say)
        else:
            job=json.load(open(JOB))
            if not job.get('over'): follow(vol,modal.FunctionCall.from_id(job['call']),job,say)
    except BrokenPipeError: os._exit(0)
