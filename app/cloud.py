"""Scanning on a rented graphics card at Modal or Runpod, from the app. code/cloud_scan.py (Modal) or code/runpod_scan.py does the work; this starts it, follows it, and puts the results in the library.
The scan runs on the provider's side. If the app closes or this Mac stops, it goes on there up to your limit, and back() picks it up at the next start.
Your sign-ins stay with their own programs (~/.modal.toml, ~/.runpod/config.toml)."""
import gzip,base64,shutil; from core import *; import cast; from machine import worked,finish,card,cardid,me; import machine
EXTRA=4*.0000131+24*.00000222; PRICE={('Modal','L40S'):(.000553+EXTRA,48),('Modal','A10'):(.000275+EXTRA,24),('Modal','L4'):(.000206+EXTRA,24)}; CARD=('Modal','L40S'); SECOND=PRICE[CARD][0]; ENV='manga-gpu'      # dollars a second with 4 cores and 24 GB, and the card's own memory. Another provider or card: add a line
RP={'L40S':(1.89,48),'RTX 6000 Ada':(1.89,48),'L40':(1.89,48),'RTX 5090':(1.89,32),'RTX 4090':(1.34,24),'L4':(.75,24),'RTX A4500':(.58,20)}; PRICE.update({('Runpod',k):(h/3600,g) for k,(h,g) in RP.items()})      # dollars an hour, December 2026, processor and memory included
TESTED={('Modal','L40S'):.6,('Runpod','RTX A4500'):1.6,('Runpod','RTX 4090'):.67}      # seconds a page. Runpod's: 2.66 and 1.11 times an L40S on the same pages (code/runpod_bench.py). These are offered first
MORE={('Modal','A10'):1.3,('Modal','L4'):1.4,('Runpod','L4'):1.36,('Runpod','L40S'):.6,('Runpod','RTX 5090'):2.16}; ALL={**TESTED,**MORE}      # tested too, but slower or more expensive for the same results. Offered under More cards and models
RANK=dict(dwpose=0,sdpose=1,sdpose_l=2); PART=dict(sdpose=1.,sdpose_l=1.65,dwpose=.3); PLAN=30      # joint models, the more exact one higher. PART: how long each takes next to SDPose, until there are scans to learn from. PLAN: dollars of use a month in Modal's free plan, December 2026
BEGIN={'Modal':(60,35),'Runpod':(100,70)}      # seconds before the first page: what you wait, and what you pay
def choice():
    """the provider and card you chose for cloud scans"""
    try: j=json.load(open(DIR+'/choice.json')); k=(j['provider'],j['card']); return k if k in ALL else CARD
    except Exception: return CARD
def choose(p,c):
    if (p,c) not in ALL: return False
    os.makedirs(DIR,exist_ok=True); open(DIR+'/choice.json','w').write(json.dumps(dict(provider=p,card=c))); return True
def second(): return PRICE[choice()][0]
def same(m,k=None):
    """is this machine the card you chose, or card k? An L40S scan at Runpod can also land on its two sisters, at the same price"""
    p,c=k or choice(); return m in {cardid(p,x) for x in ((c,'RTX 6000 Ada','L40') if (p,c)==('Runpod','L40S') else (c,))}
def joints(o):
    """which joint model a result came from. The first cloud scans, until 29 December 2026, all used the larger pictures and didn't say so"""
    return o.get('joints') or ('sdpose_l' if str(o.get('models','')).endswith('+ SDPose') else 'sdpose')
def note(o,t):
    """one result, as a row for the history. The same result gives the same id on every computer"""
    import hashlib; r=ran(o); P=[p for p in o['pages'] if not p.get('bad')]; F=[q for p in P for q in p.get('figs',[])]; j=joints(o); k=(o.get('provider') or CARD[0],o.get('card') or CARD[1]); f=key(o['file']); s=o.get('steps') or {}
    return dict(id=hashlib.sha1(f"{f}|{k}|{j}|{o.get('seconds')}".encode()).hexdigest()[:16],machine=cardid(*k),chapter=f,joints=j,bodies=int(o.get('bodies') is not False),pace='full',pages=len(P),figures=len(F),poses=sum(bool(q.get('d')) for q in F),sec=r['sec'],cost=r['cost'],t_find=s.get('find'),t_joints=s.get('joints'),t_body=s.get('body'),at=time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(t)))
class Left(Exception): """storage at Runpod that still costs money has to go first"""
def ran(o):
    """what a result cost and which card made it: for worked(). A result file may name its provider and card, and the seconds of each step"""
    k=(o.get('provider') or CARD[0],o.get('card') or CARD[1]); p,g=PRICE.get(k,(SECOND,None)); s=o.get('seconds') or 0; T={x:float(v) for x,v in (o.get('steps') or {}).items() if x in('find','joints','who','body')}; return dict(sec=s,cost=s*p,by=card(*k,g,p*3600),new=True,**T)
