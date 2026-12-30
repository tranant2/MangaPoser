"""Shared pieces: folders, databases, the page store, and the search index."""
import os,sys,json,sqlite3,threading,time,zipfile,io,re,subprocess,store
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path[:0]=[ROOT+'/code',ROOT+'/code/bench']
MAIN=os.environ.get('MANGA_DB',ROOT+'/mangaposer.db'); APPDB=os.environ.get('MANGA_APPDB',ROOT+'/app.db'); LIB=ROOT+'/library'; CACHE=ROOT+'/cache'; IMG=('.webp','.jpg','.jpeg','.png')
JN='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split()
def pace():
    """how hard and when this computer scans: pace full or quiet, when any, away or night, and paused if you pressed Pause.
    The steps here: find (figures and joints), covers (the second finder), who (characters), body (3D). In the cloud: cj, which model reads the joints, and cb, where the 3D bodies are fitted"""
    d=dict(pace='full',when='any',find=True,covers=True,who=True,body=True,cj='sdpose',cb='cloud')
    try: return {**d,**json.load(open(CACHE+'/pace.json'))}
    except Exception: return d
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
def main(write=False): return store.connect(MAIN,write)
def app(): return store.connect(APPDB)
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
        store.ready_main(c)
    with app() as c:
        c.execute('create table if not exists noposes(series_id integer primary key)')      # series you don't want poses from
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
TUNE=dict(depth=.65,arms=1.,legs=1.,body=1.,facing=1.,chr=0.,vary=.35)
# ---------- the search
SHOWS=['bust','waist up','knees up','full body']; FACES=['front','side','back']; STANCES=['legs not shown','lying or bent over','sitting or crouching','moving or kneeling','standing']; ARMS=['not shown','raised','in front or bent','down']
COLS=dict(id='i4',page='i4',vid='i4',n='i4',w='i4',h='i4',cid='i4',person='i4',fav='i1',agree='i2',yaw='i2',shows='i1',face='i1',stance='i1',arms='i1',vis='i2',on='?',box=('f8',4),z=('i4',(13,2)),c=('i2',13),d=('i2',33))      # about 270 bytes a figure
EXACT=2500; FAR=5000      # the closest get the finer second comparison; how many are put in order straight away
class Keep:
    """which figures may show up. mask() answers for all at once, a call answers for one"""
    def __init__(s,face=None,stance=None,shows=None,arms=None,sid=None,chr=None,fav=None,weak=None,full=None,**_): s.k={k:v for k,v in(('face',face),('stance',stance),('shows',shows),('arms',arms)) if v}; s.sid,s.chr,s.fav,s.weak,s.full=sid,chr,fav,weak,full
    def __call__(s,m): return bool(m['sid'] not in IX.hid and (s.weak or m['agree']>=30) and all(m[k]==v for k,v in s.k.items()) and(not s.sid or str(m['sid'])==s.sid) and(not s.chr or m['chr']==s.chr) and(not s.fav or m['fav']) and(not s.full or m['shows']!='bust'))
    def mask(s,ix,A,n):
        import numpy as np; o=A['on'][:n]&~ix.hidden(n)
        if not s.weak: o&=A['agree'][:n]>=30
        for k,v in s.k.items(): L=dict(face=FACES,stance=STANCES,shows=SHOWS,arms=ARMS)[k]; o&=A[k][:n]==(L.index(v) if v in L else -1)
        if s.sid: o&=np.isin(A['vid'][:n],[v for v,r in ix.vol.items() if str(r[0])==s.sid])
        if s.chr: c=A['cid'][:n]; o&=np.isin(c,[i for i,t in ix.char.items() if t==s.chr])|~np.isin(c,[i for i,t in ix.char.items() if t])&np.isin(A['person'][:n],[i for i,t in ix.who.items() if t==s.chr])
        if s.fav: o&=A['fav'][:n]!=0
        if s.full: o&=A['shows'][:n]>0
        return o
