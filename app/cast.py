"""Who is who. Each figure becomes a list of numbers (CCIP), figures that look alike become one character, and only main characters
are kept in the library. A background figure keeps its box on the page (so the page isn't scanned twice) with its pose_chance written as a minus;
its poses move out of mangaposer.db into 'aside' in app.db, so turning a character back on needs no new scan."""
from core import *; import numpy as np
NEAR,JOIN,SHARE,LEAST,ENOUGH,SURE=.28,.31,.03,3,12,40      # alike enough to group, to add to a known character; share of the figures that makes a main character; poses needed to group at all, and to call anyone background
_s=None
def tables():
    with app() as a: a.executescript('''create table if not exists person(id integer primary key,series_id int,name text,keep int);
      create table if not exists who(figure_id integer primary key,series_id int,person int,vec blob);
      create table if not exists aside(figure_id int,source text,row text,primary key(figure_id,source));
      create table if not exists pin(figure_id integer primary key,person int);
      create table if not exists kv(k text primary key,v int);''')
    with app() as a:
        if 'vec' not in [r[1] for r in a.execute('pragma table_info(person)')]: a.execute('alter table person add column vec blob')      # what the character looks like on average, so it is known again even when every chapter is scanned anew
def bump(a): a.execute("insert into kv values('cast',1) on conflict(k) do update set v=v+1")
def free():
    global _s; _s=None