JRANK="case when r.model like 'cloud%SDPose 768' then 2 when r.model like 'cloud%SDPose%' then 1 else 0 end"      # which joint model read a page, as in RANK
DIR=CACHE+'/cloud'; MAX=dict(Modal=5,Runpod=1)      # scans at once. Modal's free plan has 10 cards, but its storage should not have more than five machines writing to it. Runpod: one endpoint, with one card and one storage
RS=[dict(slot=x,at=0,run=None,step='',n=0,total=0,spent=0.,cap=0.,error=None,log=[],done=False,found=0,files=[],got=[],kind='',provider='Modal',card='L40S',model='') for x in('',*(f'-{i}' for i in range(2,sum(MAX.values())+1)))]      # a place for each scan, with a job and a stop file of its own
CK=dict(at=0,ok=None,busy=False); L_=threading.Lock(); PL=threading.RLock()
def live(r): return bool(r['run'] and not r['done'])      # until its last result is in the library, not only until its program ends
def runs(kind=None): return [r for r in RS if live(r) and (not kind or r['kind']==kind)]
def used(p): return len([r for r in runs('scan') if r['provider']==p])
def inscan(rest=False):
    """chapters that are in a cloud scan now. rest: only those that aren't back yet"""
    return {f for r in runs('scan') for f in r['files'] if not rest or f not in r['got']}
def alone(f):
    """results of several scans can arrive in the same moment. They go into the library one after the other"""
    def g(*a,**k):
        with PL: return f(*a,**k)
    g.__doc__=f.__doc__; return g
def cmd():
    for u in(shutil.which('uv'),os.path.expanduser('~/.local/bin/uv'),'/opt/homebrew/bin/uv','/usr/local/bin/uv'):
        if u and os.path.exists(u): return [u,'run','--no-sync','--with','modal','modal']
def side():
    import sys; ROOT+'/code' in sys.path or sys.path.insert(0,ROOT+'/code'); import runpod_side; return runpod_side
RK=dict(at=0,ok=None,busy=False,cards={},why=None)
def runpod(force=False):
    """is Runpod set up on this Mac, and which cards are free there right now? Asked in the background, at most once a minute"""
    if RK['busy'] or time.time()-RK['at']<60 and not force: return
    RK['busy']=True
    def go():
        try:
            P=side(); k=P.keys(); RK['why']=None if all(k) else 'login' if not k[0] else 's3'
            if k[0]: RK['cards']={n:dict(hour=x['hour'],memory=x['memory'],stock=max(x['where'].values(),key=('LOW','MEDIUM','HIGH').index) if x['where'] else None) for n,x in P.stock().items()}
            RK['ok']=all(k)
        except Exception as e: RK['ok']=False if type(e).__name__=='AuthError' else RK['ok']; RK['why']='login' if type(e).__name__=='AuthError' else 'away'
        finally: RK['at']=time.time(); RK['busy']=False
    threading.Thread(target=go,daemon=True).start()
AC=dict(at=0,busy=False,spend=0,known=set(),modal=None,runpod=None)
def accounts():
    """money left, use and storage at Modal and Runpod. Asked in the background while somebody looks: once a minute, more often during a cloud scan. What can't be reached keeps its last answer"""
    on=bool(runs())
    if not AC['busy'] and time.time()-AC['at']>(20 if on else 60):
        AC['busy']=True; ask=time.time()-AC['spend']>600; days=lambda p:0 if not ask else 2 if p in AC['known'] else 31      # the first time a month back, then only the last days
        def modal():
            if not cmd() or not os.path.exists(os.path.expanduser('~/.modal.toml')): return
            r=subprocess.run(cmd()[:-1]+['python',ROOT+'/code/cloud_status.py'],capture_output=True,text=True,timeout=120,cwd=ROOT,env=dict(os.environ,MODAL_ENVIRONMENT=ENV,MANGA_SPEND=str(days('Modal')))); l=next((l for l in r.stdout.splitlines() if l.startswith('@{')),None)
            if not l: return
            z=json.loads(l[1:]).get('spend'); z is not None and spend('Modal',z); o={**(AC['modal'] or {}),**{k:v for k,v in json.loads(l[1:]).items() if v is not None and k!='spend'}}; m=o.get('money')
            if m: o.update(plan=PLAN,left=max(0,round(PLAN-m['credit'],2)) if m['pay']<=0 else 0)
            AC['modal']=dict(o,at=time.time())
        def runpod_():
            P=side(); o=dict(AC['runpod'] or {})
            if not P.keys()[0]: AC['runpod']=None; return
            def health(): w=P.ask('GET',f'{P.RUN}/{P.endpoint()}/health'); j=w['jobs']; w=w['workers']; return dict(workers=w.get('running',0)+w.get('initializing',0)+w.get('idle',0),waiting=j.get('inQueue',0),jobs=j.get('inProgress',0))
            for k,f in dict(left=lambda:P.ask('GET',P.API+'/billing/balance')['balanceAmount'],hour=lambda:P.ask('GET',P.API+'/account/limits')['spendRate']['current'],used=lambda:P.ask('GET',P.API+'/billing?lastN=1&bucketSize=month')['metadata']['totals']['totalAmount'],storage=lambda:[dict(name=v['name'],gb=v['size'],mine=v['name'].startswith('manga-')) for v in P.ask('GET',P.API+'/network-volumes?limit=100')['networkVolumes']],health=health).items():
                try: o[k]=f()
                except Exception as e: print('runpod status',k,type(e).__name__,flush=True)
            AC['runpod']=dict(o,at=time.time()) if o else None
            if ask: spend('Runpod',[(x['startTime'][:13],x['totalAmount']) for x in P.ask('GET',f"{P.API}/billing?lastN={48 if days('Runpod')==2 else 8760}&bucketSize=hour")['records'] if x['totalAmount']])
        def safe(f):
            try: f()
            except Exception as e: print('account status',type(e).__name__,flush=True)
        def go():
            T=[threading.Thread(target=safe,args=(f,),daemon=True) for f in(modal,runpod_)]; [t.start() for t in T]; [t.join() for t in T]; AC['at']=time.time(); AC['spend']=time.time() if ask else AC['spend']; AC['busy']=False
        threading.Thread(target=go,daemon=True).start()
    now=time.time(); return dict(busy=AC['busy'],modal=AC['modal'] and dict(AC['modal'],ago=round(now-AC['modal']['at'])),runpod=AC['runpod'] and dict(AC['runpod'],ago=round(now-AC['runpod']['at'])),cards=RK['cards'])
