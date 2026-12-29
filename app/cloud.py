"""Scanning on a rented Modal graphics card, from the app. code/cloud_scan.py does the work there; this starts it, follows it, and puts the results in the library.
The scan runs on Modal's side. If the app closes or this Mac stops, it goes on there up to your limit, and back() picks it up at the next start.
Your Modal sign-in stays with Modal's own program (~/.modal.toml). The app never sees it."""
import gzip,base64,shutil; from core import *; import cast
SECOND=.000553+4*.0000131+24*.00000222; ENV='manga-gpu';      # dollars a second for an L40S with 4 cores and 24 GB
DIR=CACHE+'/cloud'; ST=dict(run=None,step='',n=0,total=0,spent=0.,cap=0.,error=None,log=[],done=False,found=0); CK=dict(at=0,ok=None,busy=False); L_=threading.Lock()
def cmd():
    for u in(shutil.which('uv'),os.path.expanduser('~/.local/bin/uv'),'/opt/homebrew/bin/uv','/usr/local/bin/uv'):
        if u and os.path.exists(u): return [u,'run','--no-sync','--with','modal','modal']
def check(force=False):
    """is Modal set up on this Mac? Asked in the background, because the first time uv has to fetch Modal's program"""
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
def start(files,cap,again,done,only_send=False):
    """files: chapters to scan. done(volume file) is called after each one is in the library"""
    with L_:
        if ST['run'] and ST['run'].poll() is None: return False
        J=job()
        if not only_send and J and not J.get('over') and time.time()-J['at']<90000: back(done); return False      # one is still going on Modal: follow that one instead of paying for a second
        os.makedirs(DIR,exist_ok=True); p=DIR+'/files.txt'; open(p,'w').write('\n'.join(files)); ST.update(found=0,left=0,files=files,step='start',n=0,total=len(files),spent=0.,cap=cap,error=None,log=[],done=False,file='',kind='send' if only_send else 'scan',sent=0,send=0,mb=0,mbs=0)
        if not CK.get('env'): subprocess.run(cmd()+['environment','create','--restricted',ENV],cwd=ROOT,capture_output=True); CK['env']=True
        for x in('job.json','stop'):
            if os.path.exists(f'{DIR}/{x}') and not only_send: os.remove(f'{DIR}/{x}')
        a=cmd()+['run','--detach','--env',ENV,ROOT+'/code/cloud_scan.py','--files',p,'--cap',str(cap)]+(['--again'] if again else [])
        if only_send: a=cmd()[:-1]+['python',ROOT+'/code/cloud_send.py',p]
        ST['run']=launch(a)
    threading.Thread(target=follow,args=(ST['run'],done),daemon=True).start(); return True
def launch(a): return subprocess.Popen((['caffeinate','-i'] if sys.platform=='darwin' else [])+a,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True,env=dict(os.environ,PYTHONUNBUFFERED='1',MODAL_ENVIRONMENT=ENV))
def job():
    """the scan that is, or was, running on Modal"""
    try: return json.load(open(DIR+'/job.json'))
    except Exception: return None
def back(done):
    """at the start of the app: go on following a scan that is still running on Modal, and fetch finished chapters that never arrived. Costs nothing"""
    J=job(); live=bool(J and not J.get('over'))
    if not cmd() or not os.path.exists(os.path.expanduser('~/.modal.toml')): return
    run=lambda *x:launch(cmd()[:-1]+['python',ROOT+'/code/cloud_follow.py',*x])
    if live: ST.update(files=J['files'],step='back',n=J['pre']+len(J['got']),total=J['total'],spent=0.,cap=J['cap'],error=None,log=[],done=False,file='',kind='scan'); ST['run']=run()
    if waiting(): add(done)
    if live: threading.Thread(target=follow,args=(ST['run'],done),daemon=True).start(); return
    def look():
        c=main(); L=[r[0] for r in c.execute("select v.file from volume v where v.file like '%.cbz' and not exists(select 1 from page p join page_read r on r.page_id=p.id where p.volume_id=v.id)") if not os.path.exists(f'{DIR}/{key(r[0])}.json.gz')]; c.close()
        if not L: return
        os.makedirs(DIR,exist_ok=True); open(DIR+'/want.txt','w').write('\n'.join(L)); P=run(DIR+'/want.txt')
        for l in P.stdout:
            if not l.startswith('@{'): continue
            f=json.loads(l[1:]).get('file')
            try: put(f'{DIR}/{key(f)}.json.gz'); done(f); ST['found']+=1
            except Exception as x: print('cloud import',repr(x),flush=True)      # it stays in the waiting list
        P.wait()
    threading.Thread(target=look,daemon=True).start()
def follow(P,done):
    for l in P.stdout:
        l=l.strip()
        if not l.startswith('@{'):
            if l: ST['log']=(ST['log']+[l])[-60:]
            continue
        d=json.loads(l[1:])
        if d.get('meter'): open(DIR+'/meter.json','w').write(json.dumps(d['meter']))
        ST.update({k:v for k,v in d.items() if k in('step','n','total','spent','error','file','sent','send','mb','mbs','left')})
        if 'stored' in d: stored(d['stored'],d.get('speed'))
        if d.get('step')=='chapter' and d.get('file'):
            try: put(f"{DIR}/{key(d['file'])}.json.gz"); done(d['file'])
            except Exception as x: ST['error']=f"{os.path.basename(d['file'])} came back but couldn't be added: {x}"; print('cloud import',repr(x),flush=True)
    P.wait(); ST['done']=True
    if P.returncode and not ST['error'] and ST['step'] not in('done','sent','stopped','cap'): ST['error']='Modal stopped early. '+next((x for x in reversed(ST['log']) if 'rror' in x or 'limit' in x),'Terminal shows more.')[:220]
