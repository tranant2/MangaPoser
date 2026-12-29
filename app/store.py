"""How the two databases are kept: opened for reading while a scan writes, and with the numbers packed small.
What a model read is stored as plain binary numbers instead of text. What a person entered (source 'ai by eye', names, pins, answers) stays as it was.
  pose.joints      13 x,y in tenths of a pixel        26 two-byte numbers (four-byte on a huge page)
  pose.joint_conf  13 values in hundredths            13 one-byte numbers (two-byte above 2.55)
  pose.parts3d     11 directions in thousandths       33 two-byte numbers
  who.vec          the same 768 half-precision numbers as before: first the 768 lower bytes, then the 768 upper bytes, deflated. Nothing is
                   rounded: with 12 bits a number, 8 of 193,000 figures went to another character, so exactness won over size
  aside.row        the row as JSON, with packed values written as '~base64'
A value is only packed when it comes back exactly the same, and else it is left as text. Everything here also reads the old text, so a mix works."""
import base64,json,os,shutil,sqlite3,sys,urllib.parse,zlib; from array import array
JN='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split()
MODEL=('dwpose_l','sdpose','sam3d_body'); VERSION=2
def connect(path,write=True):
    c=sqlite3.connect(path if write else f'file:{urllib.parse.quote(path)}?mode=ro',uri=not write,timeout=30,isolation_level='IMMEDIATE' if write else ''); c.row_factory=sqlite3.Row      # immediate: a writer waits for its turn first, and never finds out half way that someone else was faster
    if write: c.execute('pragma journal_size_limit=33554432')      # the -wal file goes back to 32 MB at most
    return c
# ---------- pack and unpack
def _ints(V,scale,types):
    """numbers -> bytes in the smallest type that holds them all exactly, or None"""
    try: I=[round(v*scale) for v in V]
    except(TypeError,ValueError,OverflowError): return None
    if any(i/scale!=v for i,v in zip(I,V)): return None
    for t in types:
        try: a=array(t,I)
        except OverflowError: continue
        if sys.byteorder=='big': a.byteswap()
        return a.tobytes()
def _back(b,scale,types):
    a=array(types[len(b)]); a.frombytes(b); sys.byteorder=='big' and a.byteswap(); return [i/scale for i in a]
TJ,TC,TP={52:'h',104:'i'},{13:'B',26:'h'},{66:'h'}
def pack_joints(k):
    """13 joints -> what goes into pose.joints. Rounded to a tenth of a pixel, as always"""
    L=[[round(float(v[0]),1),round(float(v[1]),1)] for v in k]; b=_ints([x for v in L for x in v],10,'hi') if len(L)==13 else None; return json.dumps(dict(zip(JN,L))) if b is None else b
def pack_conf(z): L=[round(float(v),2) for v in z]; b=_ints(L,100,'Bh') if len(L)==13 else None; return json.dumps(L) if b is None else b
def pack_parts(D): L=[[round(float(x),3) for x in v] for v in D]; b=_ints([x for v in L for x in v],1000,'h') if len(L)==11 else None; return json.dumps(L) if b is None else b
def joints(v):
    """pose.joints as a list of 13 [x,y]. A joint that a person marked as not visible is None"""
    if isinstance(v,bytes): L=_back(v,10,TJ); return [L[i:i+2] for i in range(0,26,2)]
    return list(json.loads(v).values())
def conf(v): return _back(v,100,TC) if isinstance(v,bytes) else json.loads(v)
def parts(v):
    if isinstance(v,bytes): L=_back(v,1000,TP); return [L[i:i+3] for i in range(0,33,3)]
    return json.loads(v)
def pack_vec(v):
    """768 numbers, or their 1536 bytes -> about 1330 bytes"""
    if not isinstance(v,bytes): import numpy as np; v=np.asarray(v).astype('<f2').tobytes()
    z=zlib.compressobj(9,zlib.DEFLATED,-15,9,zlib.Z_HUFFMAN_ONLY); o=v[::2]+z.compress(v[1::2])+z.flush(); return o if len(v)==1536 and len(o)<1536 else v
def raw_vec(b):
    if len(b)==1536: return b
    o=bytearray(1536); o[::2]=b[:768]; o[1::2]=zlib.decompress(b[768:],-15); return bytes(o)
def vecs(L):
    """who.vec or person.vec of many figures -> one line of 768 for each, zeros where there is none"""
    import numpy as np; return np.frombuffer(b''.join(raw_vec(b) if b else bytes(1536) for b in L),'<f2').reshape(-1,768).astype(np.float32)
