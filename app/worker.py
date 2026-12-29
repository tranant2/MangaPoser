"""Reads what the app needs read: figures you asked for right now first, then new imports. Started and stopped by the app.
While read_library.py is running in Terminal, 3D readings wait in app.db and move into mangaposer.db once it is finished, so the two never save the same thing twice."""
import gc,tempfile,cast; from core import *; import numpy as np; from machine import STOP,ask,testing,hold as reason,worked,fresh,finish,tool,wake,tables
from models import SAM3D,imread; import final_model as fm
par=os.getppid(); on=[None]; TOOK={}; sam=None; idle=time.time(); last=(None,None); cur=None; bad=set(); CUT=fm.CFG['has_pose']['cutoff']; new=set()
def sort(vid=None):
    """work out who the new figures are, a few at a time, then keep the main characters. True while there is more to do"""
    if other_reader() or not pace()['who']: return False
    R,S=cast.missing(CUT,vid,12)
    if R: t=time.time(); cast.learn(R); took('who',t); new.update(r['sid'] for r in R); return True
    if new: cast.free(); [(cast.group(s),cast.apply(s)) for s in list(new)]; new.clear()
    return False
setup(); cast.tables(); tables()
def took(k,t): TOOK[k]=TOOK.get(k,0)+time.time()-t
def alive(): return os.getppid()==par
def flush():
    a=app(); R=a.execute('select * from pose3d').fetchall()
    if R and not other_reader():
        with main(True) as c: c.executemany("insert or ignore into pose(figure_id,source,joints,facing,parts3d) select ?,'sam3d_body',?,?,? where exists(select 1 from figure where id=?)",[(r['figure_id'],r['joints'],r['facing'],r['parts3d'],r['figure_id']) for r in R])
        c.close(); a.executemany('delete from pose3d where figure_id=?',[(r['figure_id'],) for r in R]); a.commit()
    a.close()
def read(fid):
    global sam,last,cur
    cur=fid
    c=main(); r=c.execute('select p.file,f.x0,f.y0,f.x1,f.y1 from figure f join page p on p.id=f.page_id where f.id=?',(fid,)).fetchone(); have=c.execute("select 1 from pose where figure_id=? and source='sam3d_body'",(fid,)).fetchone(); c.close(); a=app()
    if r and not have and not a.execute('select 1 from pose3d where figure_id=?',(fid,)).fetchone():
        if sam is None: sam=SAM3D()
        if last[0]!=r['file']: last=(r['file'],imread(r['file']))
        t=time.time(); j,D=sam(last[1],[r['x0'],r['y0'],r['x1'],r['y1']]); took('body',t); a.execute('insert or replace into pose3d values(?,?,?,?)',(fid,store.pack_joints(j),int(round(np.degrees(np.arctan2(D[1,0],D[1,2]))))%360,store.pack_parts(D)))
    a.execute('delete from now where figure_id=?',(fid,)); a.commit(); a.close(); flush()
def todo(vid):
    c=main(); R=[r[0] for r in c.execute("select f.id from figure f join page p on p.id=f.page_id where (p.volume_id=? or p.id in(select cast(substr(r.model,14) as int) from page_read r join page c on c.id=r.page_id where c.volume_id=? and r.model like 'copy of page %')) and f.pose_chance>=? and not exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body') order by p.number,f.id",(vid,vid,fm.CFG['has_pose']['cutoff']))]; c.close(); a=app(); S={r[0] for r in a.execute('select figure_id from pose3d')}; a.close(); return [i for i in R if i not in S and i not in bad]
clear=cast.clear
P1=ROOT+'/code/../code/read_library.py'
def figures(file,line):
    """find the figures of one chapter, in a process of its own. When the speed changes, the scan has to wait, or line() says the chapter was taken out of the line,
    it finishes the page it is on, saves it and stops. Returns (worked, all pages are done, what it said)"""
    while f'{P1} --pass 1' in ask('ps','-axo','command='): time.sleep(.5)      # one left over from before a restart is on its last page
    if os.path.exists(STOP): os.remove(STOP)
    halt=False; seen=0
    with tempfile.TemporaryFile('w+') as o,tempfile.TemporaryFile('w+') as e:
        P=subprocess.Popen([sys.executable,P1,'--pass','1','--only',file],stdout=o,stderr=e,stdin=subprocess.DEVNULL,env=dict(os.environ,MANGA_STOP=STOP,MANGA_COVERS='1' if pace()['covers'] else '0'))
        while P.poll() is None:
            time.sleep(.3); p=pace()
            if not halt and time.time()-seen>1: seen=time.time(); halt=turned(p) or bool(hold(p,False)) or not line() or not alive()
            elif not halt: halt=turned(p) or bool(p.get('paused'))
            if halt: open(STOP,'w').close()
        o.seek(0); e.seek(0); T=next((json.loads(l[1:]) for l in o if l.startswith('@{')),{}); [TOOK.__setitem__(k,TOOK.get(k,0)+v) for k,v in T.items()]; err=e.read()[-800:]
    halt and os.path.exists(STOP) and os.remove(STOP); return P.returncode==0,not halt,err