class Ranked:
    """all matches, best first, as (pose match, position, mirrored, rank score). Only the first few thousand are put in order at once, the rest when somebody scrolls that far"""
    def __init__(s,J,g,f,q,last=False):
        import numpy as np; n=len(J); s.L=threading.Lock(); s.far=None; o=np.arange(n)
        if n>FAR: t=np.partition(q,n-FAR)[n-FAR]; a=q>=t; o=np.flatnonzero(a); k=np.flatnonzero(~a); s.far=[J[k].astype('i4'),g[k].astype('f4'),f[k],q[k].astype('f4') if q is not g else None]; s.last=last
        o=s.order(q[o],last,o); s.top=[J[o],g[o],f[o],q[o]]; s.n=n
    @staticmethod
    def order(q,last,o):      # equals stay in the order of the library, or the other way round
        import numpy as np; return o[np.argsort(-q,kind='stable')] if not last else o[::-1][np.argsort(-q[::-1],kind='stable')]
    def __len__(s): return s.n
    def __getitem__(s,k):
        import numpy as np
        if not isinstance(k,slice): return s[k:k+1][0]
        a,b,_=k.indices(s.n); m=len(s.top[0]); O=[x[a:min(b,m)] for x in s.top]
        if b>m:
            with s.L:
                if s.far is not None: J,g,f,q=s.far; o=s.order(g if q is None else q,s.last,np.arange(len(J))); s.rest=[J[o],g[o],f[o],(g if q is None else q)[o]]; s.far=None
            O=[np.concatenate([x,y[max(0,a-m):b-m]]) for x,y in zip(O,s.rest)]
        return list(zip(O[1].tolist(),O[0].tolist(),O[2].tolist(),O[3].tolist()))
class Rows:
    """IX.meta: what the page shows of a figure, made when it is asked for. Good for a few. To go through all, IX.at() is a thousand times faster. A figure that is gone has agree -1"""
    def __init__(s,ix): s.ix=ix
    def __len__(s): return s.ix.n
    def __getitem__(s,i):
        if not 0<=i<s.ix.n: raise IndexError(i)
        return s.ix.card(i)
class Old:
    """IX.ids, IX.pos, IX.X and IX.D as they used to be: read only, made when asked for"""
    def __init__(s,n,at,has=None,every=None): s.n,s.at,s.has,s.every=n,at,has,every
    def __len__(s): return s.n()
    def __getitem__(s,k): return s.at(k)
    def __contains__(s,k): return s.has(k) is not None
    def get(s,k,d=None): v=s.has(k); return d if v is None else v
    def __iter__(s): return iter(s.every())
_pool=None; _fl=threading.Lock()
def spread_out(f,n,size=16384):
    """f(from,to) over n rows, in pieces, on a few cores"""
    global _pool
    if n<=size: f(0,n); return
    if _pool is None: from concurrent.futures import ThreadPoolExecutor; _pool=ThreadPoolExecutor(min(6,os.cpu_count() or 2))
    list(_pool.map(lambda a:f(a,min(n,a+size)),range(0,n,size)))