def pack_row(d): return json.dumps({k:'~'+base64.b64encode(v).decode() if isinstance(v,bytes) else v for k,v in dict(d).items() if v is not None and k not in('id','figure_id','source')})
def row(i,source,t):
    """a line of the table aside, as it was in pose"""
    return dict({k:base64.b64decode(v[1:]) if isinstance(v,str) and v[:1]=='~' else v for k,v in json.loads(t).items()},figure_id=i,source=source)
# ---------- tables that help
def _index(c,name,table,cols):
    """add an index unless one that starts with the same columns is there under another name"""
    w=[x.strip() for x in cols.split(',')]
    for r in c.execute(f'pragma index_list({table})').fetchall():
        if r[1]==name or not r[4] and [x[2] for x in c.execute(f'pragma index_info({r[1]})')][:len(w)]==w: return
    c.execute(f'create index if not exists {name} on {table}({cols})')
NEWS="create table if not exists news(n integer primary key autoincrement,figure_id int);"
def ready_main(c):
    """indexes for a big library, and a list of figures that changed, so the search never has to look through everything again"""
    _index(c,'fig_page','figure','page_id,pose_chance'); [c.execute(f'drop index if exists {n}') for n in('pose_fig','page_sha','i4')]      # the first two are what 'unique' already keeps, the third is the start of fig_page
    _index(c,'page_vol','page','volume_id'); _index(c,'page_file','page','file')
    t=lambda n,on,do='insert into news(figure_id) values(new.figure_id);':f'create trigger if not exists {n} after {on} begin {do} end;'; M="source in('dwpose_l','sdpose','sam3d_body')"; O='insert into news(figure_id) values(old.%s);'
    c.executescript(NEWS+t('news_a',f'insert on pose when new.{M}')+t('news_b',f'delete on pose when old.{M}',O%'figure_id')+t('news_c','update of pose_chance,favorite,character_id,page_id,x0,y0,x1,y1 on figure when (old.pose_chance<0) is not (new.pose_chance<0) or old.favorite is not new.favorite or old.character_id is not new.character_id or old.page_id is not new.page_id or old.x0 is not new.x0 or old.y0 is not new.y0 or old.x1 is not new.x1 or old.y1 is not new.y1',O%'id')+t('news_d','delete on figure',O%'id')+t('news_e','update of volume_id,number,w,h on page when old.volume_id is not new.volume_id or old.number is not new.number or old.w is not new.w or old.h is not new.h','insert into news(figure_id) select id from figure where page_id=new.id;'))
    new(c,'pose')
def new(c,t):
    """a database that starts empty is in the small format from its first row"""
    if not c.execute(f'select 1 from {t} limit 1').fetchone(): c.execute(f'pragma user_version={VERSION}')
def ready_app(c):
    new(c,'who'); _index(c,'who_series','who','series_id,person'); _index(c,'who_person','who','person'); t=lambda n,on,w='new':f'create trigger if not exists {n} after {on} begin insert into news(figure_id) values({w}.figure_id); end;'
    c.executescript(NEWS+t('news_a','insert on who')+t('news_b','delete on who','old')+t('news_c','update of person,vec on who when old.person is not new.person or old.vec is not new.vec')+t('news_d','insert on pose3d')+t('news_e','delete on pose3d','old'))
def wal(path):
    """write-ahead log: reading goes on while something else writes"""
    c=connect(path)
    try: c.execute('pragma journal_mode=wal'); c.execute('pragma wal_checkpoint(truncate)')
    except sqlite3.OperationalError: pass      # in use right now, so another time
    c.close()
def forget_news(path):
    """what changed before the app started is of no use: the search reads everything at the start"""
    c=connect(path); n=c.execute("select 1 from sqlite_master where name='news'").fetchone() and c.execute('select max(n) from news').fetchone()[0]
    if n: c.execute('delete from news where n<=?',(n,)); c.commit()
    c.close()
# ---------- the one-time move to the small format
def version(path):
    if not os.path.exists(path): return VERSION
    c=connect(path); v=c.execute('pragma user_version').fetchone()[0]; new=not c.execute("select 1 from sqlite_master where name in('pose','who')").fetchone(); c.close(); return VERSION if new else v
def loose(path):
    """bytes in the file that nothing uses"""
    c=connect(path); f,s=c.execute('pragma freelist_count').fetchone()[0],c.execute('pragma page_size').fetchone()[0]; c.close(); return f*s