def spend(p,R):
    """what an account used in each hour (UTC), as its own bill says. Kept here, because Modal only looks a month back"""
    a=app(); a.executemany('insert or replace into spend(provider,hour,cost) values(?,?,?)',[(p,h,c) for h,c in R]); a.commit(); a.close(); AC['known'].add(p)
def spending():
    accounts(); a=app(); R=[tuple(r) for r in a.execute('select provider,hour,cost from spend where cost>0 order by hour')]; a.close(); return dict(rows=R,busy=AC['busy'])
def rcmd(*a): return cmd()[:-3]+['--with','boto3','python',ROOT+'/code/runpod_scan.py',*a]
def left():
    """is there Runpod storage from a scan that is over?"""
    return next((r for r in RS if (J:=job(r)) and J.get('provider')=='Runpod' and J.get('over') and not J.get('clean')),None)
def tidy():
    """delete that storage. Results that are still there are brought back first"""
    with L_:
        r=left()
        if not r or live(r): return False
        r.update(run=None,at=time.time(),step='clean',error=None,log=[],done=False,kind='clean',provider='Runpod',n=0,total=0,files=[],got=[]); r['run']=launch(rcmd('clean'),r)
    threading.Thread(target=follow,args=(r,lambda f:None),daemon=True).start(); return True
def check(force=False):
    """is Modal set up on this Mac? Asked in the background, because the first time uv has to fetch Modal's program"""
    runpod(force)
    if CK['busy'] or not cmd() or (CK['ok'] is not None and not force): return
    CK['busy']=True
    def go():
        try: r=subprocess.run(cmd()+['environment','list','--json'],capture_output=True,text=True,timeout=120,cwd=ROOT); CK['ok']=r.returncode==0; CK['env']=ENV in r.stdout; CK['who']=subprocess.run(cmd()+['profile','current'],capture_output=True,text=True,timeout=60,cwd=ROOT).stdout.strip().splitlines()[-1:] if CK['ok'] else []
        except Exception: CK['ok']=False
        finally: CK['busy']=False
    threading.Thread(target=go,daemon=True).start()
def connect():
    """opens Modal's own sign-in page in the browser"""
    if not cmd(): return False
    def go(): CK['busy']=True; subprocess.run(cmd()+['setup'],cwd=ROOT,stdin=subprocess.DEVNULL); CK['busy']=False; check(True)
    threading.Thread(target=go,daemon=True).start(); return True
def start(files,cap,again,done,only_send=False,bodies=True,model='sdpose'):
    """files: chapters to scan. bodies=False: only joints there, this computer fits the 3D bodies afterwards. done(volume file) is called after each one is in the library"""
    with L_:
        if only_send and runs(): return False
        if runs('send'): raise Left('Your library is being sent. Start the scan when that is done.')
        if not only_send and resume(done): files=[f for f in files if f not in inscan()]      # one was still going: follow it instead of paying for its chapters again
        who,kard=('Modal','L40S') if only_send else choice()
        if not only_send:
            files=[f for f in files if f not in inscan()]
            if not files: raise Left('These chapters are being scanned already.')
            if who=='Runpod' and left(): raise Left('Storage of the last Runpod scan is still there and costs money. Delete it first.')
            if used(who)>=MAX[who]: raise Left(f"{who} already runs {MAX[who]} scan{'s' if MAX[who]>1 else ''}, the most the app does there at once. Start this one when one is done"+(', or choose Modal.' if who=='Runpod' else '.'))
        l=left(); r=min((r for r in RS if not live(r) and r is not l),key=lambda r:r['at']); z=r['slot']; os.makedirs(DIR,exist_ok=True); p=f'{DIR}/files{z}.txt'; open(p,'w').write('\n'.join(files)); r.update(run=None,at=time.time(),got=[],found=0,left=0,files=files,step='start',n=0,total=len(files),spent=0.,cap=cap,error=None,log=[],done=False,file='',kind='send' if only_send else 'scan',joints=not bodies,model=model,sent=0,send=0,mb=0,mbs=0,provider=who,card=kard,part=0,parts=0,storage=False,queued=False)
        if who=='Modal' and not CK.get('env'): subprocess.run(cmd()+['environment','create','--restricted',ENV],cwd=ROOT,capture_output=True); CK['env']=True
        for x in(f'job{z}.json',f'stop{z}'):
            if os.path.exists(f'{DIR}/{x}') and not only_send: os.remove(f'{DIR}/{x}')
        a=cmd()+['run','--detach','--env',ENV,ROOT+'/code/cloud_scan.py::main','--files',p,'--cap',str(cap)]+(['--again'] if again else [])+([] if bodies else ['--joints'])+['--model',model]
        if only_send: a=cmd()[:-1]+['python',ROOT+'/code/cloud_send.py',p]
        if who=='Runpod': a=rcmd('start',p,'--cap',str(cap),'--card',kard,'--model',model,*(['--again'] if again else []),*([] if bodies else ['--joints']))
        r['run']=launch(a,r,kard)
    threading.Thread(target=follow,args=(r,done),daemon=True).start(); return True
