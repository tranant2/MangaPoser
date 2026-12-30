"""Checks runpod_scan.py against a pretend Runpod, without a network or money:  python code/test_runpod.py"""
import os,sys,json,gzip,time,shutil,tempfile,threading,io,contextlib
D=tempfile.mkdtemp(); os.environ['MANGA_CLOUD_DIR']=D+'/cloud'; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import runpod_side as P,runpod_scan as X,cloud_follow as F
class Vol:
    """a folder that behaves like the storage"""
    most=0
    def __init__(s,v,dc): s.d=f'{D}/vol/{v}'; assert os.path.isdir(s.d),'storage is gone'
    def listdir(s,d):
        p=s.d+'/'+d.strip('/'); return [P.Entry(d.strip('/')+'/'+n,os.path.getsize(p+'/'+n),os.path.getmtime(p+'/'+n)) for n in os.listdir(p) if not n.endswith('.part')] if os.path.isdir(p) else []
    def read_file(s,p):
        if NET['off']: raise ConnectionError('no network')
        try: yield open(s.d+'/'+p.lstrip('/'),'rb').read()
        except FileNotFoundError: raise P.Gone(p)
    def remove(s,p):
        q=s.d+'/'+p.lstrip('/'); f=p.lstrip('/'); os.path.exists(q) and os.remove(q); LOG.append(('removed',f,X.good(f)))
    def batch_upload(s,force=True): return Up(s)
class Up:
    def __init__(s,v): s.v=v
    def __enter__(s): return s
    def __exit__(s,*a): Vol.most=max(Vol.most,sum(os.path.getsize(os.path.join(a,f)) for a,_,L in os.walk(s.v.d+'/library') for f in L))
    def put_file(s,a,b): q=s.v.d+b; os.makedirs(os.path.dirname(q),exist_ok=True); shutil.copy(a,q)
def worker():
    """does what scan_core.run does, with made-up results"""
    while True:
        j=next((i for i,x in JOBS.items() if x['status']=='IN_QUEUE'),None)
        if j is None or HOLD.is_set(): time.sleep(.005); continue
        x=JOBS[j]; x['status']='IN_PROGRESS'; a=x['args']; V=f'{D}/vol/{MOUNT[0]}'; p=f"{V}/jobs/{a['job']}.json"; os.makedirs(V+'/jobs',exist_ok=True); os.makedirs(V+'/results',exist_ok=True)
        try: L=json.load(open(p))
        except OSError: L=dict(done=[],bad=[],spent=0.)
        def keep(): open(p+'.part','w').write(json.dumps(L)); os.replace(p+'.part',p)
        for f in a['files']:
            if L.get('end') or x['status']!='IN_PROGRESS': break
            if L['spent']>=a['cap']: L['end']='cap'; keep(); break
            assert os.path.exists(f'{V}/{f}'),'a part was started before it was sent'
            time.sleep(.01); L['spent']+=.1; gzip.open(f'{V}/results/{F.key(f)}.json.gz','wt').write(json.dumps(dict(file=f))); L['done'].append(dict(file=f,pages=1,poses=1,seconds=1)); keep()
        if x['status']=='IN_PROGRESS':
            if a['last'] and not L.get('end'): L['end']='done'; keep()
            x['status']='COMPLETED'
def ask(m,u,b=None,t=60):
    if NET['off']: raise ConnectionError('no network')
    if m=='PATCH':
        if 'mounts' in b: MOUNT[:]=[v['volumeId'] for v in b['mounts']['network']]
        return
    if '/network-volumes/' in u:
        q=f"{D}/vol/{u.split('/')[-1]}"
        if not os.path.isdir(q): raise P.Gone(u)
        if m=='DELETE':
            if NET['stuck']: raise OSError('409')
            assert not MOUNT; shutil.rmtree(q)
        return {}
    if m=='POST' and u.endswith('/network-volumes'): os.makedirs(f"{D}/vol/{b['name']}"); return dict(id=b['name'])
    if u.endswith('/run'): i=f'j{len(JOBS)}'; JOBS[i]=dict(status='IN_QUEUE',**b['input'],policy=b['policy']); return dict(id=i)
    i=u.split('/')[-1]
    if '/cancel/' in u: JOBS[i]['status']='CANCELLED'; return
    if '/status/' in u: return JOBS[i]
    raise AssertionError(u)