class Index:
    """every figure with a finished reading, held in memory in plain columns. It is filled in the background when the app starts. After that the databases
    keep a list of figures that changed (table news), and only those are read again. A figure keeps its position for as long as the app runs"""
    def __init__(s): s.L=threading.Lock(); s.n=0; s.live=0; s.A={}; s.last=0; s.ver=0; s.liked=0; s.ready=False; s.dbs=None; s.where=None; s.vol={}; s.hid=set(); s.title={}; s.char={}; s.who={}; s.V=s.Vs=None; s.meta=Rows(s); s.filling=None; s.kept=None; one=lambda k:lambda i:s.pose([i])[k][0] if not hasattr(i,'__len__') else s.pose(i)[k]; s.X,s.D=Old(lambda:s.n,one(0)),Old(lambda:s.n,one(1)); s.ids=Old(lambda:s.live,lambda i:s.A['id'][i].tolist(),None,lambda:s.A['id'][:s.n].tolist() if s.n else []); s.pos=Old(lambda:s.live,lambda f:int(s.spot([f])[0]),s.find)
    def __len__(s): return s.live
    # ---------- filling
    def room(s,n):
        import numpy as np; have=len(s.A['id']) if s.A else 0
        if n<=have: return
        new=max(n,int(have*1.25)+1000); A={}
        for k,t in COLS.items():
            t,sh=t if isinstance(t,tuple) else (t,()); a=np.zeros((new,*(sh if isinstance(sh,tuple) else (sh,))),t)
            if have: a[:s.n]=s.A[k][:s.n]
            A[k]=a
        s.A=A
        if s.V is not None: V=np.zeros((new,768),np.int8); V[:s.n]=s.V[:s.n]; Vs=np.zeros(new,'f4'); Vs[:s.n]=s.Vs[:s.n]; s.V,s.Vs=V,Vs
    def spot(s,ids):
        """figure ids -> positions, -1 for unknown"""
        import numpy as np; ids=np.asarray(ids,np.int64).reshape(-1)
        if s.where is None or not len(ids): return np.full(len(ids),-1)
        W=s.where; return np.where((ids>=0)&(ids<len(W)),W[np.clip(ids,0,len(W)-1)],-1)
    def find(s,fid):
        """position of a figure that can be searched, or None"""
        i=int(s.spot([fid])[0]); return i if i>=0 and s.A['on'][i] else None
    def read(s,c,where,arg,side):
        """rows of the database -> columns"""
        import numpy as np; R=c.execute("select f.id,f.page_id,p.volume_id,p.number,p.w,p.h,f.character_id,f.favorite,f.x0,f.y0,f.x1,f.y1,z.joints,z.joint_conf,t.joints,t.parts3d from figure f join page p on p.id=f.page_id join pose z on z.id=(select id from pose y where y.figure_id=f.id and y.source in('sdpose','dwpose_l') order by y.source desc limit 1) and z.joint_conf is not null left join pose t on t.figure_id=f.id and t.source='sam3d_body' where coalesce(f.pose_chance,1)>=0 and "+where,arg).fetchall()
        R=[tuple(r) if r[15] is not None else (*tuple(r)[:14],*side[r[0]]) for r in R if (r[15] is not None or r[0] in side) and r[2] in s.vol]
        if not R: return None
        C=list(zip(*R)); m=len(R)
        def num(L,size,t,f,k): return np.frombuffer(b''.join(L),t).astype('i4') if all(isinstance(b,bytes) and len(b)==size for b in L) else np.rint(np.array([f(b) for b in L],float)*k).astype('i4')
        z=num(C[12],52,'<i2',store.joints,10).reshape(m,13,2); cf=num(C[13],13,'u1',store.conf,100).reshape(m,13); k=num(C[14],52,'<i2',store.joints,10).reshape(m,13,2)/10; d=num(C[15],66,'<i2',store.parts,1000).reshape(m,33); B=np.array(C[8:12],float).T; g=lambda i:np.array([x or 0 for x in C[i]],'i4')
        return dict(id=g(0),page=g(1),vid=g(2),n=np.array([-1 if x is None else x for x in C[3]],'i4'),w=g(4),h=g(5),cid=g(6),fav=g(7),box=B,z=z,c=cf,d=d,on=np.ones(m,bool),**looks(z/10,cf/100,k,B,d.reshape(m,11,3)/1000))
    def put(s,N):
        """new figures at the end, known ones in their own place"""
        import numpy as np; i=s.spot(N['id']); new=i<0; k=int(new.sum()); s.room(s.n+k); i[new]=np.arange(s.n,s.n+k); s.live+=int((~s.A['on'][i]).sum())
        for c,v in N.items(): s.A[c][i]=v
        top=int(N['id'].max())+1
        if s.where is None or top>len(s.where): W=np.full(int(top*1.1)+1000,-1,'i4'); W[:0 if s.where is None else len(s.where)]=s.where if s.where is not None else 0; s.where=W
        s.where[N['id']]=i; s.n+=k; s.ver+=1
    def hidden(s,n):
        """which figures belong to a series you left out, in the library"""
        import numpy as np; return np.isin(s.A['vid'][:n],[v for v,r in s.vol.items() if r[0] in s.hid]) if s.hid else np.zeros(n,bool)
    def names(s,c,a):
        s.hid={r[0] for r in a.execute('select series_id from noposes')}
        s.title=dict(c.execute('select id,coalesce(title,name) from series').fetchall()); s.vol={r[0]:tuple(r)[1:] for r in c.execute('select id,series_id,chapter,number from volume')}; s.char=dict(c.execute('select id,name from character').fetchall()); s.who=dict(a.execute('select id,name from person where name is not null').fetchall())
    def side(s,a,ids=None): return {r[0]:(r[1],r[2]) for r in a.execute('select figure_id,joints,parts3d from pose3d'+('' if ids is None else f" where figure_id in({','.join(map(str,ids))})"))}
    def eyes(s,R):
        """what the characters look like, one byte a number. Only for the order of thousands: the best matches are compared with the full numbers"""
        import numpy as np; i=s.spot([r[0] for r in R]); k=np.flatnonzero(i>=0)
        if len(k): V=store.vecs([R[j][1] for j in k]); m=np.abs(V).max(1)/127; s.V[i[k]]=np.rint(V/np.maximum(m,1e-12)[:,None]); s.Vs[i[k]]=m
    def start(s,c,a):
        """everything, in pieces, so searching works after the first one"""
        import numpy as np; s.n=s.live=0; s.A={}; s.where=None; s.seen=[k.execute('select coalesce(max(n),0) from news').fetchone()[0] for k in(c,a)]; s.trim=sum(s.seen); s.names(c,a); S=s.side(a); n=c.execute("select count(*) from pose where source='sam3d_body'").fetchone()[0]+len(S); top,end=[c.execute(f'select coalesce(max(id),0) from {t}').fetchone()[0] for t in('figure','pose')]; s.room(int(n*1.02)+64); x=0
        P=np.array(a.execute('select figure_id,person from who where person is not null').fetchall(),'i4').reshape(-1,2); W=np.zeros(max(top,int(P[:,0].max()) if len(P) else 0)+1,'i4'); W[P[:,0]]=P[:,1]
        while x<end:      # in the order they were read, so the same seed gives the same wall tomorrow
            N=s.read(c,'t.id>? and t.id<=? order by t.id',(x,x+8000),S); x+=8000
            if N: N['person']=W[N['id']]; s.put(N)
        L=sorted(i for i,p in zip(S,s.spot(list(S))) if p<0)
        for k in range(0,len(L),500):
            N=s.read(c,f"f.id in({','.join(map(str,L[k:k+500]))})",(),S)
            if N: N['person']=W[N['id']]; s.put(N)
        s.ready=True; s.ver+=1; s.V=np.zeros((len(s.A['id']),768),np.int8); s.Vs=np.zeros(len(s.A['id']),'f4'); x=-1
        while True:
            R=a.execute('select figure_id,vec from who where figure_id>? order by 1 limit 2000',(x,)).fetchall()
            if not R: break
            s.eyes(R); x=R[-1][0]
        s.ver+=1
    def news(s,c,a):
        """figures that changed since last time"""
        I=set()
        for k,(d,old) in enumerate(zip((c,a),s.seen)):
            R=d.execute('select n,figure_id from news where n>? order by n',(old,)).fetchall(); I|={r[1] for r in R}
            if R: s.seen[k]=R[-1][0]
        was=(s.title,s.vol,s.char,s.who,s.hid); s.names(c,a); s.ver+=was!=(s.title,s.vol,s.char,s.who,s.hid); I=sorted(i for i in I if i)
        for k in range(0,len(I),500):
            B=I[k:k+500]; q=f"({','.join(map(str,B))})"; N=s.read(c,'f.id in'+q,(),s.side(a,B)); R=a.execute('select figure_id,vec,person from who where figure_id in'+q).fetchall(); W={r[0]:r[2] or 0 for r in R}
            if N: N['person']=[W.get(int(i),0) for i in N['id']]; s.put(N)
            here=set(N['id'].tolist()) if N else set(); G=[int(i) for f,i in zip(B,s.spot(B)) if f not in here and i>=0 and s.A['on'][i]]
            if G: s.A['on'][G]=False; s.live-=len(G); s.ver+=1
            R and s.eyes(R)
        if sum(s.seen)>s.trim+200000:      # a very long scan: the list itself must not grow for ever
            for p,x in zip((MAIN,APPDB),s.seen): d=store.connect(p); d.execute('delete from news where n<=?',(x,)); d.commit(); d.close()
            s.trim=sum(s.seen)
    def fill(s):
        with s.L:
            try:
                D=[sqlite3.connect(f'file:{p}?mode=ro',uri=True,timeout=30,check_same_thread=False) for p in map(store.urllib.parse.quote,(MAIN,APPDB))]; s.was=[d.execute('pragma data_version').fetchone()[0] for d in D]; s.dbs=D; s.start(*D)
            except Exception as e: import traceback; traceback.print_exc()
    def refresh(s,force=False):
        """take in what changed. The first time, wait a moment for the background to read everything, and go on with what is there when that takes longer"""
        if not s.ready:
            with _fl:
                if not(s.filling and s.filling.is_alive()): s.filling=threading.Thread(target=s.fill,daemon=True); s.began=time.time(); s.filling.start()
            while not s.ready and s.filling.is_alive() and (not s.n or time.time()-s.began<2.5): time.sleep(.02)
            return
        if not s.L.acquire(blocking=force): return
        try:
            if force or time.time()-s.last>=4:
                v=[d.execute('pragma data_version').fetchone()[0] for d in s.dbs]      # changes when anybody else has written something
                if v!=s.was: s.news(*s.dbs); s.was=v
                s.last=time.time()
        except sqlite3.OperationalError as e: print('search:',e,flush=True)
        finally: s.L.release()
    def drop(s): s.last=0
    def like(s,fid,on):
        i=s.find(fid)
        if i is not None: s.A['fav'][i]=on; s.liked+=1
    # ---------- looking things up
    def pose(s,J):
        """joints divided by figure height, unsure ones NaN (as in final_model.flat), and the 11 directions"""
        import numpy as np; A=s.A; z=A['z'][J]/10; b=A['box'][J]; m=A['c'][J]/100>.3; m[~(m[:,1]&m[:,4])]=True; return np.where(m[...,None],z/(b[:,3]-b[:,1])[:,None,None],np.nan),A['d'][J].reshape(-1,11,3)/1000
    def looks(s,J):
        """what the character looks like, with the full numbers"""
        import numpy as np; ids=s.A['id'][J].tolist(); a=app(); G={}
        for k in range(0,len(ids),900): G.update(a.execute(f"select figure_id,vec from who where figure_id in({','.join(map(str,ids[k:k+900]))})").fetchall())
        a.close(); return store.vecs([G.get(i) for i in ids])
    def at(s,keep=None):
        """positions of the figures that may show up. keep: a Keep, a list of figure ids, or any function of a card (slow)"""
        import numpy as np; n=s.n; A=s.A
        if not n: return np.zeros(0,int)
        if isinstance(keep,Keep): return np.flatnonzero(keep.mask(s,A,n))
        if callable(keep): return np.array([i for i in range(n) if A['on'][i] and keep(s.card(i))],int)
        if keep is None: return np.flatnonzero(A['on'][:n]&~s.hidden(n))
        J=s.spot(keep); J=J[J>=0]; return np.unique(J[A['on'][J]])
    def odd(s,n=200):
        """cards of weak fits and of rare poses, picked at random"""
        import numpy as np,random; J=s.at(); A=s.A; g=lambda m:[s.card(int(i)) for i in random.sample(J[m].tolist(),min(n,int(m.sum())))]
        if not len(J): return [],[]
        return g(A['agree'][J]<30),g(np.isin(A['stance'][J],[1,3])|(A['face'][J]==2)|(A['arms'][J]==1))
    def people(s):
        """names of the characters that are in the search"""
        import numpy as np; n=s.n
        if not n: return []
        on=s.A['on'][:n]&~s.hidden(n); C=s.A['cid'][:n][on]; P=s.A['person'][:n][on & ~np.isin(s.A['cid'][:n],[i for i,t in s.char.items() if t])]; return sorted({s.char[i] for i in np.unique(C).tolist() if s.char.get(i)}|{s.who[i] for i in np.unique(P).tolist() if i in s.who})
    def card(s,i):
        A=s.A; g=lambda k:A[k][i].item(); b=A['box'][i].tolist(); z=[(x/10,y/10,c/100) for (x,y),c in zip(A['z'][i].tolist(),A['c'][i].tolist())]; v=s.vol.get(g('vid'),(None,None,None)); n=g('n'); x=lambda q,o,w:round(float((q-o)/max(1,w)),2)
        return dict(id=g('id'),page=g('page'),series=s.title.get(v[0]),sid=v[0],vid=g('vid'),chapter=v[1],vol=v[2],n=None if n<0 else n,chr=s.char.get(g('cid')) or s.who.get(g('person')),fav=g('fav'),ar=round((b[2]-b[0])/max(1,b[3]-b[1]),3),ex=room(b,g('w'),g('h')),j=[[x(q[0],b[0],b[2]-b[0]),x(q[1],b[1],b[3]-b[1]),k] for k,q in enumerate(z) if q[2]>.3 and b[0]<=q[0]<=b[2] and b[1]<=q[1]<=b[3]],agree=g('agree') if g('on') else -1,shows=SHOWS[g('shows')],facing=g('yaw'),face=FACES[g('face')],stance=STANCES[g('stance')],arms=ARMS[g('arms')])
    # ---------- ranking
    def rank(s,x,d,keep=None,skip=None,T=None,v=None):
        """every figure, best first. T holds the Tune sliders, v is what the character looks like. All figures are compared by their 3D directions,
        and the best of them again with exact numbers and with the joints on paper"""
        import numpy as np,final_model as fm,matcher as M; from bench import part_dist,part_vis,MP,WT
        T={**TUNE,**(T or {})}; k=np.array([T['body'],T['facing'],T['body']]+[T['arms']]*4+[T['legs']]*4); wt=WT*k; W0=dict(M.W0); [W0.__setitem__(g,W0[g]*T[t]) for g,t in(('torso','body'),('head','body'),('facing','facing'),('uparm','arms'),('forearm','arms'),('thigh','legs'),('shin','legs'))]; z=sum(W0.values())
        if wt.sum()<=0 or z<=0: wt=WT; W0=dict(M.W0); z=1
        wt=wt/wt.sum(); W0={g:w/z*sum(M.W0.values()) for g,w in W0.items()}; a3=T['depth']; J=s.at(keep)
        if skip is not None: J=J[s.A['id'][J]!=skip]
        N=len(J)
        if not N: return Ranked(J,np.zeros(0),np.zeros(0,bool),np.zeros(0))
        A=s.A; x=np.asarray(x,float)[None]; D=np.asarray(d,float)[None]; w=fm.weights(x); m3,mf=fm.CFG['median_3d'],fm.CFG['median_flat']; e=np.empty(N,'f4'); fl=np.empty(N,bool); look=v is not None and bool(T['chr']) and s.V is not None; ch=np.zeros(N,'f4') if look else None; C=s.alike(v) if look else None
        near=lambda c:np.clip((.55-(1-c))/.35,0,1)
        q=np.zeros((33,22),'f4')      # one matrix gives the 11 angles, and the 11 of the mirrored pose
        for p in range(11): q[3*p:3*p+3,p]=D[0,p]/1000; q[3*MP[p]:3*MP[p]+3,11+p]=D[0,p]*[-1,1,1]/1000
        bit=(np.arange(2048)[:,None]>>np.arange(11)&1)>0; seen=np.where(bit,1.,.05); t1=wt*np.sqrt(w[0]*seen); t2=wt*np.sqrt(w[0]*seen[:,MP]); tab=np.concatenate([t1/np.maximum(t1.sum(1),1e-9)[:,None],t2/np.maximum(t2.sum(1),1e-9)[:,None]],1).astype('f4'); lo,hi=np.float32(np.cos(np.radians(90))),np.float32(np.cos(np.radians(10))); r1,r0=np.float32(np.degrees(1)/80),np.float32(10/80)
        def part(a,b):
            j=J[a:b]; c=A['d'][j].astype('f4')@q; np.clip(c,lo,hi,out=c); np.arccos(c,out=c); c*=r1; c-=r0; c*=tab[A['vis'][j]]; o=c[:,:11].sum(1); m=c[:,11:].sum(1)+np.float32(.02); f=m<o; fl[a:b]=f; e[a:b]=np.where(f,m,o)
            if look: ch[a:b]=near(C[j])*(C[j]>-9)
        spread_out(part,N); g=100*(1-a3*e.astype(float)/m3-(1-a3)*1.5); q=g+50*T['chr']*ch if look else g; n=min(N,EXACT+(700 if look else 300)); K=np.sort(np.argpartition(1e-6*e-q,n-1)[:n]) if n<N else np.arange(N); j=J[K]
        X,Y=s.pose(j); W=fm.weights(X); u=part_dist(D,w,Y,W,w=wt)[0][0]; m=part_dist(D,w,Y[:,MP]*[-1,1,1],W[:,MP],w=wt)[0][0]+.02; fl[K]=m<u; u=np.minimum(u,m); r=np.full(len(K),mf*1.5); h=np.zeros(len(K))
        if look: Z=s.looks(j); h=near(Z@v)*(np.abs(Z).sum(1)>0)
        g0=100*(1-a3*u/m3-(1-a3)*.5)+50*T['chr']*h
        if a3<1:      # equals (all of them, when the 3D slider is at zero) go by their 3D distance
            b=np.argsort(1e-6*u-g0,kind='stable')[:EXACT]; F=feats(X[b]); G=feats(X[b][:,MJ]*[-1,1]); p=feats(x); r[b]=np.minimum(apart(p,F,W0),apart(p,G,W0)+.02)
        g[K]=100*(1-a3*u/m3-(1-a3)*r/mf)
        if look: q=q.copy(); q[K]=g[K]+50*T['chr']*h
        return Ranked(J,g,fl,q)
    def alike(s,v):
        """how much everyone looks like v, -9 for unknown. Kept, so moving a slider doesn't work it out again"""
        import numpy as np; k=(s.ver,v.tobytes()); h=s.kept
        if h and h[0]==k: return h[1]
        V,Vs,n=s.V,s.Vs,s.n; o=np.empty(n,'f4')
        def part(a,b):
            for i in range(a,b,512): e=min(b,i+512); o[i:e]=np.where(Vs[i:e]>0,(V[i:e].astype('f4')@v)*Vs[i:e],-9)
        spread_out(part,n); s.kept=(k,o); return o
    def near(s,i,keep=None,T=None,look=False): X,D=s.pose([i]); return s.rank(X[0],D[0],keep,int(s.A['id'][i]),T,s.looks([i])[0] if look else None)
    def first(s,keep,seed):
        """without a pose in the middle: the clearest and fullest figures first, with some chance in it"""
        import numpy as np,random; J=s.at(keep)
        if not len(J): return Ranked(J,np.zeros(0),np.zeros(0,bool),np.zeros(0))
        st=random.Random(seed).getstate()[1]; r=np.random.RandomState(); r.set_state(('MT19937',np.array(st[:-1],np.uint32),st[-1])); A=s.A; q=A['agree'][J]/100+.7*np.array([0,.5,.8,1])[A['shows'][J]]+.5*(A['fav'][J]!=0)+.5*r.random_sample(len(J)); return Ranked(J,q,np.zeros(len(J),bool),q,True)
    def spread(s,R,vary,top=400):
        """keep good matches first, but hold back pictures that repeat what is already shown: same pose, same character, same page"""
        import numpy as np,final_model as fm; from bench import MP
        if vary<=0 or len(R)<4: return R
        J=R.top[0][:top]; q=R.top[3][:top]; X,D=s.pose(J); W=fm.weights(X); d=np.minimum(all_pairs(D,W,D,W),all_pairs(D,W,D[:,MP]*[-1,1,1],W[:,MP])); po=np.clip(1-d/(.6*fm.CFG['median_3d']),0,1); V=s.looks(J); ch=np.clip((.45-(1-V@V.T))/.3,0,1); pg=s.A['page'][J]; same=.45*po+.4*ch+.35*(pg[:,None]==pg[None]); g=q; q=(q-q.min())/max(1e-6,q.max()-q.min()) if q.max()>q.min() else q*0
        left=np.ones(len(J),bool); hit=np.zeros(len(J)); out=[]
        for _ in J: v=np.where(left,q-1.1*vary*hit,-9); k=int(v.argmax()); left[k]=False; out.append(k); hit=np.maximum(hit*.985,same[k])
        i,n=0,6; Z=[]
        while i<len(out): Z+=sorted(out[i:i+n],key=lambda k:-g[k]); i+=n; n=min(60,int(n*1.6))      # inside each ring the closest match still comes first
        R.top=[np.concatenate([c[Z],c[len(Z):]]) for c in R.top]; return R
    def items(s,R): return [dict(s.card(j),match=max(0,round(v)),flip=f) for v,j,f,_ in R if s.A['on'][j]]
    def similar(s,fid,keep=None,n=24): i=s.find(fid); return s.items(s.near(i,keep)[:n]) if i is not None else []