def launch(a,r=None,card=''): return subprocess.Popen((['caffeinate','-i'] if sys.platform=='darwin' else [])+a,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True,env=dict(os.environ,PYTHONUNBUFFERED='1',MODAL_ENVIRONMENT=ENV,MANGA_CARD=card,MANGA_ME=me()['id'],MANGA_SLOT=r['slot'] if r else ''))
def job(r):
    """the scan that is, or was, running in this place"""
    try: return json.load(open(f"{DIR}/job{r['slot']}.json"))
    except Exception: return None
def resume(done):
    """follow scans that still run at Modal or Runpod, but not here. Returns how many"""
    n=0
    for r in RS:
        J=job(r); rp=bool(J and J.get('provider')=='Runpod')
        if live(r) or not J or J.get('over') or not(rp or time.time()-J['at']<90000 and os.path.exists(os.path.expanduser('~/.modal.toml'))): continue
        n+=1; r.update(run=None,at=time.time(),got=list(J['got']),files=J['files'],step='back',n=J['pre']+len(J['got']),total=J['total'],spent=0.,cap=J['cap'],error=None,log=[],done=False,file='',kind='scan',model=J.get('model') or J.get('joints') or '',provider=J.get('provider','Modal'),card=J.get('card','L40S'),part=0,parts=len(J.get('parts',[]))); r['run']=launch(rcmd('follow') if rp else cmd()[:-1]+['python',ROOT+'/code/cloud_follow.py'],r); threading.Thread(target=follow,args=(r,done),daemon=True).start()
    return n
def back(done):
    """at the start of the app: go on following a scan that is still running, and fetch finished chapters that never arrived. Costs nothing"""
    if not cmd(): return
    if left(): tidy()
    if waiting(): add(done)
    with L_: resume(done)
    SHARE and SHARE.is_alive() or keep_sharing(done)
SHARE=None
def keep_sharing(done): global SHARE; SHARE=threading.Thread(target=sharing,args=(done,),daemon=True); SHARE.start()      # back() is also called later, when a scan is still going
SH=dict(at=0,busy=False,lost=0); PG={}
def arrived(clear=False):
    """what came from your other computers, or from scans that ended while the app was closed, until you have seen it"""
    p=DIR+'/arrived.json'
    if clear and os.path.exists(p): os.remove(p)
    try: return json.load(open(p))
    except Exception: return dict(n=0,poses=0,series=[])
@alone
def came(f,poses):
    A=arrived(); t=f.split('/')[1]; A['n']+=1; A['poses']+=poses; t in A['series'] or A['series'].append(t); open(DIR+'/arrived.json.part','w').write(json.dumps(A)); os.replace(DIR+'/arrived.json.part',DIR+'/arrived.json')
def isread(f):
    c=main(); r=c.execute("select 1 from volume v join page p on p.volume_id=v.id join page_read r on r.page_id=p.id where v.file=? and r.model not like 'copy%' limit 1",(f,)).fetchone(); c.close(); return bool(r)
def improves(f,o):
    """is this result better than what the library has: more exact joints, or 3D bodies where there are none?"""
    c=main(); j,d=c.execute(f"select min({JRANK}),exists(select 1 from pose q join figure g on g.id=q.figure_id join page h on h.id=g.page_id where h.volume_id=v.id and q.source='sam3d_body') from volume v join page p on p.volume_id=v.id join page_read r on r.page_id=p.id where v.file=? and r.model not like 'copy%'",(f,)).fetchone(); c.close(); r=RANK.get(joints(o),1); return r>=(j or 0) and (r>(j or 0) or o.get('bodies') is not False and not d)
