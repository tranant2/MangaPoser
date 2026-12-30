"""Manga pose finder, on this Mac. Double-click start.command, or:
    uv run --no-sync --with pypdfium2 python app/server.py
It also answers other devices on your home network, at the address it prints."""
import argparse,glob,mimetypes,random,shutil,socket,signal,webbrowser,urllib.parse as U; from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler; from core import *; import importer as I,tidy,cast,cloud,collect,machine,common
A=argparse.ArgumentParser(); A.add_argument('--port',type=int,default=8765); A.add_argument('--no-open',action='store_true'); A=A.parse_args(); STAGE=CACHE+'/import'; W=None; WL=threading.Lock()
def worker():
    """make sure the reader is running when there is something to read"""
    global W
    with WL:
        if W is None or W.poll() is not None: 
            q=pace()['pace']=='quiet'; e=dict(os.environ,MANGA_PACE='quiet' if q else 'full'); N=os.cpu_count() or 4
            if q: e['MANGA_THREADS']=str(max(1,min(4,N//2)))
            W=subprocess.Popen(([machine.tool('taskpolicy'),'-b'] if q and sys.platform=='darwin' and machine.tool('taskpolicy') else [])+[sys.executable,HERE+'/worker.py'],stdin=subprocess.DEVNULL,env=e)      # quiet: the Mac runs it on its small, cool cores
            W.quiet=q
def setpace(**k):
    """the scan settings. Written in one go, because the reader looks at them all the time"""
    p={**pace(),**k}; f=CACHE+'/pace.json'; t=f+str(threading.get_ident()); json.dump(p,open(t,'w')); os.replace(t,f); return p
def scanall(on):
    """put every chapter that isn't finished in line, or clear the line"""
    if other_reader(): raise No('A scan started in Terminal is still running. Press Ctrl+C there first.')
    a=app()
    if on: a.executemany("insert or ignore into scan(volume_id,state,again,at) values(?,'wait',0,?)",[(c['id'],time.time()+k*1e-4) for k,c in enumerate(c for x in library() for c in x['chapters'] if c['p']<100 and kind(c) in here() and not c['state'])])
    else: unline([r[0] for r in a.execute('select volume_id from scan').fetchall()]); a.execute('delete from scan')
    a.commit(); a.close(); setpace(paused=False); worker() if on else None
def enqueue(V,again=False,rest=None):
    """put the chosen chapters in line, before anything that waited there already. Other chapters in a paused line are never started along with them unasked:
    then nothing changes and the number of those is returned, and rest says what to do with them: 'drop' (only these) or 'after' (these first)"""
    V=list(dict.fromkeys(int(v) for v in V)); S=set(V); a=app(); O=[r[0] for r in a.execute("select volume_id from scan") if r[0] not in S]
    if O and pace().get('paused') and rest not in('drop','after'): a.close(); return len(O)
    if rest=='drop': unline(O); a.executemany('delete from scan where volume_id=?',[(v,) for v in O])
    t=min(time.time(),(a.execute("select min(at) from scan where state='wait'").fetchone()[0] or 1e12)-1)
    a.executemany("insert into scan(volume_id,state,again,at) values(?,'wait',?,?) on conflict(volume_id) do update set at=excluded.at,again=max(again,excluded.again) where state='wait'",[(v,int(again),t+k*1e-5) for k,v in enumerate(V)])
    a.commit(); a.close(); setpace(paused=False); worker(); return 0
def relook():
    """once: pages where nothing was found get another look, now that covers and full-page pictures can be read"""
    if not os.path.exists(ROOT+'/models/anime_person.onnx'): return
    a=app(); k=a.execute("select 1 from kv where k='covers'").fetchone()
    if not k and not other_reader(): c=main(True); c.execute("delete from page_read where model not like 'copy%' and not exists(select 1 from figure f where f.page_id=page_read.page_id and f.pose_chance is not null)"); c.commit(); c.close(); a.execute("insert into kv values('covers',1)"); a.commit()
    a.close()
def register():
    """chapters put straight into library/ by hand show up too"""
    import glob; c=main(True); H={r[0] for r in c.execute('select file from volume')}
    for p in sorted(glob.glob(LIB+'/*/*.cbz'),key=natural):
        f=os.path.relpath(p,ROOT)
        if f in H: continue
        n=f.split(os.sep)[1]; c.execute('insert into series(name,title) select ?,? where not exists(select 1 from series where name=?)',(n,n,n)); m=re.search(r'Ch\. ([\d.]+)(?: \(\d+\))?\.cbz$',f); w=re.search(r'Vol\. ([\d.]+)(?: Ch\. | \(\d+\)\.cbz$|\.cbz$)',os.path.basename(f)); c.execute('insert into volume(series_id,chapter,file,number,title) values((select id from series where name=?),?,?,?,?)',(n,m.group(1) if m else None,f,w.group(1) if w else None,None if m or w else os.path.splitext(os.path.basename(f))[0]))
    c.commit(); c.close()
class No(Exception):
    def __init__(s,m,code=400): s.m=m; s.code=code
def cutoff(): import final_model as fm; return fm.CFG['has_pose']['cutoff']
_t=[0,{}]
def a_line(): a=app(); n=a.execute('select count(*) from scan').fetchone()[0]; a.close(); return n
def status():
    if time.time()-_t[0]>30:
        c=main(); V=c.execute("select file from volume where file like '%.cbz'").fetchall(); c.close(); n=0
        for v in V:
            try: n+=len(names(v['file']))
            except Exception: pass
        _t[:]=[time.time(),dict(pages=n)]
    c=main(); r=c.execute("select (select count(*) from page_read) done,(select count(*) from pose where source='sam3d_body') d3,(select count(*) from figure where pose_chance>=?) want,(select count(*) from figure where pose_chance is not null) figs,(select page_id from page_read where model not like 'copy%' order by at desc,page_id desc limit 1) page,(select figure_id from pose where source='sam3d_body' order by id desc limit 1) fig",(cutoff(),)).fetchone(); c.close(); a=app(); s=a.execute('select count(*) from pose3d').fetchone()[0]; q=a.execute("select count(*) from import where state in('copying','reading','reading3d')").fetchone()[0]+a.execute('select count(*) from now').fetchone()[0]+a.execute('select count(*) from scan').fetchone()[0]; a.close(); return dict(_t[1],read=r['done'],d3=r['d3']+s,want=r['want'],figs=r['figs'],page=r['page'],fig=r['fig'],terminal=other_reader(),wait=must_wait(),steps=steps(),run=run(),cloud=dict(n=sum(r['n'] for r in C_),of=sum(r['total'] for r in C_),runs=len(C_)) if (C_:=cloud.runs('scan')) else None,arrived=cloud.arrived(),paused=bool(pace().get('paused')),line=a_line(),busy=0 if pace().get('paused') else q,searchable=len(IX.ids))
def library():
    c=main(); cut=cutoff(); S=c.execute('select id,coalesce(title,name) title from series order by 2').fetchall(); V=c.execute("select id,series_id,number,chapter,title,file from volume where file like '%.cbz'").fetchall(); R=dict(c.execute('select p.volume_id,count(*) from page p join page_read r on r.page_id=p.id group by 1').fetchall()); W_={r[0]:(r[1],r[2]) for r in c.execute("select p.volume_id,count(*),sum(exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body')) from figure f join page p on p.id=f.page_id where f.pose_chance>=? group by 1",(cut,))}
    for v,w,d in c.execute("select p.volume_id,count(*),sum(exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body')) from page_read r join page p on p.id=r.page_id join figure f on f.page_id=cast(substr(r.model,14) as int) where r.model like 'copy of page %' and f.pose_chance>=? group by 1",(cut,)).fetchall(): a,b=W_.get(v,(0,0)); W_[v]=(a+w,b+d)      # repeated pages count with their original
    BY={r[0]:'cloud' if r[1] else 'mac' for r in c.execute("select p.volume_id,sum(r.model like 'cloud%') from page p join page_read r on r.page_id=p.id group by 1")}; JR=dict(c.execute(f"select p.volume_id,min({cloud.JRANK}) from page p join page_read r on r.page_id=p.id where r.model not like 'copy%' group by 1").fetchall()); c.close()
    a=app(); HI={r[0] for r in a.execute('select series_id from noposes')}; X={r['volume_id']:r['state'] for r in a.execute('select * from scan')}; X.update({r['volume_id']:{'reading':'find','reading3d':'fit'}[r['state']] for r in a.execute("select volume_id,state from import where state in('reading','reading3d')")}); side=[r[0] for r in a.execute('select figure_id from pose3d')]; a.close(); E={}
    if side: c=main(); [E.__setitem__(r[0],E.get(r[0],0)+1) for k in range(0,len(side),500) for r in c.execute(f"select p.volume_id from figure f join page p on p.id=f.page_id where f.id in({','.join(map(str,side[k:k+500]))})")]; c.close()
    out=[]
    for s in S:
        L=[]
        for v in V:
            if v['series_id']!=s['id'] or not os.path.exists(os.path.join(ROOT,v['file'])): continue
            n=len(names(v['file'])); r=R.get(v['id'],0); w,d=W_.get(v['id'],(0,0)); d=min(w,d+E.get(v['id'],0)); L.append(dict(id=v['id'],name=label(v),pages=n,read=r,want=w,d3=d,p=prog(n,r,w,d),state=X.get(v['id']),by=BY.get(v['id']),j=JR.get(v['id'],9 if r else None),k=natural(f"{v['number'] or 0} {v['chapter'] or 0} {v['title'] or ''}")))
        L.sort(key=lambda x:[str(q).zfill(8) for q in x.pop('k')])
        if L: out.append(dict(id=s['id'],title=s['title'],hide=s['id'] in HI,chapters=L))
    return out
def prog(n,r,w,d):
    """0-100. Finding figures is the first 30%, fitting 3D bodies the rest"""
    if not n or not r: return 0
    f=r/n; p=30*f+70*f*(d/w if w else 1); return 100 if r>=n and d>=w else min(99,max(1,round(p)))
def label(v): return ', '.join(x for x in(f"Volume {v['number']}" if v['number'] else '',f"Chapter {v['chapter']}" if v['chapter'] else '') if x) or v['title'] or os.path.splitext(os.path.basename(v['file']))[0]
def volume(vid):
    c=main(); v=c.execute('select v.*,coalesce(s.title,s.name) series from volume v join series s on s.id=v.series_id where v.id=?',(vid,)).fetchone()
    if not v: raise No('That chapter is no longer in the library.',404)
    P={r['file']:(r['id'],r['model']) for r in c.execute('select p.id,p.file,r.model from page p left join page_read r on r.page_id=p.id where p.volume_id=?',(vid,))}; n=dict(c.execute('select p.id,count(f.id) from page p join figure f on f.page_id=p.id where p.volume_id=? and f.pose_chance is not null group by 1',(vid,)).fetchall()); L=[]; a=app(); side={r[0] for r in a.execute('select figure_id from pose3d')}; st=a.execute('select state from scan where volume_id=?',(vid,)).fetchone() or a.execute("select case state when 'reading' then 'find' else 'fit' end state from import where volume_id=? and state in('reading','reading3d')",(vid,)).fetchone(); a.close()
    W_={r[0]:(r[1],r[2]) for r in c.execute("select f.page_id,count(*),sum(exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body')) from figure f join page p on p.id=f.page_id where p.volume_id=? and f.pose_chance>=? group by 1",(vid,cutoff()))}; Z=[r['page_id'] for r in c.execute('select id,page_id from figure where page_id in(select id from page where volume_id=?)',(vid,)) if r['id'] in side]
    def orig(o): w,d=c.execute("select count(*),coalesce(sum(exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body')),0) from figure f where f.page_id=? and f.pose_chance>=?",(o,cutoff())).fetchone(); return prog(1,1,w,d)
    for i,m in enumerate(names(v['file'])): q=P.get(f"{v['file']}::{m}",(None,None)); w,d=W_.get(q[0],(0,0)); L.append(dict(i=i,id=q[0],read=bool(q[1]),copy=bool(q[1] and q[1].startswith('copy')),figs=n.get(q[0],0),p=0 if not q[1] else orig(int(q[1].split()[-1])) if q[1].startswith('copy') else prog(1,1,w,min(w,d+Z.count(q[0])))))
    c.close()
    return dict(id=vid,sid=v['series_id'],series=v['series'],name=label(v),state=st['state'] if st else None,p=100 if L and all(x['p']==100 for x in L) else min(99,round(sum(x['p'] for x in L)/max(1,len(L)))),pages=L)
FQ="select f.*,p.file,p.volume_id,p.number pn,p.w,p.h,ch.name chr,ch.confirmed,coalesce(s.title,s.name) series,v.chapter,v.number vol,v.title vt,v.file vf,z.joints zj,z.joint_conf zc,t.joints tj,t.parts3d tp,t.facing tf from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id join series s on s.id=v.series_id left join character ch on ch.id=f.character_id left join pose z on z.id=(select id from pose y where y.figure_id=f.id and y.source in('sdpose','dwpose_l') order by y.source desc limit 1) left join pose t on t.figure_id=f.id and t.source='sam3d_body' where "
def figs(where,arg):
    import numpy as np; c=main(); R=c.execute(FQ+where,arg).fetchall(); c.close(); a=app(); cut=cutoff(); out=[]
    for r in R:
        b=[r['x0'],r['y0'],r['x1'],r['y1']]; s=a.execute('select * from pose3d where figure_id=?',(r['id'],)).fetchone() if not r['tp'] else None; tp=r['tp'] or (s and s['parts3d']); tj=r['tj'] or (s and s['joints']); rv=a.execute('select ok,what from review where figure_id=?',(r['id'],)).fetchone()
        f=dict(id=r['id'],page=r['page_id'],vid=r['volume_id'],pn=r['pn'],w=r['w'],h=r['h'],box=b,sure=round(100*(r['confidence'] or 0)),chance=None if r['pose_chance'] is None else round(100*abs(r['pose_chance'])),bg=(r['pose_chance'] or 0)<0,skip=r['pose_chance'] is not None and r['pose_chance']<cut and not tp,panel=r['panel'],chr=r['chr'],series=r['series'],chapter=label(dict(number=r['vol'],chapter=r['chapter'],title=r['vt'],file=r['vf'])),fav=r['favorite'],action=r['action'],detector=r['detector'],review=dict(rv) if rv else None,queued=bool(a.execute('select 1 from now where figure_id=?',(r['id'],)).fetchone()))
        z_=r['zj'] and (r['zj'],r['zc'])
        if f['bg'] and not z_:
            x=a.execute("select row,source from aside where figure_id=? and source in('sdpose','dwpose_l') order by source desc limit 1",(r['id'],)).fetchone(); x=x and store.row(r['id'],x[1],x[0]); z_=x and (x['joints'],x['joint_conf'])
        if z_: f['j']=store.joints(z_[0]); f['jc']=store.conf(z_[1])
        w=a.execute('select p.id,p.name,p.series_id sid from who w join person p on p.id=w.person where w.figure_id=?',(r['id'],)).fetchone(); f['person']=dict(w) if w else None; f['chr']=f['chr'] or (w and w['name'])
        if tp:
            f['k']=store.joints(tj); f['d']=store.parts(tp)
            if r['zj']: z=np.c_[f['j'],f['jc']]; f['agree']=agree(z,f['k'],b[3]-b[1]); f['tags']=tags(z,b,np.array(f['d']))
        out.append(f)
    a.close(); return out
def page(pid):
    c=main(); p=c.execute('select p.*,r.model,r.at from page p left join page_read r on r.page_id=p.id where p.id=?',(pid,)).fetchone(); c.close()
    if not p: raise No('That page is no longer in the library.',404)
    if p['model'] and p['model'].startswith('copy of page '): return dict(page(int(p['model'].split()[-1])),copy=True)
    return dict(id=pid,vid=p['volume_id'],n=p['number'],w=p['w'],h=p['h'],read=bool(p['model']),at=p['at'],panels=json.loads(p['panels'] or '[]') if p['model'] else [],figs=[f for f in figs('f.page_id=? order by f.id',(pid,)) if f.get('j')])
def filt(q):
    K=[(k,q[k]) for k in('face','stance','shows','arms') if q.get(k)]; s=q.get('sid'); ch=q.get('chr'); fav=q.get('fav')
    return Keep(**dict(K),sid=s,chr=ch,fav=fav,weak=q.get('weak'))
def add(items,method,scan):
    J=[]
    for x in items:
        e=I.E_.get(str(x.get('id')))
        if not e or e.get('error'): continue
        if not str(x.get('series','')).strip(): raise No('Give every file a series first.')
        J.append((e,I.begin(e,str(x['series']),str(x.get('volume') or ''),str(x.get('chapter') or ''),method)))
    if not J: raise No('Nothing was selected to add. The list may be from before the app restarted. Choose the files again.')
    def go():
        for e,i in J:
            if I.store(e,i,scan) and scan: worker()
            I.E_.pop(e['id'],None)
        for d in{x['stage'] for x in(j[0] for j in J) if x.get('stage')}:
            if not any(e.get('stage')==d for e in I.E_.values()): shutil.rmtree(d,ignore_errors=True)
    threading.Thread(target=go).start(); return [i for _,i in J]
def imports():
    a=app(); R=[dict(r) for r in a.execute("select * from import where method is not 'Collection' order by id desc limit 60")]; S={r[0] for r in a.execute('select figure_id from pose3d')}; a.close(); c=main(); cut=cutoff()
    for r in R:
        v=r['volume_id']; r.pop('sha')
        if v:
            r['read']=c.execute('select count(*) from page p join page_read x on x.page_id=p.id where p.volume_id=?',(v,)).fetchone()[0]; F=c.execute("select f.id,f.pose_chance,(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body') t from figure f join page p on p.id=f.page_id where p.volume_id=? and f.pose_chance is not null",(v,)).fetchall(); r['figs']=len(F); r['want']=sum(f['pose_chance']>=cut for f in F); r['d3']=sum(bool(f['t']) or f['id'] in S for f in F if f['pose_chance']>=cut)
    c.close(); return R
def watchdog():
    """if something is waiting and the scanner is not running, start it"""
    while True:
        try:
            a=app(); n=a.execute("select (select count(*) from import where state in('reading','reading3d'))+(select count(*) from now)+(select count(*) from scan)+(select count(*) from try where state='wait')").fetchone()[0]; a.close()
            if n: worker()
        except Exception as x: print('watchdog',repr(x),flush=True)
        time.sleep(2)
def models():
    """what is running right now and how much memory it uses"""
    try: R=[l.split(None,3) for l in subprocess.run(['ps','-axo','pid=,rss=,pcpu=,command='],capture_output=True,text=True,timeout=5).stdout.splitlines()]
    except Exception: R=[]
    run=[dict(what='3D fitting' if('worker.py' in c[3] or '--pass 2' in c[3]) else 'Finding figures',mb=int(c[1])//1024,cpu=round(float(c[2]))) for c in R if len(c)==4 and 'python' in c[3].lower() and (HERE+'/worker.py' in c[3] or '--pass 1' in c[3] or '--pass 2' in c[3]) and int(c[1])>150000]
    try: ram=round(os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')/2**30)
    except (ValueError,OSError): ram=None
    z={n:round(os.path.getsize(f'{ROOT}/models/{n}')/1e6) for n in('manga_detector_m.onnx','dwpose_l_384.onnx','sam3d_body.data') if os.path.exists(f'{ROOT}/models/{n}')}; return dict(running=run,ram=ram,cores=os.cpu_count(),meter=cloud.meter(),disk=z,free=round(shutil.disk_usage(ROOT).free/1e9))
_sh={}
def shapes(ref,B):
    """panel outlines along the drawn borders, slanted ones too"""
    k=(ref,json.dumps(B))
    if k not in _sh:
        import cv2,numpy as np; from panels import outlines
        if len(_sh)>400: _sh.clear()
        try: im=cv2.imdecode(np.frombuffer(open(ref,'rb').read() if os.path.isabs(ref) else raw(ref),np.uint8),cv2.IMREAD_GRAYSCALE); _sh[k]=[[[round(float(x),1),round(float(y),1)] for x,y in P] for P in outlines(im,B)]
        except Exception as x: print('outline',repr(x),flush=True); _sh[k]=[[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]] for b in B]
    return _sh[k]
def everything(i):
    """all that is stored about one figure, table by table"""
    if i[0]=='t':
        f=tryfig(i); m=re.fullmatch(r't([0-9a-f]{8})_(\d+)_(\d+)',i); g=tryout(m[1])['pages'][int(m[2])]; r=g['figs'][int(m[3])]; return dict(figure={**{k:v for k,v in f.items() if k not in('j','jc','k','d','tags','box')},'x0 y0 x1 y1':f['box']},page=dict(file=g['file'],w=g['w'],h=g['h'],panels=len(g.get('panels',[]))),tags=f.get('tags'),poses=[dict(source='dwpose_l',joints=f['j'],conf=f['jc'])]+([dict(source='sam3d_body',joints=f['k'],parts=f['d'])] if f.get('d') else []))
    import numpy as np; i=int(i); c=main(); a=app(); one=lambda k,q,*v:(lambda r:dict(r) if r else None)(k.execute(q,v).fetchone()); f=one(c,'select * from figure where id=?',i)
    if not f: raise No('Figure not found.',404)
    p=one(c,'select * from page where id=?',f['page_id']); v=one(c,'select * from volume where id=?',p['volume_id']); B=json.loads(p.pop('panels') or '[]'); o=dict(figure=f,page=dict(p,panels=len(B)),read=one(c,'select * from page_read where page_id=?',p['id']),volume=v,series=one(c,'select * from series where id=?',v['series_id']),character=one(c,'select * from character where id=?',f['character_id']) if f['character_id'] else None)
    S=shapes(p['file'],B); k=f['panel']
    if k is not None and 0<=k<len(S): q=np.array(S[k]); e=np.roll(q,-1,0)-q; an=np.abs((np.degrees(np.arctan2(e[:,1],e[:,0]))+45)%90-45); o['panel']=dict(number=k+1,box=[round(x) for x in B[k][:4]],corners=S[k],slant=round(float(an[np.hypot(*e.T)>10].max()),1))
    R=[dict(r) for r in c.execute('select * from pose where figure_id=?',(i,))]+[{**store.row(i,r[1],r[0]),'left out':True} for r in a.execute('select row,source from aside where figure_id=?',(i,))]
    if not any(r['source']=='sam3d_body' for r in R): s_=one(a,'select * from pose3d where figure_id=?',i); s_ and R.append(dict(s_,source='sam3d_body'))
    P=[]
    for r in R:
        d={k:r[k] for k in('source','created','facing','stance','arms','depth','left out') if r.get(k) not in(None,'','{}')}
        if r.get('joints'): d['joints']=store.joints(r['joints'])
        if r.get('joint_conf'): d['conf']=store.conf(r['joint_conf'])
        if r.get('parts3d'): d['parts']=store.parts(r['parts3d'])
        P.append(d)
    g=figs('f.id=?',(i,))[0]; w=one(a,'select p.id,p.name,p.keep,(select count(*) from who x where x.person=p.id) n from who w join person p on p.id=w.person where w.figure_id=?',i); h=one(a,'select vec is not null v from who where figure_id=?',i); o.update(poses=P,tags=g.get('tags'),agree=g.get('agree'),group=w and dict(w,keep={None:'chosen by the app',1:'kept by you',0:'left out by you'}[w['keep']]),look=bool(h),review=one(a,'select * from review where figure_id=?',i),imported=one(a,'select at,method,name,kind,sha,state from import where volume_id=?',v['id']),kept=(f['pose_chance'] or 0)>=0); c.close(); a.close(); return o
def castof(sid):
    """the characters found in a series, most drawn first, each with a typical face"""
    import numpy as np; tot,P=cast.people(sid); a=app(); out=[]
    for p in P[:40]:
        R=a.execute('select figure_id,vec from who where person=? order by figure_id limit 400',(p['id'],)).fetchall(); U=store.vecs([r[1] for r in R]); o=np.argsort(-(U@U.mean(0)))[:12]; c=main(); B={r[0]:r[1] for r in c.execute(f"select id,(x1-x0)*(y1-y0) from figure where id in({','.join(str(R[i][0]) for i in o)})")}; c.close(); L=sorted(B,key=B.get,reverse=True); out.append(dict(p,face=L[0] if L else None,looks=L[:3]))
    n=a.execute('select count(*) from who where series_id=? and person is null',(sid,)).fetchone()[0]; a.close(); left=sid in cast.missing(cutoff(),n=0,sid=sid)[1]; return dict(people=[p for p in out if p['face']],total=tot,others=n,few=tot<cast.SURE,busy=bool(left))
def setcast(d):
    a=app(); p=a.execute('select * from person where id=?',(int(d['id']),)).fetchone()
    if not p: a.close(); raise No('The characters were just regrouped. Try again.',409)
    if 'name' in d: a.execute('update person set name=? where id=?',(str(d['name']).strip()[:60] or None,p['id'])); cast.bump(a)
    if 'keep' in d: a.execute('update person set keep=? where id=?',(int(bool(d['keep'])),p['id']))
    a.commit(); a.close(); back=0
    if 'keep' in d:
        if other_reader(): raise No('Saved. It takes effect when the scan in Terminal is finished.')
        back=cast.apply(p['series_id'])[1]
        if back:      # chapters that were finished get the new figures fitted
            c=main(); V=[r[0] for r in c.execute("select distinct p.volume_id from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id where v.series_id=? and f.pose_chance>=? and not exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body') and exists(select 1 from figure g join page h on h.id=g.page_id join pose q on q.figure_id=g.id and q.source='sam3d_body' where h.volume_id=p.volume_id)",(p['series_id'],cutoff()))]; c.close(); a=app(); a.executemany("insert or ignore into scan(volume_id,state,again,at) values(?,'fit',0,?)",[(v,time.time()) for v in V]); a.commit(); a.close(); V and worker()
    return castof(p['series_id'])
def face(fid):
    f=figs('f.id=?',(fid,))[0]; x0,y0,x1,y1=f['box']; h=y1-y0; j=f.get('j'); s=min(x1-x0,h*.45); cx,cy=(x0+x1)/2,y0+s/2
    if j and f['jc'][0]>.3: s=min(max(1.7*abs(j[1][0]-j[4][0]),h*.24),h*.5); cx,cy=j[0][0],j[0][1]-.08*s
    c=main(); r=c.execute('select file from page where id=?',(f['page'],)).fetchone(); c.close(); from PIL import Image; im=Image.open(io.BytesIO(raw(r[0]))).convert('RGB').crop([int(cx-s/2),int(cy-s/2),int(cx+s/2),int(cy+s/2)]).resize((160,160)); b=io.BytesIO(); im.save(b,'WEBP',quality=84); return b.getvalue()
def sheet(sid):
    """one numbered picture of the characters in a series, to show to an AI (or a friend) who can name them"""
    from PIL import Image,ImageDraw,ImageFont; P=[p for p in castof(sid)['people']][:24]; n=len(P)
    if not n: raise No('No characters found in this series yet.')
    C=min(3,max(1,n)); W,H=540,300; im=Image.new('RGB',(C*W,-(-n//C)*H),'white'); d=ImageDraw.Draw(im); F=ImageFont.load_default(34)      # three looks of each character: one drawing alone is easy to mistake
    c=main()
    for k,p in enumerate(P):
        x,y=k%C*W,k//C*H; d.rectangle([x+2,y+2,x+W-3,y+H-3],outline='#d9d4e3',width=2)
        for m,f in enumerate(p['looks']):
            r=c.execute('select p.file,x0,y0,x1,y1 from figure f join page p on p.id=f.page_id where f.id=?',(f,)).fetchone(); q=Image.open(io.BytesIO(raw(r[0]))).convert('RGB').crop([int(v) for v in r[1:]]); q.thumbnail((156,H-24)); im.paste(q,(x+56+m*160+(156-q.width)//2,y+12))
        d.rectangle([x+8,y+8,x+52,y+46],fill='#6d3bd1'); d.text((x+30,y+27),str(k+1),fill='white',font=F,anchor='mm')
    c.close(); b=io.BytesIO(); im.save(b,'PNG',optimize=True); return b.getvalue()
def nameall(d):
    """'1: Name' lines, numbered as in sheet()"""
    sid=int(d['sid']); P=castof(sid)['people'][:24]; a=app(); n=0
    for k,v in (d.get('names') or {}).items():
        i=int(k)-1; v=str(v).strip()[:60]
        if 0<=i<len(P) and v: a.execute('update person set name=? where id=?',(v,P[i]['id'])); n+=1
    cast.bump(a); a.commit(); a.close(); cast.group(sid); cast.apply(sid); return dict(castof(sid),named=n)      # numbers with the same name become one character
MACPAGE=4.6; PRIOR=100
# tested seconds a page in the cloud and on an M-series Mac. They count as much as 100 pages, so your own scans soon outweigh them. Runpod's cards have their own number in cloud.TESTED
def kind(k):
    """new, part (only the 3D bodies are missing), mac or cloud (finished there)"""
    return (k['by'] or 'mac') if k['p']>=100 else 'part' if k['read']>=k['pages'] else 'new'
def here():
    """what the steps you chose can do on this computer: read new chapters, fit the missing 3D bodies, or both"""
    p=pace(); return ({'new'} if p['find'] else set())|({'part'} if p['body'] else set())
def better(k,p=None):
    """can the cloud still improve this chapter that was read before, with the steps in p, or without p with any? More exact joints, or 3D bodies that are missing. Never with a less exact joint model than it has. j: see cloud.RANK, 9 when all its pages are copies"""
    if kind(k)=='new': return False
    r=cloud.RANK[p['cj']] if p else 2; return r>=k['j'] and (r>k['j'] or k['p']<100 and (not p or p['cb']=='cloud'))
def picked(sids,place,again,vids=None):
    """the chapters a scan would take, of whole series, and of the chapters in vids. again: the series whose finished chapters are wanted too, or True for all. Even then only those that can get better: in the cloud see better(), and this computer never replaces what the cloud did"""
    p=pace(); h=here(); redo=set(sids) if again is True else set(map(int,again or [])); want=lambda s,k:kind(k)=='new' or s in redo and better(k,p) if place=='cloud' else kind(k) in h or s in redo and kind(k)=='mac'; only=set(map(int,vids or [])); busy=cloud.inscan(); c=main(); V=dict(c.execute("select id,file from volume where file like '%.cbz'").fetchall()); c.close()
    return [(k['id'],V[k['id']]) for x in library() for k in x['chapters'] if (k['id'] in only or x['id'] in sids) and (not k['state'] or k['state']=='wait' and place=='mac') and want(x['id'],k) and V.get(k['id']) not in busy]
_pg={}
def prints(f):
    """fingerprints of a chapter's pages, from the index of its file. Fast: no page is opened"""
    import zipfile; p=os.path.join(ROOT,f)
    try:
        t=os.path.getmtime(p)
        if _pg.get(f,(0,))[0]!=t: _pg[f]=(t,{(i.CRC,i.file_size) for i in zipfile.ZipFile(p).infolist() if i.filename.lower().endswith(I.IMG)})
        return _pg[f][1]
    except (OSError,ValueError,zipfile.BadZipFile): return set()
def twice(P):
    """chapters in P=[(id,file)] that would be scanned a second time. pages: at least 8 of 10 pages are the very same files as in another chapter. number: another file of the same series is the same chapter.
    The other one is scanned already, is being scanned, or comes earlier in P"""
    L={k['id']:(k,x) for x in library() for k in x['chapters']}; c=main(); R={r[0]:tuple(r) for r in c.execute('select id,series_id,file,number,chapter from volume')}; c.close(); run=cloud.inscan(); p=pace(); me_=dict(P); K={}; N={}; O=[]
    vol=lambda r:str(r[3] or '') or (re.search(r'\bvol(?:ume)?\.?\s*(\d+(?:\.\d+)?)',os.path.basename(r[2] or ''),re.I) or ['',''])[1]
    def note(v):
        r=R[v]; r[4] and N.setdefault((r[1],r[4]),[]).append(v)
        for x in prints(r[2]): K.setdefault(x,[]).append(v)
    for v,(k,_) in L.items():
        if v in R and v not in me_ and (kind(k)!='new' or k['state'] or R[v][2] in run): note(v)
    for v,_ in P:
        old=kind(L[v][0])!='new'; fine=lambda w:not old or w in me_ or not better(L[w][0],p); r=R[v]; H={}; S_=prints(r[2])
        for x in S_:
            for w in K.get(x,()): H[w]=H.get(w,0)+1
        w=next((w for w in sorted(H,key=H.get,reverse=True) if H[w]>=.8*len(S_) and fine(w)),None); why='pages'
        if w is None: why='number'; w=next((w for w in N.get((r[1],r[4]),()) if fine(w) and (not vol(r) or not vol(R[w]) or vol(r)==vol(R[w]))),None) if r[4] else None
        if w is None: note(v); continue
        O.append(dict(id=v,series=L[v][1]['title'],name=L[v][0]['name'],of=L[w][0]['name'],other=L[w][1]['title'] if L[w][1]['id']!=L[v][1]['id'] else None,why=why,now='run' if R[w][2] in run or L[w][0]['state'] else 'pick' if w in me_ else 'done',pages=L[v][0]['pages']))
    return O
def once(P,d):
    """ask before anything is scanned twice. d['dup']: skip or all, the answer. Returns (chapters, question)"""
    if d.get('dup')=='all': return P,None
    T=twice(P)
    if not T: return P,None
    if d.get('dup')!='skip': return P,dict(twice=T[:300],n=len(T),of=len(P))
    X={t['id'] for t in T}; P=[x for x in P if x[0] not in X]
    if not P: raise No('Nothing is left to scan. Everything you chose is a duplicate.')
    return P,None
def learn(W,first):
    """seconds a page from the scans so far, and how much that differs from chapter to chapter. W: [(pages, seconds, series)], newest first.
    Series differ (crowded pages take longer), so a series with scans of its own also gets its own number"""
    W=[w for w in W if w[0] and w[1]][:200]; P=sum(w[0] for w in W); m=(PRIOR*first+sum(w[1] for w in W))/(PRIOR+P); v=(PRIOR*(.3*first)**2+sum(w[0]*(w[1]/w[0]-m)**2 for w in W))/(PRIOR+P); G={}
    for p,s,k in W: a=G.setdefault(k,[0,0.]); a[0]+=p; a[1]+=s
    return dict(page=m,sd=v**.5,chapters=len(W),pages=P,sure=(P+PRIOR)/60,series={k:(PRIOR*m+a[1])/(PRIOR+a[0]) for k,a in G.items()})
def rates(L):
    """what is scanned here and in the cloud, and how long a page takes, with the spread from chapter to chapter. Each cloud card and each joint model has its own number, learned from the history: your scans of all computers. What was never used is worked out from your scans at Modal and from our tests. For this computer only its own scans count, and before those its own test"""
    me=machine.me()['id']; a=app(); t=a.execute('select test from machine where id=?',(me,)).fetchone(); a.close(); t=json.loads(t[0]) if t and t[0] else None; T={p:dict(chapters=0,pages=0,poses=0) for p in('mac','cloud')}; D={}; pc=pace()['pace']; own=(t['chip'] or t['cpu'])['page'] if t else MACPAGE; c=main(); F={machine.chap(f):s for f,s in c.execute('select file,series_id from volume').fetchall()}; c.close(); K={}
    for x in L:
        for k in x['chapters']:
            q=kind(k)
            if q in T: z=T[q]; z['chapters']+=1; z['pages']+=k['pages']; z['poses']+=k['want']
    for h in sorted(machine.past(),key=lambda h:h['at'] or '',reverse=True):
        m=h['machine']
        if m not in K: K[m]='mac' if m==me else next((o for o in cloud.ALL if cloud.same(m,o)),None)
        o=K[m]
        if o and h['bodies'] and h['sec'] and h['pace']==(pc if o=='mac' else 'full'): D.setdefault((o,'' if o=='mac' else h['joints']),[]).append((h['pages'],h['sec'],F.get(h['chapter'],h['chapter'])))
    z_=lambda k,d:learn(D.get(k,[]),d); M=z_((cloud.CARD,'sdpose'),cloud.TESTED[cloud.CARD]); C={}
    for k,s in cloud.ALL.items(): b=M if k==cloud.CARD else z_((k,'sdpose'),M['page']*s/cloud.TESTED[cloud.CARD]); C[k]={j:b if j=='sdpose' else z_((k,j),b['page']*f) for j,f in cloud.PART.items()}
    for p,Z in(('mac',z_(('mac',''),own*(3 if pc=='quiet' else 1))),('cloud',C[cloud.choice()]['sdpose'])): T[p].update(page=Z['page'],sd=Z['sd'],n=Z['chapters'],series=Z['series'])
    T['cloud']['cards']={k:{j:dict(page=z['page'],sd=z['sd'],n=z['chapters']) for j,z in Z.items()} for k,Z in C.items()}
    return T
_q=[None,None]; _r=[0,None]
def label_(v): return label(dict(number=v[2],chapter=v[3],title=v[4],file=v[5]))
def waiting():
    """the chapters in line in their order: (chapter, state, may it be moved). Chapters that come straight from an import can't"""
    a=app(); R=[(r[0],r[1],True) for r in a.execute("select volume_id,state from scan order by state<>'wait' desc,at")]; H={r[0] for r in R}
    R+=[(r[0],'fit' if r[1]=='reading3d' else 'find',False) for r in a.execute("select volume_id,state from import where state in('reading','reading3d') order by state='reading' desc,id") if r[0] and r[0] not in H]; a.close(); return R
def series_of(V):
    c=main(); N={r[0]:tuple(r) for r in c.execute("select v.id,coalesce(s.title,s.name),v.number,v.chapter,v.title,v.file,v.series_id from volume v join series s on s.id=v.series_id")}; c.close(); return {v:N[v] for v in V if v in N}
def npages(f):
    try: return len(names(f))
    except Exception: return 0
def inline():
    """the queue: the chapter being scanned now, and what waits behind it, series by series, and what the cloud still has to do"""
    R=waiting(); C=sorted(cloud.inscan(True))
    if _q[0]!=(R,C):
        N=series_of([r[0] for r in R]); B={}; now=None; p=0
        for n,(v,st,mv) in enumerate(R):
            if v not in N: continue
            x=N[v]; k=npages(x[5]); p+=k
            if now is None: now=dict(id=v,series=x[1],name=label_(x),state=st,pages=k,mine=mv); continue
            g=B.setdefault((x[6],mv),dict(sid=x[6],title=x[1],n=0,pages=0,mine=mv)); g['n']+=1; g['pages']+=k
        c=main(); T={r[0]:r[1] for r in c.execute('select v.file,coalesce(s.title,s.name) from volume v join series s on s.id=v.series_id')} if C else {}; c.close(); K={}
        for f in C: t=T.get(f,f); K[t]=K.get(t,0)+1
        _q[:]=[(R,C),dict(now=now,behind=list(B.values()),pages=p,cloud=[dict(title=t,n=n) for t,n in K.items()])]
    o=dict(_q[1])
    if o['now']: c=main(); o['now']=dict(o['now'],read=c.execute('select count(*) from page p join page_read r on r.page_id=p.id where p.volume_id=?',(o['now']['id'],)).fetchone()[0]); c.close()
    if o['pages']:
        if time.time()-_r[0]>120 or _r[1] is None: _r[:]=[time.time(),rates(library())['mac']['page']]
        o['secs']=o['pages']*_r[1]
    return o
RL=threading.Lock(); SHARE=dict(find=.11,who=.09,body=.8)      # how a scan's time divides over its steps, measured on an M4
def run(R=None):
    """how far the scan that is going on is. pc and steps: the chapter being read now, each step by itself. whole: all chapters that were in line since it was last empty. Kept in app.db, so a restart doesn't lose it"""
    with RL:
        R=waiting() if R is None else R; a=app(); r=a.execute("select v from kv where k='run'").fetchone(); O=json.loads(r[0]) if r else {}; put=lambda o:(a.execute("insert into kv values('run',?) on conflict(k) do update set v=excluded.v",(json.dumps(o),)),a.commit())
        if not R:
            if O: put({})
            a.close(); return None
        L=[str(x[0]) for x in R]; new=[v for v in L if v not in O]
        if new: N=series_of([int(v) for v in new]); O.update({v:max(1,npages(N[int(v)][5])) if int(v) in N else 1 for v in new}); put(O)
        v=R[0][0]; again=a.execute("select 1 from scan where volume_id=? and again=1 and state='wait'",(v,)).fetchone(); c=main()
        n=c.execute("select count(*) from page p join page_read r on r.page_id=p.id where p.volume_id=?",(v,)).fetchone()[0]; F=[(x[0],x[1]) for x in c.execute("select f.id,exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body') from figure f join page p on p.id=f.page_id where p.volume_id=? and f.pose_chance>=?",(v,cutoff()))]; c.close(); W=D=0
        for k in range(0,len(F),900): i=','.join(str(x[0]) for x in F[k:k+900]); W+=a.execute(f'select count(*) from who where figure_id in({i})').fetchone()[0]; D+=a.execute(f'select count(*) from pose3d where figure_id in({i})').fetchone()[0]
        D+=sum(x[1] for x in F); a.close(); pg=O[str(v)]; p=pace(); f=min(1,n/pg)
        if again and p['find']: f=W=D=0; F=[]
        q=lambda x:f*(min(1,x/len(F)) if F else 1) if f>=1 else 0
        now=dict(find=f,who=q(W),body=q(D)); text=dict(find=[n if f else 0,pg],who=[W,len(F)],body=[D,len(F)]); S=set(L); T=sum(O.values()); done=sum(k for x,k in O.items() if x not in S); K=[k for k in SHARE if p[k]]
        ST_=[dict(k=k,f=now[k],n=text[k][0],of=text[k][1]) for k in K]; w=sum(SHARE[k] for k in K)
        for s in ST_: s['w']=SHARE[s['k']]/w
        x=sum(s['f']*s['w'] for s in ST_); return dict(pc=min(99,int(100*x)),whole=min(99,int(100*(done+pg*x)/T)),steps=ST_,at=sum(x not in S for x in O)+1,all=len(O),step=next((k for k in K if now[k]<1),K[-1]))
def unline(V):
    """chapters you took out of the line don't count as done"""
    with RL:
        a=app(); r=a.execute("select v from kv where k='run'").fetchone(); O=json.loads(r[0]) if r else {}
        for v in V: O.pop(str(v),None)
        a.execute("insert into kv values('run',?) on conflict(k) do update set v=excluded.v",(json.dumps(O),)); a.commit(); a.close()
def queue(sid):
    """the waiting chapters of one series"""
    R=[r for r in waiting()[1:]]; N=series_of([r[0] for r in R]); return [dict(id=v,name=label_(N[v]),pages=npages(N[v][5])) for v,_,mv in R if v in N and N[v][6]==sid and mv]
def steps(): p=pace(); return {k:p[k] for k in('find','covers','who','body','cj','cb')}
def scannow():
    """what the scanner on this computer does at this moment, for the Scanning tab"""
    p=pace(); a=app(); n=a.execute("select (select count(*) from scan)+(select count(*) from import where state in('reading','reading3d'))").fetchone()[0]; u=a.execute("select (select count(*) from now)+(select count(*) from try where state='wait')").fetchone()[0]; a.close(); q=p['pace']=='quiet'; w=machine.hold(p) if n else machine.testing(); late=False
    if tested() or machine.testing(): t='Testing this computer'
    elif n and other_reader(): t='A scan in Terminal is running'
    elif w: t=w; late=bool(W and W.poll() is None and not holding())
    elif n: t=('Scanning quietly' if q else 'Scanning at full speed')+{'night':', until 7:00','away':', until you’re back'}.get(p['when'],''); late=bool(W and W.poll() is None and W.quiet!=q)
    elif u: t='Reading what you asked for'
    else: t='Scanning in the cloud' if cloud.runs() else 'Nothing in line'
    return dict(pace=p['pace'],when=p['when'],paused=bool(p.get('paused')),text=t,late=late,line=n,steps=steps(),cl=[{k:r.get(k) for k in('at','step','n','total','spent','cap','provider','card','model','queued','kind')} for r in cloud.runs()],run=run(),**inline(),awake=machine.says(p,w) if n else '')
GT=dict(run=None)
def tested(): return bool(GT['run'] and GT['run'].poll() is None)
def starttest():
    a=app(); n=a.execute("select (select count(*) from scan)+(select count(*) from import where state in('reading','reading3d'))").fetchone()[0]; u=a.execute("select (select count(*) from now)+(select count(*) from try where state='wait')").fetchone()[0]; a.close()
    if u or other_reader() or n and not machine.hold(pace()): raise No('A scan is running, and the test needs the whole computer. Pause the scan, or try again when it’s done.')
    if n and W and W.poll() is None and not holding(): raise No('The scan is finishing its page. Try again in a moment.')
    if collect.state()['left'] and not collect.state().get('paused'): raise No('Chapters are being added. Try again when that’s done.')
    w=machine.ready()
    if w: raise No(w)
    if os.path.exists(machine.SAID): os.remove(machine.SAID)
    machine.say(what='Getting ready',n=0,total=0); GT['run']=subprocess.Popen([sys.executable,HERE+'/machine.py','test'],stdin=subprocess.DEVNULL)
def stoptest():
    if tested():
        GT['run'].terminate()
        try: GT['run'].wait(8)
        except subprocess.TimeoutExpired: GT['run'].kill()
        left_over()
def progress():
    """how far the test is, or why it stopped"""
    now=note=None
    if tested():
        now=dict(what='Getting ready',n=0,total=0)
        for f in('test_now.json','gpu_now.json'):
            try: j=json.load(open(f'{CACHE}/{f}')); now=dict(j,what='Does the graphics chip help? '+j['what']) if f[0]=='g' else j
            except Exception: pass
    elif GT['run'] and os.path.exists(machine.SAID): note=open(machine.SAID).read()
    return dict(now=now,note=note)
def machines():
    """the comparison on the Models page, the test of this computer, and what the rest of the library would take"""
    L=library(); T=rates(L); left=round(sum(k['pages']*(1-k['p']/100) for x in L for k in x['chapters'])); c=T['cloud']['page']
    R=machine.compare(); t=next((r['test'] for r in R if r['here']),None); n=left or 1000; return dict(progress(),rows=R,gpu=gpustate(),left=left,rest=dict(pages=n,here=n*(t['chip'] or t['cpu'])['page'],cloud=n*c+cloud.BEGIN[cloud.choice()[0]][0],cost=(n*c+cloud.BEGIN[cloud.choice()[0]][1])*cloud.second(),card=' '.join(cloud.choice())) if t else None)
def importing():
    """everything the Import page shows about scanning: what is left in each series, what it would take here or in the cloud, and how the two compare"""
    L=library(); T=rates(L); pc_=pace(); each=T['cloud'].pop('cards'); S=[]; J=cloud.stored(); rp=cloud.choice()[0]=='Runpod'; c=main(); V=dict(c.execute('select id,file from volume').fetchall()); c.close(); st=dict(n=0,all=0,bytes=0); run=cloud.inscan(); inrun=[]
    for x in L:
        o=dict(id=x['id'],title=x['title'],all=len(x['chapters']),busy=0,cbusy=0,stored=0,more=0,**{f'{a_}{b_}':0 for a_ in('new','part','mac','cloud','up') for b_ in('','p','b')})
        for k in x['chapters']:
            if V.get(k['id']) in run: o['cbusy']+=1; inrun.append(k['id']); continue
            q=kind(k); o[q]+=1; o[q+'p']+=k['pages']; o['busy']+=bool(k['state']); o['more']+=better(k); u=better(k,pc_); o['up']+=u; o['upp']+=u*k['pages']; f=V.get(k['id']); z=os.path.getsize(os.path.join(ROOT,f)); up=J['files'].get(f)==z; st['all']+=1; st['n']+=up; o['stored']+=up
            if not up: st['bytes']+=z
            if rp or not up: o[q+'b']+=z; o['upb']+=u*z      # nothing stays at Runpod, so there every chapter is sent
        S.append(o)
    for o in S: o['tmac'],o['tcloud']=[T[p]['series'].get(o['id'],T[p]['page']) for p in('mac','cloud')]
    for p in T: T[p].pop('series')
    return dict(cloud.state(),series=S,inrun=inrun,second=cloud.second(),begin=cloud.BEGIN[cloud.choice()[0]],offers=[dict(provider=p,card=c,hour=cloud.PRICE[p,c][0]*3600,k=1000*s['sdpose']['page']*cloud.PRICE[p,c][0],page=s['sdpose']['page'],models=s,second=cloud.PRICE[p,c][0],begin=cloud.BEGIN[p],more=(p,c) in cloud.MORE) for (p,c),s in each.items()],stats=T,store=dict(st,speed=J['speed']),chip=machine.me().get('chip'),cores=os.cpu_count(),gpu=gpustate(),pace=scannow(),steps=steps())
def gpustate():
    """this computer's own graphics: what the test found, or how far it is"""
    o=dict(cuda=nvidia(),card=False)
    if not o['cuda']: o['card']=bool(shutil.which('nvidia-smi'))
    try: o['result']=json.load(open(CACHE+'/gpu.json'))
    except Exception: o['result']=None
    try: import onnxruntime as r; o['can']=bool({'CoreMLExecutionProvider','CUDAExecutionProvider'}&set(r.get_available_providers()))
    except Exception: o['can']=False
    return o
def left_over():
    """a test that was cut off, by a crash for example: clean up, so nothing says it is still running"""
    if os.path.exists(machine.NOW): os.remove(machine.NOW)
    if os.path.exists(CACHE+'/gpu_now.json'):
        os.remove(CACHE+'/gpu_now.json')
        if not os.path.exists(CACHE+'/gpu.json'): shutil.rmtree(CACHE+'/coreml',ignore_errors=True)
_nv=[]
def nvidia():
    """a computer with its own NVIDIA card, and the matching onnxruntime, scans with that"""
    if not _nv:
        try: import onnxruntime as o; _nv.append('CUDAExecutionProvider' in o.get_available_providers())
        except Exception: _nv.append(False)
        if _nv[0]: os.environ['MANGA_GPU']='1'
    return _nv[0]
PARTS=['Torso','Facing','Head','Upper arms','Upper arms','Forearms','Forearms','Thighs','Thighs','Shins','Shins']
def score():
    """your answers from Check. Each body part counts: right 1, a little off a half, wrong 0"""
    a=app(); R=[json.loads(r[0]) for r in a.execute('select parts from review where parts is not null')]; T=a.execute('select count(*),sum(pick=app),sum(pick=0) from closer').fetchone(); a.close(); P={}
    for v in R:
        for i in v['seen']: x=P.setdefault(PARTS[i],[0,0]); x[1]+=1; x[0]+=0 if v.get('none') else {0:1,1:.5,2:0}[v['off'].get(str(i),0)]
    n=sum(x[1] for x in P.values()); return dict(figures=len(R),right=round(100*sum(x[0] for x in P.values())/n) if n else None,parts=sorted([dict(name=k,right=round(100*x[0]/x[1]),n=x[1]) for k,x in P.items()],key=lambda x:x['right']),none=sum(bool(v.get('none')) for v in R),pairs=T[0]-(T[2] or 0),agree=round(100*(T[1] or 0)/(T[0]-T[2])) if T[0]-(T[2] or 0) else None)
def triple():
    """one pose and two others, for 'which is closer?'. The app's own opinion is kept back until you answer"""
    G=IX.at(Keep(full=1)).tolist()
    if len(G)<12: return None
    for _ in range(12):
        q=random.choice(G); R=IX.near(q,Keep(full=1)); a,b=random.sample(range(min(len(R),max(12,len(G)//4))),2)
        if 4<=abs(R[a][0]-R[b][0])<=45: return dict(q=IX.meta[q],a=IX.items([R[a]])[0],b=IX.items([R[b]])[0])
    return None
_w={}; _wl=threading.RLock()
def wall(q):
    """the wall: the best match first. Without a pose in the middle, the clearest and fullest figures come first"""
    IX.refresh(); k=filt(q); o=int(q.get('from',0)); n=min(1200,int(q.get('n',60))); c=q.get('center'); mid=None; key=tuple(sorted((x,y) for x,y in q.items() if x not in('from','n'))); at=(IX.ver,IX.liked if q.get('fav') else 0)      # someone who scrolls on keeps the order they began with
    with _wl:
      if key not in _w or o==0 and _w[key][0]!=at:
        while len(_w)>=5: _w.pop(next(iter(_w)))
        T={x:min(2.,max(-1. if x=='chr' else 0.,float(q['t_'+x]))) for x in TUNE if q.get('t_'+x)}; T['depth']=min(1.,T.get('depth',TUNE['depth'])); vary=T.get('vary',TUNE['vary'])
        if c and c[0]=='t': f=tryfig(c); R=IX.rank(fm_flat(f),f['d'],k,T=T) if f.get('d') else []
        elif c: i=IX.find(int(c)); R=IX.near(i,k,T,True) if i is not None else []
        elif q.get('d'): D=json.loads(q['d']); assert len(D)==11 and all(len(v)==3 for v in D); R=IX.rank(flat_from(D),D,k,T=T)
        else: R=IX.first(k,int(q.get('seed',1)))
        _w.pop(key,None); _w[key]=(at,IX.spread(R,vary))
    R=_w[key][1]; L=IX.items(R[o:o+n])
    if not c and not q.get('d'): [m.pop('match') for m in L]
    return dict(total=len(R),items=L)
def fm_flat(f): import final_model as fm,numpy as np; return fm.flat(np.c_[f['j'],f['jc']],f['box'])
def tryout(t):
    p=f'{CACHE}/try/{t}/out.json'
    if not re.fullmatch('[0-9a-f]{8}',t) or not os.path.exists(p): raise No('That trial is gone. Trials are cleared when the app closes.',404)
    return json.load(open(p))
def tryfigs(t,p,O=None):
    import numpy as np; O=O or tryout(t); g=O['pages'][p]; cut=cutoff(); out=[]; a=app(); st=a.execute('select state from try where id=?',(t,)).fetchone(); a.close(); busy=bool(st and st[0]=='wait')
    for i,f in enumerate(g.get('figs',[])):
        z=np.array(f['z']); d=dict(id=f't{t}_{p}_{i}',page=f't{t}_{p}',vid=None,pn=p+1,w=g['w'],h=g['h'],box=f['box'],sure=round(100*f['conf']),chance=round(100*f['chance']),skip=f['chance']<cut,panel=None,chr=None,series=g.get('from') or 'Just trying',chapter=g.get('ch') or O['name'],fav=0,action=None,detector='manga109_m',review=None,queued=busy,j=z[:,:2].tolist(),jc=z[:,2].tolist(),trial=True)
        if f.get('d'): d.update(k=f['k'],d=f['d'],agree=agree(z,f['k'],f['box'][3]-f['box'][1]),tags=tags(z,f['box'],np.array(f['d'])))
        out.append(d)
    return out
def tryfig(i):
    m=re.fullmatch(r't([0-9a-f]{8})_(\d+)_(\d+)',i)
    if not m: raise No('Not found.',404)
    F=tryfigs(m[1],int(m[2])); return F[int(m[3])]
def trypath(i):
    m=re.match(r't([0-9a-f]{8})_(\d+)',i)
    if not m: raise No('Not found.',404)
    return f"{CACHE}/try/{m[1]}/{tryout(m[1])['pages'][int(m[2])]['file']}"
def trynew(tok,base):
    """'Just try it': pictures from any file type go to a temporary folder and are read there"""
    P=[os.path.join(base,x) for x in sorted(os.listdir(base))] if os.path.isdir(base) else []; G=I.discover(P); t=f'{random.getrandbits(32):08x}'; d=f'{CACHE}/try/{t}'; os.makedirs(d); O=dict(name='',pages=[],done=False); err=None
    for g in G:
        try:
            s=I.Source(g); O['name']=O['name'] or (os.path.basename(g[0]) if len(g)==1 else f'{len(g)} pictures')
            for n,f in s.items:
                if len(O['pages'])>=60: O['cut']=True; break
                try: X=I.to_pages(n,f())
                except Exception: continue
                for e,b in X: k=f"{len(O['pages']):04d}{e}"; open(f'{d}/{k}','wb').write(b); O['pages'].append(dict(file=k))
            s.close()
        except I.Bad as x: err=str(x)
    shutil.rmtree(base,ignore_errors=True)
    if not O['pages']: shutil.rmtree(d); raise No(err or 'No pictures were found in that.')
    json.dump(O,open(d+'/out.json','w')); a=app(); a.execute("insert into try values(?,'wait',?)",(t,time.time())); a.commit(); a.close(); worker(); return t
def trymix(n=20):
    """'Just trying': pages from many series, picked for variety: chapters that were never scanned, rare poses, known weak fits, and other drawing styles"""
    a=app()
    for (t,) in a.execute('select id from try').fetchall():      # one mix at a time
        try: old=tryout(t).get('mix')
        except No: old=True
        if old: a.execute('delete from try where id=?',(t,)); shutil.rmtree(f'{CACHE}/try/{t}',ignore_errors=True)
    a.commit(); a.close(); c=main(); V={}; [V.setdefault(r['series'],[]).append(dict(r)) for r in c.execute("select v.id,v.file,v.chapter,v.number,v.title,coalesce(s.title,s.name) series from volume v join series s on s.id=v.series_id where v.file like '%.cbz'")]; IX.refresh(); J=[]; seen=set()
    def put(sr,ch,ref): 
        if ref not in seen: seen.add(ref); J.append((sr,ch,ref))
    hard,odd=IX.odd()
    for G in(hard,odd):
        for m in random.sample(G,min(3,len(G))): r=c.execute('select file from page where id=?',(m['page'],)).fetchone(); put(m['series'],f"Chapter {m['chapter']}" if m['chapter'] else '',r[0])
    c.close(); st=sorted(glob.glob(ROOT+'/sources/styles/*.*')); st=[x for x in st if I.is_pic(x)] if hasattr(I,'is_pic') else [x for x in st if x.lower().endswith(('.jpg','.jpeg','.png','.webp'))]
    for x in random.sample(st,min(6,len(st))): put(re.sub(r'(?:[ _-]*page)?[ _-]*\d*(?: page \d+)?\.\w+$','',os.path.basename(x)).strip() or 'Other style','Style sample',os.path.relpath(x,ROOT))
    names_=list(V); random.shuffle(names_); k=0
    while names_ and len(J)<n and k<200:
        sr=names_[k%len(names_)]; k+=1; v=random.choice(V[sr])
        try: P=names(v['file'])
        except Exception: continue
        P=P[3:-2] or P; put(sr,label(v),f"{v['file']}::{random.choice(P)}")
    if not J: raise No('Add some manga first, then a mix can be made from it.')
    random.shuffle(J); t=f'{random.getrandbits(32):08x}'; d=f'{CACHE}/try/{t}'; os.makedirs(d); O=dict(name='Just trying',mix=True,pages=[],done=False)
    for sr,ch,ref in J:
        try: b=raw(ref)
        except Exception: continue
        f=f"{len(O['pages']):04d}{os.path.splitext(ref)[1].lower()}"; open(f'{d}/{f}','wb').write(b); O['pages'].append({'file':f,'from':sr,'ch':ch})
    json.dump(O,open(d+'/out.json','w')); a=app(); a.execute("insert into try values(?,'wait',?)",(t,time.time())); a.commit(); a.close(); worker(); return t
def trials():
    a=app(); R=[r[0] for r in a.execute('select id from try order by at desc')]; a.close(); out=[]
    for t in R:
        try: O=tryout(t); F=[f for p in O['pages'] for f in p.get('figs',[])]; w=[f for f in F if f['chance']>=cutoff()]; n=len(O['pages']); rd=sum(bool(p.get('read')) for p in O['pages']); out.append(dict(id=t,name=O['name'],pages=n,p=prog(n,rd,len(w),sum('d' in f for f in w)),done=O['done'],mix=O.get('mix',False)))
        except No: pass
    return out
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(s,*a): pass
    def out(s,b,t='application/json',code=200,cache=0,extra=()):
        if t=='application/json': b=json.dumps(b,ensure_ascii=False).encode()
        if cache:      # the browser asks each time, so a picture can never be left over from another manga; unchanged ones aren't sent again
            import hashlib; tag='"'+hashlib.sha1(b).hexdigest()[:20]+'"'
            if s.headers.get('If-None-Match')==tag: s.send_response(304); s.send_header('ETag',tag); s.send_header('Cache-Control','private, no-cache'); s.end_headers(); return
        s.send_response(code); s.send_header('Content-Type',t+('; charset=utf-8' if t.startswith('text') else '')); s.send_header('Content-Length',str(len(b))); s.send_header('Cache-Control','private, no-cache' if cache else 'no-store'); s.send_header('ETag',tag) if cache else None; s.send_header('X-Content-Type-Options','nosniff'); [s.send_header(*x) for x in extra]; s.end_headers(); s.wfile.write(b)
    def ok(s):
        """only answer to this Mac's own addresses, so a web page somewhere else can't talk to the app"""
        if (s.headers.get('Host') or '').rsplit(':',1)[0].strip('[]').lower() not in HOSTS: raise No('Open the app with the address shown in Terminal.',403)
    def here(s): return s.client_address[0].replace('::ffff:','') in('127.0.0.1','::1')
    def run_(s,fn):
        try: fn()
        except No as e: s.close_connection=True; s.out(dict(error=e.m),code=e.code)
        except(BrokenPipeError,ConnectionResetError): pass
        except Exception as e: import traceback; traceback.print_exc(); s.close_connection=True; s.out(dict(error='Something went wrong in the app. Terminal shows the details.'),code=500)
    def do_GET(s): s.run_(s.get)
    def do_POST(s): s.run_(s.post)
    def get(s):
        u=U.urlparse(s.path); q=dict(U.parse_qsl(u.query)); p=u.path.strip('/').split('/')
        s.ok()
        if p==['']: return s.out(open(HERE+'/ui/index.html','rb').read(),'text/html')
        if p[0]=='web' and len(p)==2 and re.fullmatch(r'[a-z]+\.(js|css)',p[1]) and os.path.exists(HERE+'/ui/'+p[1]): return s.out(open(HERE+'/ui/'+p[1],'rb').read(),'text/javascript' if p[1].endswith('js') else 'text/css')
        if p[0]=='pic':
            if p[1]=='cast': return s.out(sheet(int(p[2])),'image/png',cache=60)
            if p[1]=='face': return s.out(face(int(p[2])),'image/webp',cache=600)
            if p[1] in('page','crop') and p[2][0]=='t':
                f=trypath(p[2])
                if p[1]=='page': return s.out(open(f,'rb').read(),mimetypes.guess_type(f)[0] or 'image/webp',cache=600)
                from PIL import Image; im=Image.open(f).convert('RGB').crop([int(x) for x in tryfig(p[2])['box']]); im.thumbnail((480,640)); b=io.BytesIO(); im.save(b,'WEBP',quality=84); return s.out(b.getvalue(),'image/webp',cache=600)
            if p[1]=='page':
                if p[2]=='v': c=main(); v=c.execute('select file from volume where id=?',(int(p[3]),)).fetchone(); c.close(); L=names(v['file']); ref=f"{v['file']}::{L[int(p[4])]}"
                else: c=main(); r=c.execute('select file from page where id=?',(int(p[2]),)).fetchone(); c.close(); ref=r['file'] if r else None
                if not ref: raise No('Page not found.',404)
                if q.get('w'): return s.out(thumb(ref,min(1600,max(60,int(q['w'])))),'image/webp',cache=86400)
                b=raw(ref); return s.out(b,mimetypes.guess_type(ref)[0] or 'image/webp',cache=86400)
            if p[1]=='wide':      # the figure with a little of the page around it, for the round shapes
                import hashlib; from PIL import Image; full=q.get('s')=='full'; small={'1':True,'2':2}.get(q.get('s'),False)
                if p[2][0]=='t': f=tryfig(p[2]); r=dict(file=trypath(p[2]),b=f['box'],w=f['w'],h=f['h'])
                else:
                    c=main(); r=c.execute('select p.file,p.w,p.h,x0,y0,x1,y1 from figure f join page p on p.id=f.page_id where f.id=?',(int(p[2]),)).fetchone(); c.close()
                    if not r: raise No('Figure not found.',404)
                    r=dict(file=r['file'],b=[r['x0'],r['y0'],r['x1'],r['y1']],w=r['w'],h=r['h'])
                if full:      # as large as the page has it, for a close look
                    im=Image.open(r['file'] if os.path.isabs(r['file']) else io.BytesIO(raw(r['file']))).convert('RGB'); im=im.crop([int(v) for v in wide(r['b'],*im.size,.07)]); b=io.BytesIO(); im.save(b,'WEBP',quality=92,method=2); return s.out(b.getvalue(),'image/webp',cache=86400)
                k=hashlib.sha1(f"{r['file']}|{r['b']}|wide{small}".encode()).hexdigest(); k=f'{CACHE}/crops3/{k[:2]}/{k}.webp'
                if not os.path.exists(k): os.makedirs(os.path.dirname(k),exist_ok=True); im=Image.open(r['file'] if os.path.isabs(r['file']) else io.BytesIO(raw(r['file']))).convert('RGB'); im=im.crop([int(v) for v in wide(r['b'],*im.size)]); im.thumbnail({True:(330,330),2:(160,160)}[small] if small else (900,900)); t=k+str(threading.get_ident()); im.save(t,'WEBP',quality=80); os.replace(t,k)
                return s.out(open(k,'rb').read(),'image/webp',cache=86400)
            if p[1]=='crop':
                from PIL import Image; c=main(); r=c.execute('select p.file,x0,y0,x1,y1 from figure f join page p on p.id=f.page_id where f.id=?',(int(p[2]),)).fetchone(); c.close()
                if not r: raise No('Figure not found.',404)
                import hashlib; k=hashlib.sha1('|'.join(str(r[x]) for x in('file','x0','y0','x1','y1')).encode()).hexdigest(); k=f'{CACHE}/crops3/{k[:2]}/{k}.webp'
                if not os.path.exists(k): os.makedirs(os.path.dirname(k),exist_ok=True); im=Image.open(io.BytesIO(raw(r['file']))).convert('RGB').crop([int(r[x]) for x in('x0','y0','x1','y1')]); im.thumbnail((560,720)); t=k+str(threading.get_ident()); im.save(t,'WEBP',quality=82); os.replace(t,k)
                return s.out(open(k,'rb').read(),'image/webp',cache=86400)
            if p[1]=='coll': b=collect.cover(int(p[2])); return s.out(b,'image/webp',cache=0) if b else s.out(b'','image/webp',404)
            if p[1]=='cover': e=I.E_.get(p[2],{}); return s.out(e.get('cover') or b'','image/webp',cache=600)
        if p[0]=='api':
            n=p[1]
            if n=='status': IX.refresh(); return s.out(status())
            if n=='library': return s.out(library())
            if n=='volume': return s.out(volume(int(p[2])))
            if n=='page' and p[2][0]=='t': m=re.fullmatch(r't([0-9a-f]{8})_(\d+)',p[2]); O=tryout(m[1]); g=O['pages'][int(m[2])]; return s.out(dict(id=p[2],w=g.get('w'),h=g.get('h'),read=bool(g.get('read')),panels=g.get('panels',[]),shapes=shapes(trypath(p[2]),g.get('panels',[])),figs=tryfigs(m[1],int(m[2]),O) if g.get('read') else []))
            if n=='all': return s.out(everything(p[2]))
            if n=='figure' and p[2][0]=='t': return s.out(tryfig(p[2]))
            if n=='page': g=page(int(p[2])); c=main(); r=c.execute('select file from page where id=?',(int(p[2]),)).fetchone(); c.close(); return s.out(dict(g,shapes=shapes(r['file'],g['panels'])))
            if n=='figure':
                f=figs('f.id=?',(int(p[2]),))
                if not f: raise No('That figure is no longer in the library.',404)
                return s.out(f[0])
            if n=='similar': IX.refresh(); return s.out(IX.similar(int(p[2]),filt(q),min(60,int(q.get('n',24)))))
            if n=='search':
                IX.refresh(); k=filt(q); M=IX.at(k).tolist(); random.Random(int(q.get('seed',1))).shuffle(M); o=int(q.get('from',0)); return s.out(dict(total=len(M),items=[IX.card(i) for i in M[o:o+48]],chars=IX.people()))
            if n=='spot':
                IX.refresh(); a=app(); D={r[0] for r in a.execute('select figure_id from review where parts is not null')}; a.close(); L=[i for i in IX.A['id'][IX.at(Keep())].tolist() if i not in D] if len(IX) else []; return s.out(figs('f.id=?',(random.choice(L),))[0] if L else None)
            if n=='collask': return s.out(dict(text=collect.ask()))
            if n=='coll': return s.out(dict(collect.state(),here=s.here(),mac=sys.platform=='darwin'))
            if n=='imports': return s.out(imports())
            if n=='models': return s.out(models())
            if n=='machines': return s.out(progress() if q.get('now') else dict(machines(),here=s.here()))
            if n=='pace': return s.out(scannow())
            if n=='wall': return s.out(wall(q))
            if n=='common': return s.out(common.common())
            if n in('cloud','importing'): cloud.check(); return s.out(dict(importing(),here=s.here(),acc=cloud.accounts() if s.here() else None))
            if n=='spending': return s.out(cloud.spending() if s.here() else dict(rows=[],busy=False))
            if n=='accounts': cloud.runpod(); return s.out(cloud.accounts() if s.here() else {})      # money is only shown on the Mac itself
            if n=='queue': return s.out(queue(int(p[2])))
            if n=='cast': return s.out(castof(int(p[2])))
            if n=='members': return s.out(cast.members(int(p[2])))
            if n=='score': return s.out(score())
            if n=='triple': IX.refresh(); return s.out(triple())
            if n=='trials': return s.out(trials())
            if n=='trialfigs': O=tryout(p[2]); return s.out(dict(done=O['done'],pages=len(O['pages']),read=sum(bool(g.get('read')) for g in O['pages']),figs=[f for i,g in enumerate(O['pages']) if g.get('read') for f in tryfigs(p[2],i,O)]))
            if n=='trial': O=tryout(p[2]); T=[x for x in trials() if x['id']==p[2]][0]; return s.out(dict(id=p[2],name=O['name'],p=T['p'],done=O['done'],mix=O.get('mix',False),cut=O.get('cut',False),pages=[dict(i=i,id=f't{p[2]}_{i}',read=bool(g.get('read')),p=0 if not g.get('read') else prog(1,1,sum(f['chance']>=cutoff() for f in g['figs']),sum('d' in f for f in g['figs']))) for i,g in enumerate(O['pages'])]))
            if n=='series': return s.out([r['title'] for r in I.series_list()])
        raise No('Not found.',404)
    def post(s):
        n=int(s.headers.get('Content-Length') or 0); u=U.urlparse(s.path); q=dict(U.parse_qsl(u.query)); p=u.path.strip('/').split('/')
        if s.headers.get('X-App')!='1': raise No('Open the app again and retry.',403)
        s.ok()
        if p==['api','upload']:
            t=re.sub(r'[^a-z0-9]','',q.get('token',''))[:40]; parts=[x for x in q.get('path','').replace('\\','/').split('/') if x not in('','.','..')]
            if not t or not parts: raise No('That file has no name.')
            if shutil.disk_usage(CACHE).free<n+2*10**9: raise No('Not enough free space on this Mac to copy that file.',507)
            f=os.path.join(STAGE,t,*[x[:180] for x in parts]); os.makedirs(os.path.dirname(f),exist_ok=True)
            with open(f+'.part','wb') as o:
                while n>0:
                    b=s.rfile.read(min(n,1<<20))
                    if not b: raise No('The upload stopped early.')
                    o.write(b); n-=len(b)
            os.replace(f+'.part',f); return s.out({'ok':1})
        d=json.loads(s.rfile.read(n) or b'{}'); a=p[1]
        if a=='prepare':
            t=os.path.join(STAGE,re.sub(r'[^a-z0-9]','',str(d.get('token')))[:40]); base=t; P=[os.path.join(t,x) for x in sorted(os.listdir(t))] if os.path.isdir(t) else []
            G=I.discover(P); L=[]
            if len(G)>300: raise No(f'That’s {len(G)} chapters at once. Pick up to 300 at a time.')
            for g in G:
                e=I.prepare(g,base)
                if t: I.E_[e['id']]['stage']=t
                L.append({k:v for k,v in e.items() if k!='sha'})
            return s.out(L)
        if a=='add': return s.out(add(d.get('items',[]),str(d.get('method',''))[:40],bool(d.get('scan',True))))
        if a=='scan':
            if not d.get('stop') and not d.get('again'):
                V=set(map(int,d['vids'])); d['vids']=[v for v in d['vids'] if int(v) in {k['id'] for x in library() for k in x['chapters'] if k['id'] in V and kind(k) in here()|{'mac','cloud'}}]
                if not d['vids']: raise No('The steps you chose have nothing to do here. Change them in Scan settings.')
            if not d.get('stop'): return s.out(dict(others=enqueue(d['vids'],bool(d.get('again')),d.get('rest'))))
            unline(d['vids']); z=app(); z.executemany('delete from scan where volume_id=?',[(int(v),) for v in d['vids']]); z.commit(); z.close(); return s.out(dict(others=0))
        if a=='scanhere':
            F=picked(set(map(int,d.get('series',[]))),'mac',d.get('again'),d.get('vids'))
            if not F: raise No('This Mac can’t improve what you chose, or it is being scanned already.')
            F,q=once(F,d)
            if q: return s.out(q)
            O={k['id'] for x in library() for k in x['chapters'] if kind(k)=='mac'}; old=[v for v,_ in F if v in O]; new=[v for v,_ in F if v not in O]; n=0      # only finished ones are read again, the others just go on
            if old: n=enqueue(old,True,d.get('rest'))
            if new and not n: n=enqueue(new,False,'after' if old else d.get('rest'))
            return s.out(dict(n=len(F),others=n))
        if a=='test':
            if not s.here(): raise No('Test this on the computer itself.',403)
            with WL: stoptest() if d.get('stop') else tested() or starttest()
            return s.out(progress())
        if a=='pace':
            k={}
            if d.get('pace') in('full','quiet'): k['pace']=d['pace']
            if d.get('when') in('any','away','night'): k['when']=d['when']
            if 'paused' in d: k['paused']=bool(d['paused'])
            for x in('find','covers','who','body'):
                if x in d: k[x]=bool(d[x])
            if d.get('cj') in('sdpose','sdpose_l','dwpose'): k['cj']=d['cj']
            if d.get('cb') in('cloud','mac','off'): k['cb']=d['cb']
            q={**pace(),**k}
            if not(q['find'] or q['body']): raise No('Keep one of these two on: figures and joints, or 3D bodies.')
            setpace(**k); return s.out(scannow())
        if a=='line':      # the queue: move chapters to the front, or take them out. sid means all waiting chapters of a series
            V=[int(v) for v in d.get('vids') or []] or [x['id'] for x in queue(int(d['sid']))]
            if d.get('do')=='drop': unline(V)
            z=app(); t=(z.execute("select min(at) from scan where state='wait'").fetchone()[0] or time.time())-1
            if d.get('do')=='first': z.executemany("update scan set at=? where volume_id=? and state='wait'",[(t+n*1e-5,v) for n,v in enumerate(V)])
            elif d.get('do')=='drop': z.executemany('delete from scan where volume_id=?',[(v,) for v in V])
            z.commit(); z.close(); return s.out(scannow())
        if a=='scanstop':
            z=app(); unline([r[0] for r in z.execute("select volume_id from scan where state='wait'").fetchall()]); n=z.execute("delete from scan where state='wait'").rowcount; z.commit(); z.close(); return s.out(dict(n=n))
        if a=='scanall': scanall(bool(d.get('on'))); return s.out({'ok':1})
        if a=='remove':
            if other_reader(): raise No('The scan in Terminal is still running. Wait until it’s done, or pause it with Ctrl+C, then remove this.')
            z=app(); j=z.execute('select state from import where id=?',(int(d['id']),)).fetchone(); z.close()
            if j and j['state'] in('copying','reading'): raise No('This one is still being scanned. Try again in a moment.')
            I.remove(int(d['id'])); _w.clear(); return s.out({'ok':1})
        if a=='review':
            f=int(d['fig']); z=app(); off={str(int(k)):int(v) for k,v in (d.get('off') or {}).items() if int(v) in(1,2) and 0<=int(k)<11}; seen=sorted({int(k) for k in d.get('seen',[]) if 0<=int(k)<11}|{int(k) for k in off}); none=bool(d.get('none'))
            z.execute('insert or replace into review(figure_id,ok,what,parts) values(?,?,?,?)',(f,int(not none and not off),None,json.dumps(dict(seen=seen,off=off,none=none)))); z.commit(); z.close(); return s.out(score())
        if a=='unreview': z=app(); z.execute('delete from review where figure_id=?',(int(d['fig']),)); z.commit(); z.close(); return s.out(score())
        if a=='closer':
            q_,x,y=(IX.find(int(d[k])) for k in('q','a','b')); R={i:v for v,i,*_ in IX.near(q_,[int(d['a']),int(d['b'])])}; best=1 if R[x]>=R[y] else 2; z=app(); z.execute('insert into closer(q,a,b,pick,app) values(?,?,?,?,?)',(int(d['q']),int(d['a']),int(d['b']),int(d['pick']),best)); z.commit(); z.close(); return s.out(dict(score(),app=best))
        if a=='cast': return s.out(setcast(d))
        if a[:4]=='coll':      # reads folders of this Mac, so only this Mac may ask
            if not s.here(): raise No('Add a collection on the Mac itself, in the browser there.',403)
            try:
                if a=='collpick':
                    f=collect.pick()
                    if f: collect.look(f)
                if a=='colllook': collect.look(str(d.get('path','')))
                if a=='colladd': collect.add(d.get('series',{}),bool(d.get('versions')))
                if a=='collstop': collect.stop()
                if a=='collgo': collect.ST['error']=None; collect.run()
                if a=='collname': n=collect.rename(str(d.get('text',''))); return s.out(dict(collect.state(),named=n))
                if a=='collforget': collect.forget()
            except I.Bad as e: raise No(str(e))
            _w.clear(); return s.out(collect.state())
        if a=='castmove':
            ids=[int(i) for i in d.get('ids',[])][:2000]; z=app(); sid=z.execute('select series_id from who where figure_id=?',(ids[0],)).fetchone()[0]; to=int(d.get('to') or 0)
            if d.get('new'): to=z.execute('insert into person(series_id,name,keep) values(?,?,1)',(sid,str(d['new']).strip()[:60])).lastrowid; z.commit()
            z.close(); cast.move(ids,to); cast.group(sid); cast.apply(sid); return s.out(castof(sid))
        if a=='noposes':      # series you don't want poses from. They stay in the library, and nothing is lost
            z=app(); z.executemany('insert or ignore into noposes values(?)' if d.get('on') else 'delete from noposes where series_id=?',[(int(x),) for x in d['sids']]); z.commit(); z.close(); IX.refresh(True); _w.clear(); return s.out({'ok':1})
        if a=='names': return s.out(nameall(d))
        if a[:5]=='cloud':      # this can cost money, so only the Mac itself may do it, not another device on the network
            if not s.here(): raise No('Start cloud scans on the Mac itself. Other devices can only watch.',403)
            if a=='cloudsend':
                c=main(); F=[r[0] for r in c.execute("select v.file from volume v join series s on s.id=v.series_id where v.file like '%.cbz' order by s.title,v.id") if os.path.exists(os.path.join(ROOT,r[0]))]; c.close()
                if not F: raise No('Your library is empty.')
                if not cloud.start(F,0,False,lambda f:None,True): raise No('The cloud is already busy. Try again when it’s done.')
                return s.out(cloud.state())
            if a=='cloudstop': cloud.stop(str(d.get('slot',''))); return s.out(cloud.state())
            if a=='cloudconnect':
                if not cloud.connect(): raise No('uv was not found on this Mac. Open the app with start.command once, then try again.')
                return s.out(cloud.state())
            if a=='cloudseen': cloud.arrived(True); return s.out(cloud.state())
            if a=='cloudclean': cloud.tidy(); return s.out(cloud.state())
            if a=='cloudchoose':
                if not cloud.choose(str(d.get('provider')),str(d.get('card'))): raise No('That card isn’t offered.')
                cloud.check(); return s.out(cloud.state())
            if a=='cloudadd': cloud.add(lambda f:_w.clear()); return s.out(cloud.state())
            if a=='cloudstart':
                cap=float(d.get('cap',0)); again=d.get('again')
                if not 0<cap<=100: raise No('Set a spending limit between $0.10 and $100.')
                F0=picked(set(map(int,d.get('series',[]))),'cloud',again,d.get('vids')); F=[f for _,f in F0]
                if not F: raise No('The model you chose can’t improve these chapters, or they are being scanned already.')
                F0,q=once(F0,d); F=[f for _,f in F0]
                if q: return s.out(q)
                O={k['id'] for x in library() for k in x['chapters'] if kind(k)!='new'}; again=any(v in O for v,_ in F0)
                try:
                    if not cloud.start(F,cap,again,lambda f:_w.clear(),bodies=pace()['cb']=='cloud',model=pace()['cj']): raise No('A cloud scan is already running.')
                except cloud.Left as e: raise No(str(e))
                return s.out(cloud.state())
        if a=='try':
            t=re.sub(r'[^a-z0-9]','',str(d.get('token')))[:40]; return s.out(dict(id=trynew(t,os.path.join(STAGE,t))))
        if a=='trymix': return s.out(dict(id=trymix()))
        if a=='trydrop':
            t=str(d['id']); z=app(); z.execute('delete from try where id=?',(t,)); z.commit(); z.close(); shutil.rmtree(f'{CACHE}/try/{t}',ignore_errors=True) if re.fullmatch('[0-9a-f]{8}',t) else None; return s.out({'ok':1})
        if a=='now': z=app(); z.executemany('insert or ignore into now values(?,?)',[(int(f),time.time()) for f in d['figs'][:50]]); z.commit(); z.close(); worker(); return s.out({'ok':1})
        if a=='fav':
            f=int(d['fig'])
            with main(True) as c: c.execute('update figure set favorite=? where id=?',(int(bool(d['on'])),f))
            c.close(); IX.like(f,int(bool(d['on'])))
            return s.out({'ok':1})
        raise No('Not found.',404)
class S(ThreadingHTTPServer):
    daemon_threads=True; request_queue_size=64
    def handle_error(s,*a): isinstance(sys.exc_info()[1],ConnectionError) or super().handle_error(*a)      # a page that was closed, or a picture no longer needed
name=socket.gethostname().split('.')[0]; HOSTS={'localhost','127.0.0.1','::1'}; ip=None
if True:
    try: k=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); k.connect(('10.255.255.255',1)); ip=k.getsockname()[0]; k.close()
    except OSError: pass
    HOSTS|={x.lower() for x in(name,name+'.local',ip) if x}
if __name__=='__main__':
    try: srv=S(('0.0.0.0',A.port),H)
    except OSError: print(f'The app is already running. Open http://localhost:{A.port}'); webbrowser.open(f'http://localhost:{A.port}') if not A.no_open else None; sys.exit()
    A.no_open|=store.at_start(srv,[] if other_reader() else [MAIN,APPDB],not A.no_open)
    setup(); cast.tables(); collect.tables(); machine.tables(); tidy.run(); [os.remove(p) for p in glob.glob(LIB+'/*/.*.part')]; register(); relook(); shutil.rmtree(STAGE,ignore_errors=True); shutil.rmtree(CACHE+'/try',ignore_errors=True); shutil.rmtree(HERE+'/web',ignore_errors=True); a=app(); a.execute('delete from try'); a.execute("update import set state='failed',note='The app was closed while copying. Add it again.' where state='copying'"); a.commit(); w=a.execute("select (select count(*) from scan)+(select count(*) from import where state in('reading','reading3d'))+(select count(*) from now)+(select count(*) from pose3d)").fetchone()[0]; a.close(); threading.Thread(target=watchdog,daemon=True).start(); left_over(); cloud.backfill(); threading.Thread(target=cloud.recall,daemon=True).start(); nvidia(); machine.sign(cloud.card(*cloud.CARD,cloud.PRICE[cloud.CARD][1],cloud.SECOND*3600)); threading.Thread(target=lambda:machine.settle(library()),daemon=True).start(); cloud.back(lambda f:_w.clear()); collect.state()['left'] and (collect.ST.update(step='add'),collect.run()); threading.Thread(target=IX.refresh,daemon=True).start()
    worker()      # also sorts characters in anything scanned before
    print(f'\nManga pose finder is running.\n  On this Mac:  http://localhost:{A.port}'); print(f'  On your MacBook, same Wi-Fi:  http://{name}.local:{A.port}   or   http://{ip}:{A.port}'); print('Keep this window open. Press Ctrl+C to stop.\n',flush=True)
    if not A.no_open: webbrowser.open(f'http://localhost:{A.port}')
    signal.signal(signal.SIGTERM,lambda *_:sys.exit())
    if hasattr(signal,'SIGHUP'): signal.signal(signal.SIGHUP,lambda *_:sys.exit())      # the Terminal window was closed
    try: srv.serve_forever()
    except(KeyboardInterrupt,SystemExit): pass
    finally:
        if W and W.poll() is None: W.terminate()
        shutil.rmtree(CACHE+'/try',ignore_errors=True); GT['run'] and GT['run'].poll() is None and GT['run'].terminate(); on=cloud.leave(); collect.stop()
        print('Stopped. Everything is saved.'+(f' The cloud scan goes on at {on}, up to your limit. Open the app again to bring it back.' if on else ''))