MJ=[0,4,5,6,1,2,3,10,11,12,7,8,9]
def looks(z,c,k,B,D):
    """tags() and agree() for many figures at once, and which of the 11 parts are drawn"""
    import numpy as np; from bench import part_vis; H=B[:,3]-B[:,1]; m=c>.3; q=m.copy(); q[~m.any(1)]=True; t=np.where(q,np.linalg.norm(z-k,axis=2),0).sum(1)/q.sum(1); ag=np.rint(100*np.clip(1-t/H/.15,0,1)).astype(int); v=m&(z[...,1]<(B[:,3]+.03*H)[:,None]); down=D[...,1]; any_=lambda *i:v[:,i].any(1)
    shows=np.select([any_(9,12),any_(8,11),any_(7,10,3,6)],[3,2,1],0); y=np.rint(np.degrees(np.arctan2(D[:,1,0],D[:,1,2]))).astype(int)%360; a=np.minimum(y,360-y); th=down[:,7:9]; hand=down[:,3:5]*.6+down[:,5:7]*.52; w=np.stack([any_(2,3),any_(5,6)],1)
    stance=np.select([shows<2,-D[:,0,1]<.45,th.max(1)<.62,th.min(1)<.62],[0,1,2,3],4); arms=np.select([~w.any(1),np.where(w,hand,9).min(1)<RAISED,np.where(w,down[:,5:7],-9).max(1)<.55],[0,1,2],3); u=m.copy(); u[~(m[:,1]&m[:,4])]=True; return dict(agree=ag,shows=shows,yaw=y,face=np.where(a<=50,0,np.where(a>=130,2,1)),stance=stance,arms=arms,vis=(part_vis(u)>0)@(1<<np.arange(11)))