@alone
def skip(p): I=added(); I[os.path.basename(p)]=os.path.getmtime(p); open(DIR+'/added.json','w').write(json.dumps(I))
def take(f,done):
    """one result that came in. A chapter that was read here before keeps what it has, unless the new result is better"""
    p=f'{DIR}/{key(f)}.json.gz'; had=isread(f); o=json.load(gzip.open(p,'rt')) if had else {}
    if had and not o.get('refit') and not improves(f,o): return skip(p)
    n=put(p); had or (done(f),came(f,n[1]))
def shas(f,all=False):
    """the fingerprint of the first page, or of every page. The first one is remembered"""
    import hashlib,zipfile; N=names(f); g=lambda z,m:hashlib.sha256(z.read(m)).hexdigest(); q=os.path.join(ROOT,f); k=(f,os.path.getmtime(q))
    if not all and k in PG: return PG[k]
    with zipfile.ZipFile(q) as z:
        if all: return [g(z,m) for m in N]
        PG[k]=g(z,N[0]) if N else None; return PG[k]
def match(L,done):
    """results of chapters that have another name here, or that came before the chapter did. The pages must be the very same pictures. Returns how many belong to nothing here"""
    import glob; q=DIR+'/placed.json'; lost=0; T=None
    try: Z=json.load(open(q))
    except Exception: Z={}
    for p in sorted(glob.glob(DIR+'/shared/*.json.gz')):
        k=os.path.basename(p); m=os.path.getmtime(p)
        if Z.get(k)==m: continue
        try:
            o=json.load(gzip.open(p,'rt')); P=o['pages']
            if T is None:
                T={}
                for f in L:
                    try: T.setdefault(len(names(f)),[]).append(f)
                    except Exception: pass
            f=next((f for f in T.get(len(P),[]) if P and (P[0].get('bad') or shas(f)==P[0]['sha']) and all(x.get('bad') or x['sha']==h for x,h in zip(P,shas(f,True)))),None)
            if not f: lost+=1; continue
            if not isread(f):
                for x,n in zip(P,names(f)): x['name']=n
                o.update(file=f,via=k); t=f'{DIR}/{key(f)}.json.gz'
                with gzip.open(t+'.part','wt') as g: g.write(json.dumps(o,separators=(',',':')))
                os.replace(t+'.part',t); take(f,done)
            Z[k]=m; open(q+'.part','w').write(json.dumps(Z)); os.replace(q+'.part',q)
        except Later: lost+=1
        except Exception as x: lost+=1; print('share',k,repr(x),flush=True)
    return lost
def stats(take=False):
    """how long scans took, for your other computers, and what they noted"""
    import glob; os.makedirs(DIR+'/stats',exist_ok=True); p=f"{DIR}/stats/{me()['id']}.json"
    if not take: a=app(); C={r[0] for r in a.execute("select id from machine where place='cloud'")}; a.close(); open(p+'.part','w').write(json.dumps(machine.pack(C),separators=(',',':'))); os.replace(p+'.part',p); return
    for q in glob.glob(DIR+'/stats/*.json'):
        try: q!=p and machine.merge(json.load(open(q)))
        except Exception as x: print('stats',repr(x),flush=True)
def share(done):
    """results travel between your computers through your own Modal storage, see code/cloud_share.py. Costs no card time"""
    if SH['busy'] or not cmd() or not os.path.exists(os.path.expanduser('~/.modal.toml')): return
    SH['busy']=True
    try:
        c=main(); L=[r[0] for r in c.execute("select file from volume where file like '%.cbz'")]; c.close(); L=[f for f in L if os.path.exists(os.path.join(ROOT,f))]; os.makedirs(DIR,exist_ok=True); open(DIR+'/want.txt','w').write('\n'.join(L)); stats(); P=launch(cmd()[:-1]+['python',ROOT+'/code/cloud_share.py',DIR+'/want.txt'])
        for l in P.stdout:
            if not l.startswith('@{'): l.startswith('share') and print(l.strip(),flush=True); continue
            f=json.loads(l[1:]).get('file')
            try: f and take(f,done)
            except Exception as x: print('cloud import',repr(x),flush=True)      # it stays in the waiting list
        P.wait(); stats(True); SH['lost']=match(L,done)
    except Exception as x: print('share',repr(x),flush=True)
    finally: SH['busy']=False; SH['at']=time.time()
def sharing(done,every=600):
    """looks at the start, every ten minutes, and right after a scan. Never during one: that brings its own results"""
    was=False
    while True:
        on=bool(runs())
        if not on and (was or time.time()-SH['at']>every): share(done)
        was=on; time.sleep(5)
def follow(r,done):
    try: follow_(r,done)
    except Exception as x: print('cloud',repr(x),flush=True)
    finally: r['done']=True; r['queued']=False
