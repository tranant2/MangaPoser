"""Shared pieces: folders, databases, the page store, and the search index."""
import os,sys,json,sqlite3,threading,time,zipfile,io,re,subprocess
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path[:0]=[ROOT+'/code',ROOT+'/code/bench']
MAIN=os.environ.get('MANGA_DB',ROOT+'/mangaposer.db'); APPDB=os.environ.get('MANGA_APPDB',ROOT+'/app.db'); LIB=ROOT+'/library'; CACHE=ROOT+'/cache'; IMG=('.webp','.jpg','.jpeg','.png')
JN='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split()
def pace():
    """how hard and when this computer scans: pace full or quiet, when any, away or night"""
    try: return dict(dict(pace='full',when='any'),**json.load(open(CACHE+'/pace.json')))
    except Exception: return dict(pace='full',when='any')
def holding():
    try: f=CACHE+'/pace_now'; return open(f).read() if time.time()-os.path.getmtime(f)<40 else ''
    except OSError: return ''
_t=[0,'']
def tight():
    """a reason for the heavy work to wait before this computer runs out of memory or disk, or ''"""
    if time.time()-_t[0]<8: return _t[1]
    import shutil; w=''
    if shutil.disk_usage(ROOT).free<4e9: w='Waiting: this disk is almost full'
    elif sys.platform=='darwin':
        try: w='Waiting: this Mac is short of memory' if int(subprocess.run(['/usr/sbin/sysctl','-n','kern.memorystatus_vm_pressure_level'],capture_output=True,text=True,timeout=3).stdout)>=4 else ''
        except Exception: pass
    _t[:]=[time.time(),w]; return w
def worked(vid,place,sec,cost=0,new=False):
    """note where a chapter was scanned and how long it took. This is what the comparison on the Import page counts"""
    a=app()
    if new: a.execute('delete from work where volume_id=?',(vid,))
    a.execute("insert into work(volume_id,place,sec,cost,at,pace) values(?,?,?,?,datetime('now','localtime'),?) on conflict(volume_id) do update set sec=case when place=excluded.place then sec+excluded.sec else excluded.sec end,cost=case when place=excluded.place then cost+excluded.cost else excluded.cost end,place=excluded.place,at=excluded.at,pace=excluded.pace",(vid,place,sec,cost,os.environ.get('MANGA_PACE','full'))); a.commit(); a.close()
def main(write=False):
    c=sqlite3.connect(MAIN if write else f'file:{MAIN}?mode=ro',uri=not write,timeout=30); c.row_factory=sqlite3.Row; return c
def app():
    c=sqlite3.connect(APPDB,timeout=30); c.row_factory=sqlite3.Row; return c
def setup():
    """app.db holds only what the app itself adds: imports, your verdicts, and 3D readings waiting to move into mangaposer.db"""
    for p in(LIB,CACHE): os.makedirs(p,exist_ok=True)
    with app() as c: c.executescript('''create table if not exists work(volume_id integer primary key,place text,sec real,cost real,at text); create table if not exists import(id integer primary key,at text default current_timestamp,method text,name text,kind text,series text,volume text,chapter text,file text,volume_id int,pages int,skipped int default 0,sha text,state text,note text);
      create table if not exists review(figure_id int primary key,ok int,what text,at text default current_timestamp);
      create table if not exists pose3d(figure_id int primary key,joints text,facing int,parts3d text);
      create table if not exists now(figure_id int primary key,at real);
      create table if not exists scan(volume_id int primary key,state text,again int default 0,at real);''')
    with app() as c:
        if 'parts' not in [r[1] for r in c.execute('pragma table_info(review)')]: c.execute('alter table review add column parts text')
        c.execute('create table if not exists closer(id integer primary key,q int,a int,b int,pick int,app int,at text default current_timestamp)'); c.execute('create table if not exists try(id text primary key,state text,at real)')
    with main(True) as c:
        have=lambda t:[r[1] for r in c.execute(f'pragma table_info({t})')]
        for t,k in(('pose','parts3d text'),('pose','joint_conf text'),('figure','pose_chance real'),('volume','chapter text'),('series','title text')):
            if k.split()[0] not in have(t): c.execute(f'alter table {t} add column {k}')
        if not have('page_read'): c.execute('create table page_read(page_id integer primary key references page(id),model text,at text default current_timestamp)')
    with app() as c:
        if 'pace' not in [r[1] for r in c.execute('pragma table_info(work)')]: c.execute('alter table work add column pace text')
def other_reader():
    """is read_library.py running in Terminal? (not one started by this app)"""
    try: o=subprocess.run(['ps','-axo','pid=,command='],capture_output=True,text=True,timeout=5).stdout
    except Exception: return False
    return any('read_library.py' in l and 'python' in l.lower() and 'code/../code' not in l for l in o.splitlines())