def all_pairs(A,ca,B,cb):
    """bench.part_dist for every pair of two lists, part by part, which is a few times faster"""
    import numpy as np; from bench import WT; a,b=(np.sqrt(ca)*WT).astype('f4'),np.sqrt(cb).astype('f4'); A,B=A.astype('f4'),B.astype('f4'); lo,hi=np.cos(np.radians([90,10])).astype('f4'); num=np.zeros((len(A),len(B)),'f4')
    for p in range(11): c=A[:,p]@B[:,p].T; np.clip(c,lo,hi,out=c); np.arccos(c,out=c); c*=np.float32(np.degrees(1)/80); c-=np.float32(.125); c*=a[:,p:p+1]; c*=b[:,p]; num+=c
    return num/np.maximum(a@b.T,1e-9)
def feats(X):
    """matcher.feat for many figures at once: X [n,13,2], NaN = not visible"""
    import numpy as np; from matcher import J,LIMB
    with np.errstate(invalid='ignore',divide='ignore'):
        c=(~np.isnan(X[...,0])).astype(float); g=lambda n:X[:,J[n]]; cf=lambda *n:np.min([c[:,J[x]] for x in n],0); L=lambda v:np.sqrt((v*v).sum(1)); ang=lambda a,b:np.degrees(np.arctan2(b[:,1]-a[:,1],b[:,0]-a[:,0])); ms=(g('RS')+g('LS'))/2; mh=(g('RH')+g('LH'))/2; sc=cf('RS','LS'); hc=np.minimum(sc,cf('RH','LH'))
        one=(hc==0)&(sc>0)&(cf('RH')+cf('LH')>0); mh=np.where(one[:,None],np.where(cf('RH')[:,None]>0,g('RH'),g('LH')),mh); hc=np.where(one,.6*sc,hc); sw=np.where(sc>0,L(g('RS')-g('LS')),np.nan); th=np.where(hc>0,L(ms-mh),np.nan); size=np.where(sc>0,np.fmax(th,1.2*sw),np.nan); f=dict(ok=size>0,torso=[(ang(ms,mh),hc)],head=[(ang(ms,g('H')),np.minimum(sc,cf('H')))])
        for grp,a,b in LIMB: w=cf(a,b); f.setdefault(grp,[]).append((np.where(w>0,ang(g(a),g(b)),0),np.where(w>0,w*np.minimum(1,L(g(a)-g(b))/(.35*size)),0)))
        f['facing']=(np.clip((g('LS')-g('RS'))[:,0]/size,-.9,.9)/.9,sc); return f