def follow_(r,done):
    P=r['run']
    for l in P.stdout:
        l=l.strip()
        if not l.startswith('@{'):
            if l: r['log']=(r['log']+[l])[-60:]
            continue
        d=json.loads(l[1:])
        if d.get('meter'): open(DIR+'/meter.json','w').write(json.dumps(d['meter']))
        r.update({k:v for k,v in d.items() if k in('step','n','total','spent','error','file','sent','send','mb','mbs','left','part','parts','storage','nocard','where','queued')})
        if d.get('step')=='found' and d.get('file') and r.get('kind') in('scan','clean'):
            try: put(f"{DIR}/{key(d['file'])}.json.gz"); done(d['file'])
            except Exception as x: print('cloud import',repr(x),flush=True)      # it stays in the waiting list
        if 'stored' in d and r.get('provider','Modal')=='Modal': stored(d['stored'],d.get('speed'))
        if d.get('step')=='chapter' and d.get('file'):
            r.setdefault('got',[]).append(d['file'])
            try: put(f"{DIR}/{key(d['file'])}.json.gz"); done(d['file'])
            except Exception as x: r['error']=f"{os.path.basename(d['file'])} came back but couldn't be added: {x}"; print('cloud import',repr(x),flush=True)
    P.wait()
    if r.get('kind')=='clean' and left() is r and not r['error']: r['error']='It could not be deleted yet. Try again in a few minutes, or delete it on Runpod’s own Storage page.'
    if P.returncode and not r['error'] and r['step'] not in('done','sent','stopped','cap','clean'): r['error']=r.get('provider','Modal')+' stopped early. '+next((x for x in reversed(r['log']) if 'rror' in x or 'limit' in x),'Terminal shows more.')[:220]
def stop(slot=''):
    """stop the scan there too. Before it has started there, or while only sending, stopping here is enough"""
    import signal; r=next((r for r in RS if r['slot']==slot),None)
    if not r or not live(r): return
    if r['kind']=='scan' and job(r): open(f'{DIR}/stop{slot}','w').close(); r['step']='stopping'
    else: r['step']='stopped'; end(r,signal.SIGINT)
def end(r,s):
    try: os.killpg(r['run'].pid,s)
    except OSError: pass      # it just ended by itself
def leave():
    """the app closes. Cloud scans go on, up to their limits, and are picked up at the next start"""
    import signal; O=[]
    for r in runs():
        end(r,signal.SIGTERM)
        if r['kind']=='scan' and (job(r) or {'over':1}).get('over') is None: O.append(r['provider'])
    return ' and '.join(sorted(set(O)))
def state():
    w=choice(); l=left(); return dict(running=bool(runs()),runs=[dict({k:v for k,v in r.items() if k not in('run','log','files','got')},running=live(r)) for r in sorted(RS,key=lambda r:-r['at']) if r['at']],room={p:[used(p),n] for p,n in MAX.items()},error=ADD['error'],uv=bool(cmd()),connected=CK['ok'],who=(CK.get('who') or [''])[0],checking=CK['busy'],meter=meter(),waiting=len(waiting()),adding=ADD['n'],chosen=dict(provider=w[0],card=w[1]),left=bool(l and not live(l)),arrived=arrived(),lost=SH['lost'],runpod=dict(ok=RK['ok'],why=RK['why'],checking=RK['busy'],cards=RK['cards']))
ADD=dict(n=0,error=None)
def added():
    try: return json.load(open(DIR+'/added.json'))
    except Exception: return {}
@alone
def stored(new=None,speed=None):
    """which chapters have a copy on Modal, and how fast sending went"""
    try: J=json.load(open(DIR+'/stored.json'))
    except Exception: J=dict(files={},speed=None)
    if new or speed: J['files'].update(new or {}); J['speed']=speed or J['speed']; os.makedirs(DIR,exist_ok=True); json.dump(J,open(DIR+'/stored.json.part','w')); os.replace(DIR+'/stored.json.part',DIR+'/stored.json')
    return J
def backfill():
    """chapters brought back before the app kept count"""
    import glob; a=app(); H={r[0] for r in a.execute('select volume_id from work')}; a.close(); c=main(); V={r[1]:r[0] for r in c.execute("select id,file from volume")}; D={r[0] for r in c.execute("select distinct p.volume_id from page_read r join page p on p.id=r.page_id where r.model like 'cloud%'")}; c.close()
    for f in glob.glob(DIR+'/*.json.gz'):
        try: o=json.load(gzip.open(f,'rt'))
        except Exception: continue
        v=V.get(o['file'])
        if v in D and v not in H: worked(v,'cloud',**ran(o))
def recall():
    """once: the history from results and notes that were here before it existed, and the right name for the joint model of the first cloud scans"""
    import glob; a=app(); k=a.execute("select 1 from kv where k='history'").fetchone(); W=[r[0] for r in a.execute("select volume_id from work where place='mac'")]; a.close()
    if k: return
    R=[]; O=[]
    for f in glob.glob(DIR+'/*.json.gz')+glob.glob(DIR+'/shared/*.json.gz'):
        try: o=json.load(gzip.open(f,'rt')); o.get('seconds') and R.append(note(o,os.path.getmtime(f))); joints(o)=='sdpose_l' and not o.get('joints') and '/shared/' not in f and O.append(o['file'])
        except Exception as x: print('history',os.path.basename(f),repr(x),flush=True)
    for m in {r['machine'] for r in R}: q=next((k for k in PRICE if cardid(*k)==m),None); q and card(*q,PRICE[q][1],PRICE[q][0]*3600)
    machine.log(R,None); W and machine.mine(W); c=main(True)
    for f in O: c.execute("update page_read set model='cloud 2026-12, SDPose 768' where model='cloud 2026-12, SDPose' and page_id in(select p.id from page p join volume v on v.id=p.volume_id where v.file=?)",(f,))
    c.commit(); c.close(); a=app(); a.execute("insert or replace into kv values('history',1)"); a.commit(); a.close()