def stop():
    """stop the scan on Modal too. Before it has started there, or while only sending, stopping here is enough"""
    import signal; P=ST['run']
    if not(P and P.poll() is None): return
    if ST.get('kind')=='scan' and job(): open(DIR+'/stop','w').close(); ST['step']='stopping'
    else: ST['step']='stopped'; os.killpg(P.pid,signal.SIGINT)
def leave():
    """the app closes. A scan on Modal goes on, up to its limit, and is picked up at the next start"""
    import signal; P=ST['run']
    if P and P.poll() is None: os.killpg(P.pid,signal.SIGTERM)
    return bool(P and ST.get('kind')=='scan' and (job() or {'over':1}).get('over') is None)
def state(): r=ST['run']; return dict({k:v for k,v in ST.items() if k not in('run','log','files')},running=bool(r and r.poll() is None),uv=bool(cmd()),connected=CK['ok'],who=(CK.get('who') or [''])[0],checking=CK['busy'],meter=meter(),waiting=len(waiting()),adding=ADD['n'])
ADD=dict(n=0)
def added():
    try: return json.load(open(DIR+'/added.json'))
    except Exception: return {}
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
        if v in D and v not in H: worked(v,'cloud',o.get('seconds') or 0,(o.get('seconds') or 0)*SECOND)
def waiting():
    """results that came back but are not in the library yet"""
    import glob; I=added(); return [f for f in sorted(glob.glob(DIR+'/*.json.gz')) if I.get(os.path.basename(f))!=os.path.getmtime(f)]
def add(done):
    if ADD['n']: return
    W=waiting(); ADD['n']=len(W); ST['error']=None
    def go():
        for f in W:
            try: put(f); done(json.load(gzip.open(f,'rt'))['file'])
            except Later as x: ST['error']=f'One chapter is waiting: {x}.'
            except Exception as x: ST['error']=f'One result could not be added: {x}.'; print('cloud import',repr(x),flush=True); I=added(); I[os.path.basename(f)]=os.path.getmtime(f); open(DIR+'/added.json','w').write(json.dumps(I))
            ADD['n']-=1
    threading.Thread(target=go,daemon=True).start()
def meter():
    """how well the last cloud scan used the card"""
    try: return json.load(open(DIR+'/meter.json'))
    except Exception: return None
def key(f): import hashlib; return hashlib.sha1(f.encode()).hexdigest()[:16]
class Later(Exception): """nothing is wrong, but this chapter has to wait"""
def put(path):
    """one scanned chapter into the library. Everything or nothing: if it fails half way, the library is as it was. Returns (pages, poses)"""
    import numpy as np; from models import iou; o=json.load(gzip.open(path,'rt')); f=o['file']; pack=lambda k:json.dumps({n:[round(float(v[0]),1),round(float(v[1]),1)] for n,v in zip(JN,k)}); c=main(True); V=c.execute('select id,series_id from volume where file=?',(f,)).fetchone()
    if not V: c.close(); raise ValueError('that chapter is no longer in the library')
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
        c.execute(f"delete from pose where source in('dwpose_l','sdpose','sam3d_body') and figure_id in({F})",(vid,)); c.execute(f'update figure set pose_chance=null where id in({F})',(vid,)); c.execute("delete from page_read where page_id in(select id from page where volume_id=?) and model not like 'copy%'",(vid,))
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
                if v.max()>.9 and k not in used: used.add(k); fid=old[k][0]; c.execute('update figure set pose_chance=?,panel=coalesce(panel,?) where id=?',(q['p'],pn,fid)); c.execute("delete from pose where figure_id=? and source in('dwpose_l','sdpose','sam3d_body')",(fid,))
                else: fid=c.execute('insert into figure(page_id,panel,x0,y0,x1,y1,detector,confidence,pose_chance) values(?,?,?,?,?,?,?,?,?)',(pid,pn,*b,'manga109_m + anime_person',q['c'],q['p'])).lastrowid
                for s,z in(('dwpose_l',q['dw']),('sdpose',q.get('sd'))):
                    if z: c.execute('insert into pose(figure_id,source,joints,joint_conf) values(?,?,?,?)',(fid,s,pack(z),json.dumps([round(x[2],2) for x in z])))
                if q.get('d'): D=q['d']; c.execute('insert into pose(figure_id,source,joints,facing,parts3d) values(?,?,?,?,?)',(fid,'sam3d_body',pack(q['k']),int(round(np.degrees(np.arctan2(D[1][0],D[1][2]))))%360,json.dumps(D))); np_+=1
                if q.get('v'): W.append((fid,sid,None,base64.b64decode(q['v'])))
            c.execute('insert or replace into page_read(page_id,model) values(?,?)',(pid,'cloud 2026-12, SDPose'))
        c.execute('commit')
    except Exception:
        if c.in_transaction: c.execute('rollback')
        raise
    finally: c.close()
    cast.forget(ids); a=app(); a.executemany('delete from pose3d where figure_id=?',ids); a.executemany('insert or replace into who values(?,?,?,?)',W); a.execute('delete from scan where volume_id=?',(vid,)); a.execute("update import set state='done' where volume_id=? and state in('kept','reading','reading3d')",(vid,)); a.commit(); a.close(); worked(vid,'cloud',o.get('seconds') or 0,(o.get('seconds') or 0)*SECOND,True); cast.group(sid); cast.apply(sid); I=added(); I[os.path.basename(path)]=os.path.getmtime(path); open(DIR+'/added.json','w').write(json.dumps(I)); return len(o['pages']),np_