def _tables(c): return [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' and name<>'news' order by 1")]
def _print(c,q):
    """one number for all rows of a query"""
    import hashlib; h=hashlib.sha256()
    for r in c.execute(q): h.update(repr(tuple(r)).encode())
    return h.hexdigest()
def _kept(c):
    """everything the move must not touch"""
    O={t:c.execute(f'select count(*) from "{t}"').fetchone()[0] for t in _tables(c)}
    for t in list(O):
        cols=[r[1] for r in c.execute(f'pragma table_info("{t}")')]; own={'pose':('joints','joint_conf','parts3d'),'pose3d':('joints','parts3d'),'who':('vec',),'aside':('row',)}.get(t,()); L=lambda C:','.join(f'"{x}"' for x in C); O[t,'']=_print(c,f'select {L([x for x in cols if x not in own])} from "{t}" order by rowid')
        if t=='pose': O[t,'hand']=_print(c,f'select {L(cols)} from pose where source not in{MODEL} order by id')
    return O
def _move(c,step):
    """change the rows, a few thousand at a time. Every value is read back and compared before it is written"""
    T=_tables(c)
    def through(q,up,f):
        last=-1
        while True:
            R=c.execute(q,(last,)).fetchall()
            if not R: return
            c.executemany(up,[x for x in map(f,R) if x]); last=R[-1][0]; step()
    def num(t,pack,un):
        if not isinstance(t,str): return t
        b=pack(un(t)); return b if isinstance(b,bytes) and un(b)==un(t) else t
    if 'pose' in T:
        have=[r[1] for r in c.execute('pragma table_info(pose)')]; two=[k if k in have else 'null' for k in('joint_conf','parts3d')]
        def one(r): n=(num(r[1],pack_joints,joints),num(r[2],pack_conf,conf),num(r[3],pack_parts,parts)); return (*n[:1],*[x for x,k in zip(n[1:],two) if k!='null'],r[0]) if n!=tuple(r)[1:] else None
        through(f"select id,joints,{','.join(two)} from pose where id>? and source in{MODEL} order by id limit 4000",'update pose set joints=?'+''.join(f',{k}=?' for k in two if k!='null')+' where id=?',one)
    if 'pose3d' in T: through('select rowid,joints,parts3d from pose3d where rowid>? order by rowid limit 4000','update pose3d set joints=?,parts3d=? where rowid=?',lambda r:(num(r[1],pack_joints,joints),num(r[2],pack_parts,parts),r[0]))
    if 'who' in T:
        def vec(r):
            if not r[1] or len(r[1])!=1536: return None
            b=pack_vec(r[1]); return (b,r[0]) if raw_vec(b)==r[1] else None
        through('select figure_id,vec from who where figure_id>? order by 1 limit 4000','update who set vec=? where figure_id=?',vec)
    if 'aside' in T:
        def side(r):
            d=json.loads(r[3]); o=row(r[1],r[2],r[3]); [o.__setitem__(k,num(o[k],p,u)) for k,p,u in(('joints',pack_joints,joints),('joint_conf',pack_conf,conf),('parts3d',pack_parts,parts)) if o.get(k) is not None]; t=pack_row(o); n=row(r[1],r[2],t)
            if any(n.get(k)!=o.get(k) for k in set(o)|set(n)) or (d.get('figure_id',r[1]),d.get('source',r[2]))!=(r[1],r[2]): return None
            return t,r[0]
        through('select rowid,figure_id,source,row from aside where rowid>? order by rowid limit 4000','update aside set row=? where rowid=?',side)
def _sample(c,old,n=400):
    """some rows against the backup, as the app reads them"""
    same=lambda f,x,y:x is y is None or f(x)==f(y)
    if 'pose' in _tables(c):
        have=[r[1] for r in c.execute('pragma table_info(pose)')]
        for i,s in c.execute('select id,source from pose order by random() limit ?',(n,)).fetchall():
            x,y=[dict(k.execute('select * from pose where id=?',(i,)).fetchone()) for k in(c,old)]
            if s in MODEL and not all(same(f,x.get(k),y.get(k)) for k,f in(('joints',joints),('joint_conf',conf),('parts3d',parts))) or s not in MODEL and x!=y: raise ValueError(f'pose {i} changed')
    if 'who' in _tables(c):
        for i in [r[0] for r in c.execute('select figure_id from who order by random() limit ?',(n,))]:
            x,y=[k.execute('select vec from who where figure_id=?',(i,)).fetchone()[0] for k in(c,old)]
            if (x and raw_vec(x))!=(y and raw_vec(y)): raise ValueError(f'the look of {i} changed')
def _backup(path):
    """a full copy from before the change. Made once, and never written over"""
    d=os.path.join(os.path.dirname(os.path.abspath(path)),'backup'); f=os.path.join(d,'before-small-'+os.path.basename(path)); os.makedirs(d,exist_ok=True)
    if not os.path.exists(f):
        a=connect(path); b=sqlite3.connect(f+'.part'); b.execute('pragma journal_mode=off'); a.backup(b,pages=2000); b.close(); a.close(); b=sqlite3.connect(f+'.part'); ok=b.execute('pragma quick_check').fetchone()[0]; b.close()
        if ok!='ok': raise ValueError('the backup is not good')
        with open(f+'.part','rb+') as h: os.fsync(h.fileno())
        os.replace(f+'.part',f)
    return f
def shrink(path,big=None):
    """give unused space back to the disk. Skipped when the disk has no room for the copy this makes"""
    if shutil.disk_usage(os.path.dirname(os.path.abspath(path))).free<2.2*os.path.getsize(path)+2e9: return
    c=connect(path)
    try:
        if big: c.execute('pragma journal_mode=delete'); c.execute(f'pragma page_size={big}')      # the page size can only change outside write-ahead mode
        c.isolation_level=None; c.execute('vacuum')
    except sqlite3.OperationalError as e: print('tidying skipped:',e,flush=True)
    finally: c.close()
def needed(path): return version(path)<VERSION
def move(path,step=lambda:None):
    """one database, all of it or nothing: until the last moment the old rows are what is stored, and being switched off half way changes nothing"""
    if not needed(path): return True
    size=os.path.getsize(path)
    if shutil.disk_usage(os.path.dirname(os.path.abspath(path))).free<3*size+2e9: return False      # the old format goes on working
    c=old=None
    try:
        f=_backup(path); c=connect(path); c.isolation_level=None; old=connect(f,False); c.execute('begin immediate')
        for r in c.execute("select name from sqlite_master where type='trigger' and name like 'news_%'").fetchall(): c.execute(f'drop trigger {r[0]}')      # put back by ready_main and ready_app
        a=_kept(c); step(); _move(c,step); b=_kept(c)
        if a!=b: raise ValueError('the count does not match')
        _sample(c,old); c.execute(f'pragma user_version={VERSION}'); c.execute('commit'); return True
    except Exception as e:
        print('The database stays as it was:',repr(e),flush=True)
        if c and c.in_transaction: c.execute('rollback')
        return False
    finally: [x.close() for x in(c,old) if x]
BIG={'who':16384}      # twelve looks fit on such a page, two on a normal one
def tidy(paths,step=lambda:None):
    """at the start of the app. Costs nothing when there is nothing to do"""
    for p in paths:
        if not os.path.exists(p): continue
        was=needed(p); move(p,step); c=connect(p); ps=c.execute('pragma page_size').fetchone()[0]; want=next((b for t,b in BIG.items() if c.execute('select 1 from sqlite_master where name=?',(t,)).fetchone()),None); done=c.execute('pragma user_version').fetchone()[0]>=VERSION; c.close(); size=os.path.getsize(p); step()
        if done and (was or want and ps!=want or loose(p)>max(5e6,.25*size)): shrink(p,want if want and ps!=want else None)
        wal(p)
PAGE='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="refresh" content="1"><title>MangaPoser</title><style>:root{color-scheme:light dark}body{margin:0;min-height:100vh;display:grid;place-items:center;font:500 18px system-ui}</style><p role="status">Tidying the database…</p></html>'
def at_start(srv,paths,show=False):
    """tidy() before the app opens. When it takes longer than a second, a page says so. Returns whether the browser was opened for that"""
    import threading,webbrowser; from http.server import BaseHTTPRequestHandler; H=srv.RequestHandlerClass; done=threading.Event(); told=[]
    class T(BaseHTTPRequestHandler):
        def log_message(s,*a): pass
        def do_GET(s): a=s.path[:5]=='/api/'; b=(json.dumps(dict(error='Tidying the database…')) if a else PAGE).encode(); s.send_response(503 if a else 200); s.send_header('Content-Type','application/json' if a else 'text/html; charset=utf-8'); s.send_header('Cache-Control','no-store'); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
        do_POST=do_GET
    def tell():
        if done.wait(1): return
        srv.RequestHandlerClass=T; told.append(threading.Thread(target=srv.serve_forever,args=(.1,),daemon=True)); told[0].start(); print('Tidying the database…',flush=True); show and webbrowser.open(f'http://localhost:{srv.server_address[1]}')
    w=threading.Thread(target=tell,daemon=True); w.start()
    try:
        tidy(paths)
        for p in paths:
            if os.path.exists(p): forget_news(p)
    finally:
        done.set(); w.join()
        if told: srv.shutdown(); told[0].join(); srv.RequestHandlerClass=H
    return bool(told and show)