def apart(p,F,W):
    """matcher._d between one figure and many"""
    import numpy as np; from matcher import DEAD,CAP; n=len(F['ok']); num=np.zeros(n); den=np.zeros(n); tot=0
    if not p['ok'][0]: return np.ones(n)
    with np.errstate(invalid='ignore',divide='ignore'):
        for grp,w in W.items():
            if grp in('knee','hand'): continue      # these count for nothing
            if grp=='facing': a,b=p[grp],F[grp]; c=np.minimum(a[1],b[1]); num+=np.where(c>0,w*c*np.minimum(1,np.maximum(0,np.abs(a[0]-b[0])-.25)/1.),0); den+=w*c; tot+=w; continue
            for (a,ca),(b,cb) in zip(p[grp],F[grp]): e=w/len(p[grp]); c=np.sqrt(ca*cb); tot+=e; num+=np.where(c>0,e*c*np.minimum(1,np.maximum(0,np.abs((a-b+180)%360-180)-DEAD)/(CAP-DEAD)),0); den+=e*c
        return np.where(F['ok']&(den>0),num/den+.25*np.maximum(0,.6-den/tot)+.12*(1-den/tot),1.)
def flat_from(D):
    """joints on paper for a 3D pose, so a drawn pose button can be matched like any figure"""
    import numpy as np; from bench import BASE; D=np.asarray(D,float); X=np.zeros((13,2)); L=np.cross(D[0]*[1,-1,1],D[1]*[1,-1,1])*[1,-1,1]; l=lambda v:v[:2]; N=l(D[0])*BASE['torso']; X[0]=N+l(D[2])*BASE['hd']
    for g,(i,k) in((-1,(1,0)),(1,(4,1))): X[i]=N+g*l(L)*BASE['sw']; X[i+1]=X[i]+l(D[3+k])*BASE['ua']; X[i+2]=X[i+1]+l(D[5+k])*BASE['fa']; h=i+6; X[h]=g*l(L)*BASE['hw']; X[h+1]=X[h]+l(D[7+k])*BASE['th']; X[h+2]=X[h+1]+l(D[9+k])*BASE['sh']
    return X/3.1
IX=Index()
def agree(z,k,h):
    """how closely the 3D body lands on the joints read from the drawing, 0-100"""
    import numpy as np; z=np.asarray(z,float); m=z[:,2]>.3; m=m if m.any() else m|True; return int(round(100*np.clip(1-np.linalg.norm(z[m,:2]-np.asarray(k)[m],axis=1).mean()/h/.15,0,1)))