JOBS,MOUNT,LOG,NET,HOLD={},[],[],dict(off=False,stuck=False),threading.Event()
P.ask,P.Vol,P.endpoint=ask,Vol,lambda:'ep'; P.stock=lambda:{'L40S':dict(hour=1.89,memory=48,pool='x',ids=(),other=[],where={'A':'LOW','B':'HIGH'})}; P.aim=lambda ep,c,s,dc,v,t:MOUNT.append(v)
feed,go=X.Parts.feed,X.go; X.Parts.feed=lambda s:feed(s,.01); X.go=lambda j,r:go(j,r,.01); tidy=X.tidy; X.tidy=lambda j,v=None:tidy(j,v,nap=.01,tries=3); threading.Thread(target=worker,daemon=True).start()
os.makedirs(D+'/library/s'); L=[f'library/s/{i}.cbz' for i in range(12)]; [open(f'{D}/{f}','wb').write(b'x'*1000) for f in L]
def case(name,during=None,cap=9,part=3000,home=None,**k):
    JOBS.clear(); MOUNT.clear(); LOG.clear(); Vol.most=0; shutil.rmtree(D+'/cloud',ignore_errors=True); o=io.StringIO(); during and threading.Thread(target=during,daemon=True).start()
    with contextlib.redirect_stdout(o): X.start(L,D,cap,'L40S',part=part)
    j=json.load(open(F.JOB)); S=[json.loads(l[1:]) for l in o.getvalue().splitlines() if l.startswith('@{')]; H=sum(X.good(f) for f in L); print(f'{name}: {H} home, {len(JOBS)} jobs, over={j.get("over")}, storage={j["volume"]}'); assert all(os.path.getsize(f'{D}/{f}')==1000 for f in L),'originals were touched'; return j,S,H
def soon(ok,t=5):
    e=time.time()+t
    while not ok() and time.time()<e: time.sleep(.002)
j,S,H=case('all in four parts'); assert H==12 and len(JOBS)==4 and j['volume'] is None and j['over']=='done' and j['dc']=='B' and Vol.most<=6000 and not os.listdir(D+'/vol') and S[-1]=={'storage':False}
j,S,H=case('one part',part=1e9); assert H==12 and len(JOBS)==1
j,S,H=case('stops at the limit',cap=.45); assert j['over']=='cap' and 4<=H<=6 and j['volume'] is None and all(x['policy']['executionTimeout']/1000<=.45/(1.89/3600)+601 for x in JOBS.values())
def stop(): HOLD.set(); soon(lambda:JOBS); open(F.STOP,'w').close(); soon(lambda:any(x['status']=='CANCELLED' for x in JOBS.values())); HOLD.clear()
j,S,H=case('stopped while waiting for a card',stop); assert H==0 and j['over']=='stopped' and j['volume'] is None
def wifi(): soon(lambda:any(X.good(f) for f in L)); NET['off']=True; time.sleep(.3); NET['off']=False
j,S,H=case('network gone for a while',wifi); assert H==12 and j['volume'] is None
NET['stuck']=True; j,S,H=case('storage cannot be deleted'); assert H==12 and j['volume'] and S[-1]=={'storage':True}
NET['stuck']=False; X.tidy(json.load(open(F.JOB))); assert json.load(open(F.JOB))['volume'] is None and not os.listdir(D+'/vol'); print('cleaned up later')
b=F.bring; F.bring=lambda v,f:(b(v,f),open(f'{F.DIR}/{F.key(f)}.json.gz','wb').write(b'broken') if f==L[5] and BAD[0] else None); BAD=[True]
def mend(): soon(lambda:sum(X.good(f) for f in L)>=5); time.sleep(.2); assert not any(x[1]==L[5] and not x[2] and JOBS['j1']['status']!='COMPLETED' for x in LOG); BAD[0]=False
j,S,H=case('a broken result is fetched again',mend); assert H==12 and j['volume'] is None
shutil.rmtree(D); print('all good')