def tryout(tok):
    """'Just try it': reads pictures in a temporary folder and writes the result next to them. Nothing goes into the library"""
    global sam
    from models import FigureFinder,DWPose,COCO13
    import cv2; d=f'{CACHE}/try/{tok}'; o=json.load(open(d+'/out.json'))
    def save(): json.dump(o,open(d+'/out.part','w')); os.replace(d+'/out.part',d+'/out.json')
    det,dw=FigureFinder(),DWPose()
    for p in o['pages']:
        im=cv2.imread(f"{d}/{p['file']}"); B=det(im); fc=[b for k,_,b in B if k=='face']; p.update(w=im.shape[1],h=im.shape[0],read=True,panels=[b for k,_,b in B if k=='frame'],figs=[])
        for k,c,b in B:
            if k=='body' and b[3]-b[1]>=80 and b[2]-b[0]>=40: z=COCO13(dw(im,b)); p['figs'].append(dict(box=b,conf=c,z=np.round(z,2).tolist(),chance=fm.has_pose(fm.pose_features(z,b,fc))))
        save()
        if not os.path.isdir(d): return
    del det,dw; gc.collect(); sam=sam or SAM3D()
    for p in o['pages']:
        im=cv2.imread(f"{d}/{p['file']}")
        for f in p['figs']:
            if f['chance']>=fm.CFG['has_pose']['cutoff']: k,D=sam(im,f['box']); f.update(k=np.round(k,1).tolist(),d=np.round(D,3).tolist()); save()
    o['done']=True; save()
def step():
    global sam
    a=app(); y=a.execute("select id from try where state='wait' order by at limit 1").fetchone(); a.close()
    if y:
        if must_wait(): sam=None; gc.collect(); time.sleep(3); return True
        try: tryout(y[0]); st='done'
        except Exception as e: print('try failed',repr(e),flush=True); st='failed'
        a=app(); a.execute('update try set state=? where id=?',(st,y[0])); a.commit(); a.close(); return True
    a=app(); n=a.execute('select figure_id from now order by at limit 1').fetchone(); j=a.execute("select id,file,volume_id,state from import where state in('reading','reading3d') order by state='reading' desc,id limit 1").fetchone(); s=a.execute("select * from scan order by state<>'wait' desc,at limit 1").fetchone(); a.close()
    if (n or (s and s['state']=='fit') or (not s and j and j['state']=='reading3d')) and must_wait(): sam=None; gc.collect(); time.sleep(3); return True
    if n: read(n[0]); return True
    if s:
        v=on[0]=s['volume_id']; a=app()
        def to(st): a.execute('update scan set state=? where volume_id=?',(st,v)); a.commit()
        q=pace()
        if s['state'] in('wait','find') and not q['find']:      # only the 3D bodies: what was found stays as it is
            if s['again'] and s['state']=='wait':
                with main(True) as c: c.execute("delete from pose where source='sam3d_body' and figure_id in(select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?)",(v,))
                c.close()
            to('fit')
        elif s['state'] in('wait','find'):
            to('find')
            if s['again'] and s['state']=='wait': clear(v)
            fresh(v); c=main(); f=c.execute('select file from volume where id=?',(v,)).fetchone(); c.close(); ok,full,err=figures(f[0],lambda:a.execute('select 1 from scan where volume_id=?',(v,)).fetchone()) if f else (False,False,'chapter is gone')
            if not ok: print(err,flush=True); a.execute('delete from scan where volume_id=?',(v,)); a.commit()
            elif full: to('fit')
        else:
            T=None if sort(v) else todo(v) if q['body'] else []
            if T is None: pass
            elif T: read(T[0])
            else:
                a.execute('delete from scan where volume_id=?',(v,))
                if not(q['find'] and q['who'] and q['body']): a.execute("update work set pace='part' where volume_id=? and place='mac'",(v,))      # not all steps: its time says nothing about a whole scan
                a.commit(); finish([v])
        a.close(); return True
    if not j: return sort()
    on[0]=j['volume_id']
    if j['state']=='reading':
        fresh(on[0]); a=app(); ok,full,err=figures(j['file'],lambda:a.execute('select 1 from import where id=?',(j['id'],)).fetchone())
        if not ok: print(err,flush=True); a.execute("update import set state='failed',note='The scanner stopped on this one. Remove it and add it again.' where id=?",(j['id'],))
        elif full: a.execute("update import set state='reading3d' where id=?",(j['id'],))
        a.commit(); a.close(); return True
    if sort(j['volume_id']): return True
    T=todo(j['volume_id']) if pace()['body'] else []
    if T: read(T[0])
    else: a=app(); a.execute("update import set state='done' where id=?",(j['id'],)); a.commit(); a.close(); finish([j['volume_id']])
    return True