def vec(im,b):
    """im: page as cv2 reads it"""
    global _s
    from PIL import Image
    if _s is None: from models import session; _s=session('ccip_model_feat.onnx')
    h,w=im.shape[:2]; x0,y0,x1,y1=max(0,int(b[0])),max(0,int(b[1])),min(w,int(b[2])),min(h,int(b[3])); c=Image.fromarray(im[y0:y1,x0:x1,::-1]); q=max(c.size); s=Image.new('RGB',(q,q),'white'); s.paste(c,((q-c.size[0])//2,(q-c.size[1])//2)); x=(np.asarray(s.resize((384,384),Image.BICUBIC),np.float32)/255-np.array([.48145466,.4578275,.40821073],np.float32))/np.array([.26862954,.26130258,.27577711],np.float32); v=_s.run(None,{'input':x.transpose(2,0,1)[None]})[0][0]; return v/np.linalg.norm(v)
def missing(cut,vid=None,n=24):
    """figures with a pose that nobody has looked at yet"""
    c=main(); a=app(); H={r[0] for r in a.execute('select figure_id from who')}; a.close(); R=[r for r in c.execute("select f.id,f.x0,f.y0,f.x1,f.y1,p.file,v.series_id sid from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id where f.pose_chance>=? and v.file like '%.cbz'"+(' and v.id=?' if vid else '')+' order by p.id',(cut,)+((vid,) if vid else ())) if r['id'] not in H]; c.close(); return R[:n],{r['sid'] for r in R}
def learn(R):
    from models import imread; L=(None,None); O=[]
    for r in R:
        if L[0]!=r['file']:
            try: L=(r['file'],imread(r['file']))
            except Exception: L=(r['file'],None)
        try: v=vec(L[1],[r['x0'],r['y0'],r['x1'],r['y1']])
        except Exception: v=np.zeros(768)
        O.append((r['id'],r['sid'],None,np.asarray(v,np.float16).tobytes()))
    a=app(); a.executemany('insert or replace into who values(?,?,?,?)',O); a.commit(); a.close()
def group(sid):
    """put new figures with a known character, and make new characters from the rest"""
    a=app(); R=a.execute('select figure_id,person,vec from who where series_id=? order by figure_id',(sid,)).fetchall()
    if len(R)<ENOUGH: a.close(); return
    I=[r[0] for r in R]; U=np.array([np.frombuffer(r[2],np.float16) for r in R],np.float32); ok=np.abs(U).sum(1)>0; W=np.array([r[1] or 0 for r in R]); Q=a.execute('select * from person where series_id=?',(sid,)).fetchall(); K={r['id']:r['keep'] for r in Q}; NM={r['id']:(r['name'] or '').strip().lower() for r in Q}; OLD={r['id']:np.frombuffer(r['vec'],np.float16).astype(np.float32) for r in Q if r['vec']}; W[~np.isin(W,list(K) or [-1])]=0
    at={i:k for k,i in enumerate(I)}; PIN={at[r[0]]:r[1] for r in a.execute('select * from pin') if r[0] in at and (r[1]==0 or r[1] in K)}; fixed=np.zeros(len(I),bool)
    for k,p in PIN.items(): W[k]=p; fixed[k]=True      # you said who this is, and that is never changed
    ok=ok&~(fixed&(W==0)); mean=lambda p:U[W==p].mean(0) if (W==p).any() else OLD[p]
    def join(t):
        P=sorted(set(W[W>0])|{p for p in OLD if p in K}); free=np.where((W==0)&ok)[0]
        if P and len(free): d=1-U[free]@np.array([mean(p) for p in P]).T; k=d.argmin(1); g=d[np.arange(len(free)),k]<t; W[free[g]]=np.array(P)[k[g]]
    join(NEAR); rest=np.where((W==0)&ok)[0][-3000:]
    if len(rest)>=LEAST:
        from scipy.cluster.hierarchy import linkage,fcluster; from scipy.spatial.distance import pdist
        g=fcluster(linkage(pdist(U[rest],'cosine'),'average'),NEAR,'distance')
        for q in set(g):
            m=rest[g==q]
            if len(m)>=LEAST: p=a.execute('insert into person(series_id) values(?)',(sid,)).lastrowid; K[p]=None; NM[p]=''; W[m]=p
    while True:      # two groups that turned out to be one person
        P=sorted(set(W[W>0])); M=np.array([U[W==p].mean(0) for p in P]); D=1-M@M.T if P else np.zeros((0,0)); np.fill_diagonal(D,9)
        for i in range(len(P)):
            for j in range(len(P)):
                if i==j: continue
                x,y=P[i],P[j]
                if NM[x] and NM[x]==NM[y]: D[i,j]=-1      # the same name twice is one character
                elif NM[x] and NM[y] or K[x] is not None and K[y] is not None: D[i,j]=9      # two names, or two you decided on, stay two
        if not D.size or D.min()>NEAR*.95: break
        i,j=np.unravel_index(D.argmin(),D.shape); w=lambda p:(bool(NM[p]),K[p] is not None,(W==p).sum()); i,j=(i,j) if w(P[i])>=w(P[j]) else (j,i); W[W==P[j]]=P[i]; a.execute('update pin set person=? where person=?',(int(P[i]),int(P[j]))); a.execute('delete from person where id=?',(int(P[j]),))
    join(JOIN); a.executemany('update person set vec=? where id=?',[(mean(p).astype(np.float16).tobytes(),int(p)) for p in set(W[W>0])]); a.executemany('update who set person=? where figure_id=?',[(int(w) or None,i) for w,i in zip(W,I)])
    c=main(); N={r[0]:r[1] for r in c.execute('select f.id,h.name from figure f join character h on h.id=f.character_id where h.series_id=?',(sid,))}; c.close(); from collections import Counter; taken={r[0] for r in a.execute('select name from person where series_id=? and name is not null',(sid,))}
    for p in sorted(set(W[W>0]),key=lambda p:-(W==p).sum()):
        z=Counter(N[i] for i,w in zip(I,W) if w==p and i in N).most_common(1)
        if z and z[0][1]>=2 and z[0][0] not in taken: a.execute('update person set name=? where id=? and name is null',(z[0][0],int(p))); taken.add(z[0][0])
    bump(a); a.commit(); a.close()
def people(sid):
    a=app(); tot=a.execute('select count(*) from who where series_id=?',(sid,)).fetchone()[0]; R=a.execute('select p.id,p.name,p.keep,count(w.figure_id) n from person p join who w on w.person=p.id where p.series_id=? group by 1 order by n desc,p.id',(sid,)).fetchall(); a.close(); return tot,[dict(id=r['id'],name=r['name'],n=r['n'],keep=bool(r['keep']) if r['keep'] is not None else tot<SURE or r['n']>=max(LEAST,SHARE*tot),auto=r['keep'] is None) for r in R]
def apply(sid):
    """keep the poses of main characters, move the others out. Returns (moved out, brought back)"""
    tot,P=people(sid)
    keep={p['id'] for p in P if p['keep']}|({None} if tot<SURE else set()); a=app(); c=main(True); F={r[0]:(r[1],r[2]) for r in c.execute('select f.id,f.pose_chance,f.favorite from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id where v.series_id=? and f.pose_chance is not null',(sid,))}; eye={r[0] for r in c.execute("select figure_id from pose where source='ai by eye'")}; out=[];back=[]
    for r in a.execute('select figure_id,person from who where series_id=?',(sid,)):
        i=r[0]
        if i not in F: continue
        k=r[1] in keep or bool(F[i][1])
        if not k and F[i][0]>0: out.append(i)
        elif k and F[i][0]<0: back.append(i)
    mv=[i for i in out if i not in eye]
    for i in mv:
        for r in c.execute("select * from pose where figure_id=? and source in('dwpose_l','sdpose','sam3d_body')",(i,)).fetchall(): d=dict(r); d.pop('id'); a.execute('insert or replace into aside values(?,?,?)',(i,r['source'],json.dumps(d)))
        for r in a.execute('select * from pose3d where figure_id=?',(i,)).fetchall(): a.execute('insert or replace into aside values(?,?,?)',(i,'sam3d_body',json.dumps(dict(r,source='sam3d_body')))); a.execute('delete from pose3d where figure_id=?',(i,))
    a.commit()      # saved outside first, so a crash in between can't lose anything
    c.executemany("delete from pose where figure_id=? and source in('dwpose_l','sdpose','sam3d_body')",[(i,) for i in mv])
    for i in back:
        for r in a.execute('select row from aside where figure_id=?',(i,)).fetchall(): d=json.loads(r[0]); c.execute(f"insert or ignore into pose({','.join(d)}) values({','.join('?'*len(d))})",list(d.values()))
    c.executemany('update figure set pose_chance=-abs(pose_chance) where id=?',[(i,) for i in out]); c.executemany('update figure set pose_chance=abs(pose_chance) where id=?',[(i,) for i in back]); c.commit(); c.close(); a.executemany('delete from aside where figure_id=?',[(i,) for i in back]); bump(a); a.commit(); a.close(); return len(out),len(back)
def forget(ids):
    a=app(); [a.executemany(f'delete from {t} where figure_id=?',ids) for t in('who','aside')]; a.commit(); a.close()
def clear(vid):
    """scan again: forget the old results of one chapter. Names, favorites and your answers stay with their figures"""
    with main(True) as c:
        F="select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?"; ids=[(r[0],) for r in c.execute(F,(vid,))]
        c.execute(f"delete from pose where source in('dwpose_l','sdpose','sam3d_body') and figure_id in({F})",(vid,)); c.execute(f"update figure set pose_chance=null where id in({F})",(vid,)); c.execute("delete from page_read where page_id in(select id from page where volume_id=?) and model not like 'copy%'",(vid,))
    c.close(); forget(ids); a=app(); a.executemany('delete from pose3d where figure_id=?',ids); a.commit(); a.close()

def members(pid):
    """one character's figures, the least certain first, so a wrong one is easy to spot. sure: how much it looks like the rest, 0 to 100"""
    a=app(); R=a.execute('select w.figure_id,w.vec,exists(select 1 from pin x where x.figure_id=w.figure_id) pin from who w where person=? order by figure_id',(pid,)).fetchall(); a.close()
    if not R: return []
    U=np.array([np.frombuffer(r['vec'],np.float16) for r in R],np.float32); m=U.mean(0); m/=max(np.linalg.norm(m),1e-6); s=U@m; return sorted((dict(id=r['figure_id'],sure=int(np.clip(round(100*(1-(1-x)/JOIN/1.15)),0,100)),pin=bool(r['pin'])) for r,x in zip(R,s)),key=lambda d:(d['pin'],d['sure']))
def move(ids,to):
    """to: a character's id, or 0 for nobody in particular. Remembered for good"""
    a=app(); a.executemany('insert or replace into pin values(?,?)',[(i,to) for i in ids]); a.executemany('update who set person=? where figure_id=?',[(to or None,i) for i in ids]); a.commit(); a.close()