def waiting():
    """results that came back but are not in the library yet"""
    import glob; I=added(); return [f for f in sorted(glob.glob(DIR+'/*.json.gz')) if I.get(os.path.basename(f))!=os.path.getmtime(f)]
def add(done):
    if ADD['n']: return
    W=waiting(); ADD['n']=len(W); ADD['error']=None
    def go():
        for f in W:
            try: put(f); done(json.load(gzip.open(f,'rt'))['file'])
            except Later as x: ADD['error']=f'One chapter is waiting: {x}.'
            except Exception as x: ADD['error']=f'One result could not be added: {x}.'; print('cloud import',repr(x),flush=True); I=added(); I[os.path.basename(f)]=os.path.getmtime(f); open(DIR+'/added.json','w').write(json.dumps(I))
            ADD['n']-=1
    threading.Thread(target=go,daemon=True).start()
def meter():
    """how well the last cloud scan used the card"""
    try: return json.load(open(DIR+'/meter.json'))
    except Exception: return None
def key(f): import hashlib; return hashlib.sha1(f.encode()).hexdigest()[:16]
class Later(Exception): """nothing is wrong, but this chapter has to wait"""
def bodies(o):
    """the same chapter with better 3D bodies (see refit in code/cloud_scan.py). Only the bodies change: figures, joints, names and hearts stay. Also for figures that were set aside"""
    import numpy as np; from models import iou; c=main(True); c.isolation_level=None; a=app(); N=[]; n=0
    try:
        c.execute('begin immediate')
        for p in o['pages']:
            F=c.execute('select id,x0,y0,x1,y1 from figure where page_id=(select id from page where file=?)',(f"{o['file']}::{p['name']}",)).fetchall(); used=set()
            for q in p.get('figs',[]):
                if not q.get('d') or not F: continue
                v=iou(q['b'],[list(x)[1:] for x in F]); k=int(v.argmax()); fid=F[k][0]
                if v[k]<=.9 or k in used: continue
                used.add(k); D=q['d']; new=dict(joints=store.pack_joints(q['k']),facing=int(round(np.degrees(np.arctan2(D[1][0],D[1][2]))))%360,parts3d=store.pack_parts(D)); n+=1
                if not c.execute("update pose set joints=?,facing=?,parts3d=? where figure_id=? and source='sam3d_body'",(*new.values(),fid)).rowcount: N.append((fid,new))
        for fid,new in N:
            r=a.execute("select row from aside where figure_id=? and source='sam3d_body'",(fid,)).fetchone()
            if r: a.execute("update aside set row=? where figure_id=? and source='sam3d_body'",(store.pack_row({**store.row(fid,'sam3d_body',r[0]),**new}),fid))
        c.execute('commit'); a.commit()
    except Exception:
        if c.in_transaction: c.execute('rollback')
        a.rollback(); raise
    finally: c.close(); a.close()
    return len(o['pages']),n
def wait_here(vid):
    """joints only came back: this computer fits the 3D bodies, when its scan settings say so. At the end of the line, and a paused line stays paused"""
    a=app(); a.execute("insert or ignore into scan(volume_id,state,again,at) values(?,'wait',0,?)",(vid,time.time())); a.commit(); a.close()