def must_wait():
    """the 3D model needs about 3.3 GB. With under 16 GB of memory, only one copy may run, so the app waits for the Terminal scan"""
    try: m=os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')
    except (ValueError,OSError): m=0
    return m<15*10**9 and not os.environ.get('MANGA_SHARE_MEMORY') and other_reader()
def natural(s): return [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)',s)]
_z={}; _zl=threading.Lock()
def names(file):
    """page names inside a .cbz, in the order the reader uses"""
    p=os.path.join(ROOT,file); m=os.path.getmtime(p); k=_z.get(file)
    if not k or k[0]!=m: k=(m,sorted(n for n in zipfile.ZipFile(p).namelist() if n.lower().endswith(IMG))); _z[file]=k
    return k[1]
def raw(ref):
    f,_,m=ref.partition('::'); p=os.path.join(ROOT,f); return zipfile.ZipFile(p).read(m) if m else open(p,'rb').read()
def thumb(ref,w):
    """small copy of a page, kept in cache/thumbs (safe to delete)"""
    import hashlib; from PIL import Image; k=hashlib.sha1(f'{ref}|{w}'.encode()).hexdigest(); p=f'{CACHE}/thumbs/{k[:2]}/{k}.webp'
    if not os.path.exists(p): os.makedirs(os.path.dirname(p),exist_ok=True); im=Image.open(io.BytesIO(raw(ref))).convert('RGB'); im.thumbnail((w,w*4)); t=p+str(threading.get_ident()); im.save(t,'WEBP',quality=80); os.replace(t,p)
    return open(p,'rb').read()
def tags(z,b,D):
    """plain-word search tags, worked out from the joints and the 3D reading"""
    import numpy as np; z=np.asarray(z,float); h=b[3]-b[1]; v=(z[:,2]>.3)&(z[:,1]<b[3]+.03*h); down=D[:,1]
    shows='full body' if v[[9,12]].any() else 'knees up' if v[[8,11]].any() else 'waist up' if v[[7,10,3,6]].any() else 'bust'; y=int(round(np.degrees(np.arctan2(D[1,0],D[1,2]))))%360; a=min(y,360-y); face='front' if a<=50 else 'back' if a>=130 else 'side'; th=down[[7,8]]
    stance='legs not shown' if shows in('bust','waist up') else 'lying or bent over' if -D[0,1]<.45 else 'sitting or crouching' if th.max()<.62 else 'moving or kneeling' if th.min()<.62 else 'standing'
    hand=down[[3,4]]*.6+down[[5,6]]*.52; vis=[v[2] or v[3],v[5] or v[6]]; H=[q for q,k in zip(hand,vis) if k]; F=[q for q,k in zip(down[[5,6]],vis) if k]
    return dict(shows=shows,facing=y,face=face,stance=stance,arms='not shown' if not H else 'raised' if min(H)<RAISED else 'in front or bent' if max(F)<.55 else 'down')
RAISED=.1
def wide(b,W,H,k=.3):
    """the box with some of the page around it, so any picture shape can be filled without cutting the figure"""
    m=k*max(b[2]-b[0],b[3]-b[1]); return [max(0,b[0]-m),max(0,b[1]-m),min(W or b[2],b[2]+m),min(H or b[3],b[3]+m)]
