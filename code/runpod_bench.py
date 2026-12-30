"""Compares cards and joint models on Runpod: what 1,000 pages cost, and whether the results are the same as Modal's.
    uv run --no-sync python code/runpod_bench.py pick        chooses the pages, free
    uv run --no-sync python code/runpod_bench.py run         all cards at once, about $1, 15 minutes a card at most
    uv run --no-sync python code/runpod_bench.py short       only the default model on one bundle, about $0.20
The pages come from chapters Modal has scanned before, so there is something to compare with. No storage is needed. Before and after:
    MANGA_BENCH=1 uv run --no-sync --with "runpod>=2.5" rp flash deploy code/runpod_app.py --python-version 3.12 --env bench
    uv run --no-sync --with "runpod>=2.5" rp flash undeploy --app manga-scan --env bench --yes"""
import os,sys,json,gzip,glob,time,base64,io,zipfile,numpy as np; from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import runpod_side as P; from cloud_follow import ROOT,DIR
JOBS=((('sdpose','sdpose_l','dwpose'),600),(('sdpose',),300)); OUT=ROOT+'/results/runpod_bench.json'; RAW=ROOT+'/cache/bench'
def pick(most=6.8e6,pages=35):
    """two bundles of pages, each from several series, small enough to travel in a request"""
    R={}
    for p in sorted(glob.glob(DIR+'/*.json.gz')):
        o=json.load(gzip.open(p,'rt'))
        if o.get('joints','sdpose')=='sdpose' and o.get('bodies',True) and os.path.exists(f"{ROOT}/{o['file']}"): R.setdefault(o['file'].split('/')[1],[]).append(o)
    S=[x for g in zip(*[(v*6)[:6] for v in R.values()]) for x in g]; B=[]
    for b in range(2):
        I=io.BytesIO(); ref={}; z=zipfile.ZipFile(I,'w'); each=max(3,pages//max(1,min(len(R),8)))
        for n,o in enumerate(S[b::2]):
            Z=zipfile.ZipFile(f"{ROOT}/{o['file']}"); Q=[q for q in o['pages'] if not q.get('bad')]; a=len(Q)//3+b*each
            for q in Q[a:a+each]:
                d=Z.read(q['name']); m=f"{len(ref):03}_{os.path.basename(q['name'])}"
                if len(ref)>=pages or I.tell()+len(d)>most: continue
                if any(r['sha']==q['sha'] for r in ref.values()): continue
                z.writestr(m,d); ref[m]=q
        z.close(); B.append((I.getvalue(),ref))
    return B
def near(new,ref):
    """how much two results of the same pages agree"""
    from models import iou; n=m=0; J=[]; A=[]
    for q in new['pages']:
        r=ref[q['name']]; F=[f for f in r['figs'] if 'v' in f]; G=[f for f in q.get('figs',[]) if 'v' in f]; n+=max(len(F),len(G))
        if not F or not G: continue
        for f in F:
            v=iou(f['b'],[g['b'] for g in G]); g=G[int(v.argmax())]
            if v.max()<.9: continue
            m+=1; h=f['b'][3]-f['b'][1]
            if f.get('sd') and g.get('sd'): J+=[np.hypot(a[0]-b[0],a[1]-b[1])/h for a,b in zip(f['sd'],g['sd']) if a[2]>.3]
            if f.get('d') and g.get('d'): a,b=np.array(f['d'],float),np.array(g['d'],float); A+=np.degrees(np.arccos(np.clip((a*b).sum(-1)/(np.linalg.norm(a,axis=-1)*np.linalg.norm(b,axis=-1)+1e-9),-1,1))).ravel().tolist()
    pc=lambda X,p:round(float(np.percentile(X,p)),4) if X else None
    return dict(figures=n,same=round(100*m/max(n,1),1),joints_moved=round(100*float(np.mean(np.array(J)>.05)),2) if J else None,joint_p95=pc(J,95),body_deg_median=pc(A,50),body_deg_p95=pc(A,95))
def fresh(ep):
    """sends the old workers home first. Otherwise one that still has the old code can take the job"""
    P.ask('PATCH',f'{P.API}/serverless/{ep}',dict(workers=dict(min=0,max=0,idleTimeout=5)))
    for _ in range(36):
        if not sum(P.ask('GET',f'{P.RUN}/{ep}/health')['workers'].values()): return
        time.sleep(5)
    print('old workers are still there',ep,flush=True)
def put(ep,args,t):
    """hands in a job. Just after fresh() Runpod can still think that the card is paused, and says no (409) for a moment"""
    for i in range(24):
        try: return P.submit(ep,'bench',args,t,ttl=1800)
        except OSError as e:
            if ' 409' not in str(e) or i==23: raise
            time.sleep(5)
def one(card,s,ep,B):
    """sends the work to one card and waits. Job numbers and answers are kept in cache/bench, so after an interruption nothing is paid for twice"""
    q=f"{RAW}/{card.replace(' ','-')}.json"
    try: o=json.load(open(q))
    except (OSError,ValueError): o=dict(card=card,hour=s['hour'],ep=ep,ids=[],got={})
    def keep(): open(q+'.part','w').write(json.dumps(o)); os.replace(q+'.part',q)
    if not o['ids']: fresh(ep); P.aim(ep,card,s,secs=600)
    for (c,_),(j,t) in list(zip(B,JOBS))[len(o['ids']):]: o['ids'].append(put(ep,dict(rate=s['hour']/3600,cbz=base64.b64encode(c).decode(),joints=list(j)),t)); keep()
    for j in o['ids']:
        while j not in o['got']:
            try: r=P.state(ep,j)
            except OSError: time.sleep(5); continue
            if r is None or r['status'] in P.OVER: o['got'][j]=r or dict(status='gone'); keep()
            else: time.sleep(5)
    print(card,[(r['status'],round(r.get('delayTime',0)/1000),round(r.get('executionTime',0)/1000)) for r in o['got'].values()],flush=True); return o
def report(O,B):
    """what it cost and how close it was: to the L40S on Runpod, and to what Modal found (with the older, larger joint setting)"""
    open_=lambda v:json.loads(gzip.decompress(base64.b64decode(v['result']))); T=[]
    runs=lambda o:[(i,k,v) for i,j in enumerate(o['ids']) if o['got'][j]['status']=='COMPLETED' for k,v in o['got'][j]['output']['runs'].items()]
    L={(i,k):{q['name']:q for q in open_(v)['pages']} for o in O if o['card']=='L40S' for i,k,v in runs(o) if 'error' not in v}
    for o in O:
        rate=o['hour']/3600; R=[o['got'][j] for j in o['ids']]; t=dict(card=o['card'],hour=o['hour'],waited=round(R[0].get('delayTime',0)/1000),paid=round(sum(r.get('executionTime',0) for r in R)/1000*rate,3),errors=[str(r.get('error') or r['status'])[-300:] for r in R if r['status']!='COMPLETED'],models={}); x=next((r['output'] for r in R if r['status']=='COMPLETED'),None)
        if x: t.update(name=x['card'],gb=x['gb'],cores=x['cores'],host=x.get('host'),limit=x.get('limit'),fetched=x['fetched'])
        for i,k,v in runs(o):
            m=t['models'].setdefault(k,[])
            if 'error' in v: m.append(v); continue
            n=open_(v); m.append(dict({a:v[a] for a in('load','pages','poses','seconds','busy','memory','watts','find','joints','eyes','body')},modal=near(n,B[i][1]),l40s=near(n,L[i,k]) if (i,k) in L else None))
        t['per1000']={k:round(1000*sum(v['seconds'] for v in G)/sum(v['pages'] for v in G)*rate,3) for k,m in t['models'].items() if (G:=[v for v in m if 'error' not in v])}; T.append(t); print(json.dumps({k:v for k,v in t.items() if k!='models'}))
        for k,m in t['models'].items():
            for v in m: print('  ',k,json.dumps(v))
    return T
if __name__=='__main__':
    B=pick(); print([(len(r),round(len(c)/1e6,1),sum('v' in f for q in r.values() for f in q['figs'])) for c,r in B],'pages, MB and figures in each bundle')
    print('the reference against itself:',near(dict(pages=[dict(q,name=n) for n,q in B[0][1].items()]),B[0][1]))
    if sys.argv[1:]==['short']: B=B[1:]; JOBS=JOBS[1:]; OUT=OUT.replace('.json','_short.json'); RAW+='-short'
    if sys.argv[1:] in(['run'],['short']):
        S=P.stock(); E={e['name']:e['id'] for e in P.ask('GET',P.API+'/serverless?limit=100')['endpoints']}; os.makedirs(RAW,exist_ok=True); W=[(c,S[c],E['bench-'+c.lower().replace(' ','-')],B) for c in P.CARDS]
        with ThreadPoolExecutor(8) as ex: O=list(ex.map(lambda w:one(*w),W))
        T=report(O,B); json.dump(dict(at=time.strftime('%Y-%m-%d'),pages=[len(r) for _,r in B],cards=T),open(OUT,'w'),indent=1); print('Saved',OUT,'paid about $%.2f'%sum(t['paid'] for t in T))