@alone
def put(path):
    """one scanned chapter into the library. Everything or nothing: if it fails half way, the library is as it was. Returns (pages, poses)"""
    import numpy as np; from models import iou; o=json.load(gzip.open(path,'rt')); f=o['file']; pack=store.pack_joints; c=main(True); V=c.execute('select id,series_id from volume where file=?',(f,)).fetchone()
    if not V: c.close(); raise ValueError('that chapter is no longer in the library')
    if o.get('refit') and c.execute("select 1 from page p join page_read r on r.page_id=p.id where p.volume_id=? and r.model not like 'copy%' limit 1",(V[0],)).fetchone(): c.close(); r=bodies(o); I=added(); I[os.path.basename(path)]=os.path.getmtime(path); open(DIR+'/added.json','w').write(json.dumps(I)); return r
    if set(names(f))!={p['name'] for p in o['pages']}: c.close(); raise ValueError('the chapter file has changed since it was sent. Scan it again')
    import hashlib,zipfile; vid,sid=V[0],V[1]; c.close()
    with zipfile.ZipFile(os.path.join(ROOT,f)) as z:      # every page must be the very same picture that was scanned
        for p in o['pages']:
            if not p.get('bad') and hashlib.sha256(z.read(p['name'])).hexdigest()!=p['sha']: raise ValueError(f"page {p['name']} has changed since it was sent. Scan the chapter again")
    a=app(); busy=a.execute("select 1 from scan where volume_id=? and state<>'wait' union select 1 from import where volume_id=? and state in('reading','reading3d')",(vid,vid)).fetchone(); a.close()
    if busy: raise Later('this Mac is scanning the same chapter right now. Add it when that is finished')
    c=main(True); c.isolation_level=None; W=[]; np_=0
    try:
        c.execute('begin immediate'); F='select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?'; ids=[(x[0],) for x in c.execute(F,(vid,))]      # from here on, all of it is saved or none of it
        half=o.get('bodies') is False; keep="'dwpose_l','sdpose'"+('' if half else ",'sam3d_body'"); c.execute(f"delete from pose where source in({keep}) and figure_id in({F})",(vid,)); c.execute(f'update figure set pose_chance=null where id in({F})',(vid,)); c.execute("delete from page_read where page_id in(select id from page where volume_id=?) and model not like 'copy%'",(vid,))
        for n,p in enumerate(o['pages'],1):
            if p.get('bad'): continue
            ref=f"{f}::{p['name']}"; num=int(re.sub(r'\D','',p['name']) or n); same=c.execute('select id from page where sha256=? and file<>?',(p['sha'],ref)).fetchone(); r=c.execute('select id from page where file=?',(ref,)).fetchone()
            if same:      # the same picture is already in the library in another chapter
                if not r: pid=c.execute('insert into page(volume_id,number,file) values(?,?,?)',(vid,num,ref)).lastrowid
                else: pid=r[0]
                c.execute('insert or replace into page_read(page_id,model) values(?,?)',(pid,f'copy of page {same[0]}')); continue
            if r: pid=r[0]; c.execute('update page set panels=?,sha256=?,w=?,h=? where id=?',(json.dumps(p['panels']),p['sha'],p['w'],p['h'],pid))
            else: pid=c.execute('insert into page(volume_id,number,file,w,h,panels,sha256) values(?,?,?,?,?,?,?)',(vid,num,ref,p['w'],p['h'],json.dumps(p['panels']),p['sha'])).lastrowid
            old=c.execute('select id,x0,y0,x1,y1 from figure where page_id=?',(pid,)).fetchall(); used=set()
            for q in p['figs']:
                b=q['b']; cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; pn=next((i for i,z in enumerate(p['panels']) if z[0]<=cx<=z[2] and z[1]<=cy<=z[3]),None); v=iou(b,[list(x)[1:] for x in old]) if old else np.zeros(1); k=int(v.argmax())
                if v.max()>.9 and k not in used: used.add(k); fid=old[k][0]; c.execute('update figure set pose_chance=?,panel=coalesce(panel,?) where id=?',(q['p'],pn,fid)); c.execute(f"delete from pose where figure_id=? and source in({keep})",(fid,))
                else: fid=c.execute('insert into figure(page_id,panel,x0,y0,x1,y1,detector,confidence,pose_chance) values(?,?,?,?,?,?,?,?,?)',(pid,pn,*b,'manga109_m + anime_person',q['c'],q['p'])).lastrowid
                for s,z in(('dwpose_l',q['dw']),('sdpose',q.get('sd'))):
                    if z: c.execute('insert into pose(figure_id,source,joints,joint_conf) values(?,?,?,?)',(fid,s,pack(z),store.pack_conf([x[2] for x in z])))
                if q.get('d'): D=q['d']; c.execute('insert into pose(figure_id,source,joints,facing,parts3d) values(?,?,?,?,?)',(fid,'sam3d_body',pack(q['k']),int(round(np.degrees(np.arctan2(D[1][0],D[1][2]))))%360,store.pack_parts(D))); np_+=1
                if q.get('v'): W.append((fid,sid,None,store.pack_vec(base64.b64decode(q['v']))))
            c.execute('insert or replace into page_read(page_id,model) values(?,?)',(pid,'cloud 2026-12, '+dict(dwpose='DWPose',sdpose_l='SDPose 768').get(joints(o),'SDPose')))
        if half: c.execute(f"delete from pose where source='sam3d_body' and figure_id in({F} and f.pose_chance is null)",(vid,))      # a body of a figure that was not found again
        c.execute('commit')
    except Exception:
        if c.in_transaction: c.execute('rollback')
        raise
    finally: c.close()
    cast.forget(ids); a=app(); a.executemany('delete from pose3d where figure_id=?',ids); a.executemany('insert or replace into who values(?,?,?,?)',W); a.execute('delete from scan where volume_id=?',(vid,)); a.execute("update import set state='done' where volume_id=? and state in('kept','reading','reading3d')",(vid,)); a.commit(); a.close(); worked(vid,'cloud',**ran(o),part=half or joints(o)!='sdpose'); machine.log([note(o,time.time())] if o.get('seconds') else [],None); finish([vid]); cast.group(sid); cast.apply(sid); half and pace()['cb']!='off' and wait_here(vid); I=added(); I[os.path.basename(path)]=os.path.getmtime(path); open(DIR+'/added.json','w').write(json.dumps(I)); return len(o['pages']),np_