def room(b,W,H): e=wide(b,W,H); w,h=max(1,b[2]-b[0]),max(1,b[3]-b[1]); return [round((b[0]-e[0])/w,3),round((b[1]-e[1])/h,3),round((e[2]-b[2])/w,3),round((e[3]-b[3])/h,3)]
TUNE=dict(depth=.5,arms=1.,legs=1.,body=1.,facing=1.,chr=0.,vary=.35)
class Index:
    """every figure with a finished reading, held in memory; new ones are added as they come in"""
    def __init__(s): s.L=threading.Lock(); s.ids=[]; s.pos={}; s.meta=[]; s.X=s.D=s.V=None; s.F=[]; s.seen=(0,0); s.at=0; s.cast=0
    def refresh(s,force=False):
        import numpy as np,final_model as fm,matcher as M; from algos import mir
        with s.L:
            if not force and time.time()-s.at<4: return
            s.at=time.time(); c=main(); a=app(); k=(a.execute("select v from kv where k='cast'").fetchone() or [0])[0]
            if k!=s.cast: s.cast=k; s.ids=[];s.pos={};s.meta=[];s.X=s.D=s.V=None;s.F=[];s.seen=(0,0)      # who is kept has changed
            nm=dict(a.execute('select w.figure_id,p.name from who w join person p on p.id=w.person where p.name is not null').fetchall()); side={r['figure_id']:(r['parts3d'],r['joints']) for r in a.execute('select * from pose3d')}; q="select f.id,f.page_id,f.x0,f.y0,f.x1,f.y1,f.favorite,p.volume_id,p.number,z.joints,z.joint_conf,t.joints tj,v.series_id,v.chapter,v.number vol,p.w,p.h,coalesce(s.title,s.name) series,ch.name chr,t.parts3d,t.id tid from figure f join pose z on z.id=(select id from pose y where y.figure_id=f.id and y.source in('sdpose','dwpose_l') order by y.source desc limit 1) %s join page p on p.id=f.page_id and coalesce(f.pose_chance,1)>=0 join volume v on v.id=p.volume_id join series s on s.id=v.series_id left join character ch on ch.id=f.character_id "
            R=c.execute(q%"join pose t on t.figure_id=f.id and t.source='sam3d_body'"+' where t.id>?',(s.seen[0],)).fetchall(); s.seen=(max([r['tid'] for r in R],default=s.seen[0]),0); R=[r for r in R if r['id'] not in s.pos]
            miss=[i for i in side if i not in s.pos and i not in {r['id'] for r in R}]
            for k in range(0,len(miss),500): R+=c.execute(q%'left join pose t on 0'+f" where f.id in({','.join(map(str,miss[k:k+500]))})").fetchall()
            c.close(); U=dict(a.execute('select figure_id,vec from who').fetchall()) if R else {}; a.close(); X=[];D=[];V=[]
            for r in R:
                b=[r['x0'],r['y0'],r['x1'],r['y1']]; z=np.c_[list(json.loads(r['joints']).values()),json.loads(r['joint_conf'])]; d=np.array(json.loads(r['parts3d'] or side[r['id']][0])); x=fm.flat(z,b); g=lambda x:M.feat(np.c_[x,1.*~np.isnan(x[:,0])]); X.append(x); D.append(d); V.append(np.frombuffer(U[r['id']],np.float16).astype(np.float32) if r['id'] in U else np.zeros(768,np.float32)); s.F.append((g(x),g(mir(x[None])[0]))); s.pos[r['id']]=len(s.ids); s.ids.append(r['id'])
                s.meta.append(dict(id=r['id'],page=r['page_id'],series=r['series'],sid=r['series_id'],vid=r['volume_id'],chapter=r['chapter'],vol=r['vol'],n=r['number'],chr=r['chr'] or nm.get(r['id']),fav=r['favorite'],ar=round((b[2]-b[0])/max(1,b[3]-b[1]),3),ex=room(b,r['w'],r['h']),j=[[round(float((q[0]-b[0])/max(1,b[2]-b[0])),2),round(float((q[1]-b[1])/max(1,b[3]-b[1])),2),i] for i,q in enumerate(z) if q[2]>.3 and b[0]<=q[0]<=b[2] and b[1]<=q[1]<=b[3]],agree=agree(z,list(json.loads(r['tj'] or side[r['id']][1]).values()),b[3]-b[1]),**tags(z,b,d)))
            if X: s.X=np.array(X) if s.X is None else np.concatenate([s.X,X]); s.D=np.array(D) if s.D is None else np.concatenate([s.D,D]); s.V=np.array(V) if s.V is None else np.concatenate([s.V,V])
    def drop(s): 
        with s.L: s.ids=[];s.pos={};s.meta=[];s.X=s.D=s.V=None;s.F=[];s.seen=(0,0);s.at=0
    def rank(s,x,d,keep=None,skip=None,T=None,v=None):
        """every figure, best first: [(pose match, position, mirrored, rank score)]. T holds the Tune sliders, v is what the character looks like"""
        import numpy as np,final_model as fm,matcher as M; from bench import part_dist,MP,WT; from algos import mir
        T={**TUNE,**(T or {})}; k=np.array([T['body'],T['facing'],T['body']]+[T['arms']]*4+[T['legs']]*4); wt=WT*k; W0=dict(M.W0); [W0.__setitem__(g,W0[g]*T[t]) for g,t in(('torso','body'),('head','body'),('facing','facing'),('uparm','arms'),('forearm','arms'),('thigh','legs'),('shin','legs'))]; z=sum(W0.values())
        if wt.sum()<=0 or z<=0: wt=WT; W0=dict(M.W0); z=1
        wt=wt/wt.sum(); W0={g:w/z*sum(M.W0.values()) for g,w in W0.items()}; a3=T['depth']
        with s.L:
            J=np.array([j for j in range(len(s.ids)) if s.ids[j]!=skip and (keep is None or keep(s.meta[j]))],int)
            if not len(J): return []
            x=np.asarray(x,float)[None]; D=np.asarray(d,float)[None]; W=fm.weights(s.X[J]); w=fm.weights(x); e=part_dist(D,w,s.D[J],W,w=wt)[0][0]; dm=part_dist(D,w,s.D[J][:,MP]*[-1,1,1],W[:,MP],w=wt)[0][0]+.02; fl=dm<e; e=np.minimum(e,dm); p=M.feat(np.c_[x[0],1.*~np.isnan(x[0][:,0])]); m3,mf=fm.CFG['median_3d'],fm.CFG['median_flat']; r=np.full(len(J),mf*1.5)
            ch=np.clip((.55-(1-s.V[J]@v))/.35,0,1)*(np.abs(s.V[J]).sum(1)>0) if v is not None and T['chr'] else np.zeros(len(J)); g0=100*(1-a3*e/m3-(1-a3)*.5)+50*T['chr']*ch
            if a3<1:
                for k in np.argsort(-g0)[:2500]: a,b=s.F[J[k]]; r[k]=min(M._d(p,a,W0),M._d(p,b,W0)+.02) if p and a else 1.
            g=100*(1-a3*e/m3-(1-a3)*r/mf); q=g+50*T['chr']*ch; o=np.argsort(-q); return [(float(g[k]),int(J[k]),bool(fl[k]),float(q[k])) for k in o]
    def spread(s,R,vary,top=400):
        """keep good matches first, but hold back pictures that repeat what is already shown: same pose, same character, same page"""
        import numpy as np,final_model as fm; from bench import part_dist,MP
        if vary<=0 or len(R)<4: return R
        with s.L:
            A=R[:top]; J=np.array([r[1] for r in A]); D=s.D[J]; W=fm.weights(s.X[J]); d=np.minimum(part_dist(D,W,D,W)[0],part_dist(D,W,D[:,MP]*[-1,1,1],W[:,MP])[0]); po=np.clip(1-d/(.6*fm.CFG['median_3d']),0,1); V=s.V[J]; ch=np.clip((.45-(1-V@V.T))/.3,0,1); pg=np.array([s.meta[j]['page'] for j in J]); same=.45*po+.4*ch+.35*(pg[:,None]==pg[None]); q=np.array([r[3] for r in A]); q=(q-q.min())/max(1e-6,q.max()-q.min()) if q.max()>q.min() else q*0
        left=np.ones(len(A),bool); hit=np.zeros(len(A)); out=[]
        for _ in A: v=np.where(left,q-1.1*vary*hit,-9); k=int(v.argmax()); left[k]=False; out.append(k); hit=np.maximum(hit*.985,same[k])
        i,n=0,6; Z=[]
        while i<len(out): Z+=sorted(out[i:i+n],key=lambda k:-A[k][3]); i+=n; n=min(60,int(n*1.6))      # inside each ring the closest match still comes first
        return [A[k] for k in Z]+R[top:]
    def items(s,R): return [dict(s.meta[j],match=max(0,round(v)),flip=f) for v,j,f,_ in R]
    def similar(s,fid,keep=None,n=24): return s.items(s.rank(s.X[s.pos[fid]],s.D[s.pos[fid]],keep,fid)[:n]) if fid in s.pos else []