a=app(); new|={r[0] for r in a.execute('select distinct series_id from who')}; a.close()
QUIET=os.environ.get('MANGA_PACE')=='quiet'
if QUIET and sys.platform!='darwin': os.nice(15)
def turned(p): return (p['pace']=='quiet')!=QUIET
def urgent(): a=app(); n=a.execute("select (select count(*) from now)+(select count(*) from try where state='wait')").fetchone()[0]; a.close(); return n
_h=[0,'',None]
def hold(p,ask_first=True):
    """a reason to wait, or ''. Looked at every ten seconds, and at once when a setting changes. A figure you asked for right now is never held back"""
    if ask_first and urgent(): return ''
    if time.time()-_h[0]>10 or _h[2]!=p: _h[:]=[time.time(),reason(p),p]
    return _h[1]
AW=[None]
def awake(on):
    """keep the Mac awake, or let go. caffeinate also ends by itself with this process"""
    if on and not(AW[0] and AW[0].poll() is None) and sys.platform=='darwin' and tool('caffeinate'): AW[0]=subprocess.Popen([tool('caffeinate'),'-i','-w',str(os.getpid())],stdin=subprocess.DEVNULL)
    elif not on and AW[0]: AW[0].terminate(); AW[0].wait(); AW[0]=None
def nap(s,p):
    """sleep, but notice a changed setting right away"""
    end=time.time()+s
    while time.time()<end and pace()==p and alive(): time.sleep(min(.3,s))
held=0; SIGN=CACHE+'/pace_now'
while alive():
    p=pace()
    if turned(p): break      # the app starts it again at the new speed
    a=app(); wk=a.execute("select (select count(*) from scan)+(select count(*) from import where state in('reading','reading3d'))").fetchone()[0]; a.close(); t=testing(); w=t or (hold(p) if wk else '')      # nothing runs next to a test, not even a figure you asked for
    if w:
        with open(SIGN,'w') as f: f.write(w)
        held=held or time.time(); idle=time.time(); awake(wake(w))
        if (t or time.time()-held>60 or tight()) and sam is not None: sam=None; gc.collect()      # give the memory back while waiting
        nap(1 if t else 4,p); continue
    if held: held=0; os.path.exists(SIGN) and os.remove(SIGN)
    awake(True); on[0]=None; t0=time.time(); TOOK.clear()
    try:
        busy=step()
        if QUIET and busy: nap(min(20,.6*(time.time()-t0)),p)      # a rest after every piece of work keeps the heat down
        if on[0]: worked(on[0],'mac',time.time()-t0,**TOOK)
    except sqlite3.OperationalError as e: print('waiting for the database:',e,flush=True); time.sleep(1); busy=True
    except Exception as e:      # one bad figure or a removed file must not stop everything else
        print('skipped one figure:',repr(e),flush=True); last=(None,None); a=app(); a.execute('delete from now where figure_id=?',(cur,)); a.commit(); a.close(); bad.add(cur); busy=True; time.sleep(.2)
    if busy: idle=time.time(); continue
    if time.time()-idle>90 and sam is not None: sam=None; gc.collect()
    if time.time()-idle>120: flush(); break
    time.sleep(1)
if os.path.exists(SIGN): os.remove(SIGN)