def flat_from(D):
    """joints on paper for a 3D pose, so a drawn pose button can be matched like any figure"""
    import numpy as np; from bench import BASE; D=np.asarray(D,float); X=np.zeros((13,2)); L=np.cross(D[0]*[1,-1,1],D[1]*[1,-1,1])*[1,-1,1]; l=lambda v:v[:2]; N=l(D[0])*BASE['torso']; X[0]=N+l(D[2])*BASE['hd']
    for g,(i,k) in((-1,(1,0)),(1,(4,1))): X[i]=N+g*l(L)*BASE['sw']; X[i+1]=X[i]+l(D[3+k])*BASE['ua']; X[i+2]=X[i+1]+l(D[5+k])*BASE['fa']; h=i+6; X[h]=g*l(L)*BASE['hw']; X[h+1]=X[h]+l(D[7+k])*BASE['th']; X[h+2]=X[h+1]+l(D[9+k])*BASE['sh']
    return X/3.1
IX=Index()
def agree(z,k,h):
    """how closely the 3D body lands on the joints read from the drawing, 0-100"""
    import numpy as np; z=np.asarray(z,float); m=z[:,2]>.3; m=m if m.any() else m|True; return int(round(100*np.clip(1-np.linalg.norm(z[m,:2]-np.asarray(k)[m],axis=1).mean()/h/.15,0,1)))
