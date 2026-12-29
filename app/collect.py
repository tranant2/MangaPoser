"""Adds a whole manga collection: one folder that holds many series, however they are nested.
It looks first and shows a plan, then adds in the background. Nothing is uploaded, and the original files are never changed.
A chapter file that is already clean is cloned (APFS), which takes no extra disk space. Anything else is rewritten as a clean .cbz.
What is left to add is kept in app.db, so closing the app only pauses it."""
import collections,io,os,re,shutil,subprocess,tempfile,threading,time,zipfile; from core import *; import importer as I
from importer import KIND,PICS,Bad,Source,norm,to_pages,clean
ST=dict(step='',done=0,total=0,error=None,name=''); PLAN=dict(root='',series=[]); COVER={}; LK=threading.Lock(); STOP=threading.Event(); KEEP=2*10**9
VOL=r'(?:volume|vol|v)\.?\s*(\d+(?:\.\d+)?)'; CH=r'(?:chapter|chap|ch|c|episode|ep)\.?\s*(\d+(?:\.\d+)?)'; ZERO=lambda s:re.sub(r'^0+(?=\d)','',s) if s else ''
def tables():
    a=app(); a.executescript("create table if not exists coll(id integer primary key,path text,inside text,how text,series text,volume text,chapter text,label text,extra int default 0,state text default 'wait',note text)"); a.commit(); a.close()
def read(name):
    """volume, chapter, who made this version, and the words left over, from one file or folder name"""
    s=re.sub(r'[\u2010-\u2015]','-',name); br=re.findall(r'[\[\(\{]([^\]\)\}]*)[\]\)\}]',s); src=''; m=re.match(r'(.+?)_(?=(?:vol|ch|chapter|volume)\b)',s,re.I)
    if m: src=m[1].strip(); s=s[m.end():]
    s=re.sub(r'[\[\(\{][^\]\)\}]*[\]\)\}]',' ',s).replace('_',' '); cut=len(s); v=re.search(r'(?<![a-z])'+VOL,s,re.I); c=re.search(r'(?<![a-z])'+CH,s,re.I) or re.search(r'#\s*(\d+(?:\.\d+)?)',s)
    if not c and not v: c=re.search(r'(?:^|[\s-])(\d{1,4}(?:\.\d+)?)\s*$',s)
    for x in(v,c):
        if x: cut=min(cut,x.start())
    if not src and br and c: src=br[-1]
    return dict(volume=ZERO(v and v[1]),chapter=ZERO(c and c[1]),src=src,title=re.sub(I.SITES,' ',s[:cut],flags=re.I).strip(' -.,'))
def part(name):
    """is this folder one piece of a series ('Vol. 3', 'Chapter 12', '014') and not a series of its own?"""
    r=read(name); return bool((r['volume'] or r['chapter']) and len(re.sub(r'[^a-z\u00c0-\uffff]','',r['title'].lower()))<3)
plain=lambda n:re.sub(r'\s+',' ',re.sub(r'\s*\[[^\]]*\]','',n)).replace('_ ',': ').replace('_',' ').strip() or n
same=lambda s:norm(re.sub(r'[\(\[][^\)\]]*\b(?:official|digital|english|eng|raw|scan\w*)\b[^\)\]]*[\)\]]','',s,flags=re.I))
def inside(z):
    """groups of pictures in a zip, one for each folder in it, and comics packed inside it"""
    G=collections.defaultdict(list); N=[]
    for i in z.infolist():
        n=i.filename; b=os.path.basename(n)
        if not b or b[0]=='.' or '__MACOSX' in n: continue
        if n.lower().endswith(PICS): G[os.path.dirname(n)].append(i)
        elif n.lower().endswith(tuple(KIND)): N.append(i)
    return G,N
def notes(z):
    x=next((n for n in z.namelist() if n.lower().endswith('comicinfo.xml') and '__MACOSX' not in n),None); s=Source.__new__(Source); s.info={}
    if x:
        try: s.comic(z.read(x))
        except Exception: pass
    return s.info
def units(p,chain):
    """one file or picture folder -> the chapters in it"""
    st=os.path.splitext(os.path.basename(p))[0]; U=lambda how,ins,name,ch,**k:dict(path=p,how=how,inside=ins,name=name,chain=ch,info={},crc=[],pages=None,size=0,**k)
    if os.path.isdir(p):
        N=[n for n in os.listdir(p) if n.lower().endswith(PICS) and n[0]!='.']; return [dict(U('dir','',os.path.basename(p),chain[:-1]),pages=len(N),size=sum(os.path.getsize(os.path.join(p,n)) for n in N))]
    try:
        size=os.path.getsize(p)
        if not size: return [U('bad','',st,chain,note='The file is empty.')]
        if not zipfile.is_zipfile(p):
            if p.lower().endswith(('.cbz','.zip')) and not I.tarfile.is_tarfile(p):
                with open(p,'rb') as f: h=f.read(6)
                if h[:4]!=b'Rar!' and h!=b"7z\xbc\xaf'\x1c": return [U('bad','',st,chain,note='This archive is damaged or only partly downloaded.')]
            return [dict(U('file','',st,chain),size=size)]
        if p.lower().endswith('.epub'): return [dict(U('file','',st,chain),size=size)]
        with zipfile.ZipFile(p) as z:
            G,N=inside(z); inf=notes(z)
            if any(i.flag_bits&1 for g in G.values() for i in g): return [U('bad','',st,chain,note='This archive has a password.')]
            D=[d for d in G if d]; many=len(D)>1 and sum(part(os.path.basename(d)) or bool(read(os.path.basename(d))['chapter']) for d in D)>=.6*len(D); O=[]; box=chain+([] if part(st) else [st])
            if many:
                for d in sorted(G,key=natural):
                    if d: g=G[d]; O.append(dict(U('zip',d,os.path.basename(d),box),pages=len(g),size=sum(i.file_size for i in g),crc=[(i.CRC,i.file_size) for i in g],split=True))
            elif G: g=[i for x in G.values() for i in x]; O.append(dict(U('zip','',st,chain),pages=len(g),size=size,crc=[(i.CRC,i.file_size) for i in g],info=inf))
            if len(N)>1 or not G:
                for i in sorted(N,key=lambda i:natural(i.filename)): O.append(dict(U('nest',i.filename,os.path.splitext(os.path.basename(i.filename))[0],box+[x for x in os.path.dirname(i.filename).split('/') if x]),size=i.file_size,crc=[(i.CRC,i.file_size)],split=True))
            return O or [U('bad','',st,chain,note='No pages were found inside.')]
    except PermissionError: raise
    except Exception as e: return [U('bad','',st,chain,note='This file couldn’t be read. It may be damaged.',detail=repr(e))]
def find(root):
    """every chapter below a folder"""
    root=os.path.abspath(root); mine={os.path.realpath(x) for x in(LIB,CACHE,ROOT+'/Removed')}; P=[]
    def walk(d,chain):
        try: K=sorted(os.listdir(d),key=natural)
        except PermissionError:
            if d==root: raise
            P.append((None,d)); return 0
        n0=len(P); F=[]; pic=0
        for n in K:
            q=os.path.join(d,n)
            if n[0]=='.' or n=='__MACOSX' or os.path.islink(q): continue
            if os.path.isdir(q):
                if os.path.realpath(q) not in mine: walk(q,chain+[n])
            elif n.lower().endswith(tuple(KIND)): P.append((q,chain))
            elif n.lower().endswith(PICS): pic+=1
        if pic and (len(P)==n0 or pic>8): P.append((d,chain))      # a few loose pictures next to chapters are covers, not a chapter
    walk(root,[]); ST.update(total=len(P),done=0); O=[]
    for q,ch in P:
        if STOP.is_set(): return []
        if q is None: O.append(dict(path=ch,how='bad',inside='',name=os.path.basename(ch),chain=[],info={},crc=[],pages=None,size=0,note='macOS doesn’t let the app open this folder.'))
        else: O+=units(q,ch)
        ST['done']+=1
    return O
def group(U,root):
    """which series does each chapter belong to? The nearest folder that isn't just a volume or chapter, checked against what the files say"""
    top=os.path.basename(os.path.abspath(root)); G=collections.defaultdict(list); first={u['chain'][0] for u in U if u['chain']}; odd=sum(map(part,first))<.5*len(first)      # a series can be called '86', as long as its neighbors aren't all numbers
    for u in U:
        u.update(read(u['name'])); u['key']=next((tuple(u['chain'][:k]) for k in range(len(u['chain']),0,-1) if not part(u['chain'][k-1]) or k==1 and odd),())
        if not u['chapter'] and not u['volume']: u['chapter']=ZERO(u['info'].get('chapter') or ''); u['volume']=ZERO(u['info'].get('volume') or '')
        for c in reversed(u['chain'][len(u['key']):]):      # .../Vol. 3/Chapter 12/
            r=read(c); u['volume']=u['volume'] or r['volume']; u['chapter']=u['chapter'] or (r['chapter'] if r['chapter']!=u['volume'] else '')
        G[u['key']].append(u)
    real=lambda t:len(re.sub(r'[^a-z\u00c0-\uffff]','',t.lower()))>=2 and norm(t) not in I.GENERIC and norm(t) not in('manga','comics','comic','downloads','library','webtoons','books'); out=collections.OrderedDict()
    for k,L in G.items():
        folder=plain(k[-1]) if k else plain(top); say=collections.Counter(u['info']['series'] for u in L if u['info'].get('series')); trust=say and len(say)<=max(1,.34*len(L)); titles=collections.Counter(norm(u['title']) for u in L if real(u['title']))
        for u in L:
            own=u['info'].get('series') or ''; t=u['title'] if real(u['title']) else ''; f=folder if real(folder) or k else ''
            if own and trust: s=own
            elif not k or not f: s=t or own or f      # loose files in the top folder: each says for itself what it is
            else: s=f
            if k and f and not own and trust and len(say)==1: s=next(iter(say))
            if not k and f and not t and not own: s=f
            u['series']=s or folder; out.setdefault(same(u['series']) or norm(u['series']) or u['series'],[]).append(u)
    return out
def choose(L,have,K):
    """several people may have translated the same chapter. Use the version that covers the most of the series, and fill its gaps from the others"""
    by=collections.defaultdict(list); [by[u['src']].append(u) for u in L if u['how']!='bad']; 
    for s in by:      # 'Vol. 1 Ch. 0', 'Vol. 2 Ch. 0' and so on are whole volumes
        z=[u for u in by[s] if u['chapter']=='0' and u['volume']]
        if len(z)>1 and len({u['volume'] for u in z})==len(z):
            for u in z: u['chapter']=''
    rank=sorted(by,key=lambda s:(-len({u['chapter'] for u in by[s] if u['chapter']}),-sum(u['pages'] or 0 for u in by[s]),s)); got={}; seen=set()
    full=bool(rank) and len({u['chapter'] for u in by[rank[0]] if u['chapter']})>=10      # the series is there chapter by chapter, so someone else's whole volumes repeat it
    for s in rank:
        for u in sorted(by[s],key=lambda u:(natural(u['chapter'] or '~'),natural(u['volume'] or '~'),natural(u['name']))):
            fp=tuple(sorted(u['crc'])); k=('c',u['chapter']) if u['chapter'] else('v',u['volume']) if u['volume'] else('n',norm(u['name'])); inn=u['crc'] and sum(x in K for x in u['crc'])>=.9*len(u['crc'])
            if inn: u['state']='have'; got.setdefault(k,s)
            elif fp and fp in seen: u['state']='copy'
            elif k in got and got[k]!=s or full and s!=rank[0] and k[0]=='v': u['state']='version'
            elif k in have: u['state']='have'; got.setdefault(k,s)
            else: u['state']='new'; got.setdefault(k,s)
            if fp: seen.add(fp)
    for u in L:
        if u['how']=='bad': u['state']='bad'
def plan(root):
    U=find(root); ST.update(step='sort'); G=group([u for u in U],root); K=I.library_crc(); c=main(); H=collections.defaultdict(set); nm={}
    for r in c.execute("select s.id,coalesce(s.title,s.name) t,s.name n,v.number,v.chapter,v.title,v.file from series s join volume v on v.series_id=s.id where v.file like '%.cbz'"):
        for x in(r['t'],r['n']): nm.setdefault(same(x),r['t']); H[same(x)].add(('c',ZERO(str(r['chapter']))) if r['chapter'] else('v',ZERO(str(r['number']))) if r['number'] else('n',norm(os.path.splitext(os.path.basename(r['file']))[0])))
    c.close(); O=[]
    for k,L in G.items(): choose(L,H.get(k,set()),K); N=collections.Counter(u['series'] for u in L); O.append(dict(id=len(O),title=nm.get(k) or N.most_common(1)[0][0],known=k in nm,U=L,doubt=all(not u['chain'] and (u['path'].lower().endswith(('.pdf','.epub')) or u['path']==root) for u in L)))
    PLAN.update(root=root,series=O); COVER.clear()
def brief():
    """the plan, small enough for the page"""
    def one(s):
        n=collections.Counter(u['state'] for u in s['U']); w=lambda k:[u for u in s['U'] if u['state'] in k]; g=lambda L:sum(u['pages'] or 0 for u in L); return dict(id=s['id'],title=s['title'],known=s['known'],doubt=s['doubt'],new=n['new'],versions=n['version'],have=n['have'],copies=n['copy'],pages=g(w('new')),vpages=g(w('version')),bytes=sum(u['size'] for u in w('new') if copies(u)),vbytes=sum(u['size'] for u in w('version') if copies(u)),bad=[dict(name=u['name'],note=u.get('note','')) for u in w('bad')][:30])
    return [one(s) for s in sorted(PLAN['series'],key=lambda s:natural(s['title']))]
def cloning():
    """can files be cloned from there into the library without using space?"""
    if 'c' not in PLAN or PLAN.get('cr')!=PLAN['root']:
        try: PLAN['c']=sys.platform=='darwin' and os.stat(PLAN['root']).st_dev==os.stat(LIB).st_dev
        except OSError: PLAN['c']=False
        PLAN['cr']=PLAN['root']
    return PLAN['c']
def copies(u): return not(u['how']=='zip' and not u.get('split') and cloning())
def state():
    a=app(); n=dict(a.execute('select state,count(*) from coll group by 1').fetchall()); bad=[dict(r) for r in a.execute("select label name,series,note from coll where state='failed' order by id limit 40")]; now=a.execute("select series,label from coll where state='wait' order by id limit 1").fetchone(); a.close(); left=n.get('wait',0); return dict(ST,left=left,added=n.get('done',0),failed=bad,nfail=n.get('failed',0),now=f"{now['series']}, {now['label']}" if now else '',plan=brief() if ST['step']=='plan' else None,root=PLAN['root'],free=shutil.disk_usage(ROOT).free,paused=bool(left) and not RUN['on'])
def look(root):
    root=os.path.abspath(os.path.expanduser(root.strip()))
    if not os.path.isdir(root): raise Bad('That folder doesn’t exist.')
    if os.path.realpath(root)==os.path.realpath(LIB) or os.path.realpath(LIB).startswith(os.path.realpath(root)+os.sep) and os.path.realpath(root)==os.path.realpath(ROOT): raise Bad('That is the app’s own library. Choose the folder your manga came from.')
    with LK:
        if ST['step'] in('look','sort'): raise Bad('Still looking through the last folder.')
        STOP.clear(); ST.update(step='look',done=0,total=0,error=None,name=os.path.basename(root))
    def go():
        try:
            plan(root); ST['step']='' if STOP.is_set() else 'plan'
            if ST['step'] and not PLAN['series']: ST.update(step='',error='No manga was found in that folder.')
        except PermissionError: ST.update(step='',error='macOS doesn’t let the app open that folder. In System Settings, open Privacy & Security, then Files and Folders, and turn it on for Terminal. Then try again.')
        except Exception as e: import traceback; traceback.print_exc(); ST.update(step='',error='Something went wrong while looking through that folder. Nothing was added.')
    threading.Thread(target=go,daemon=True).start()
def pick():
    """the Mac's own folder window"""
    if sys.platform!='darwin': return None
    r=subprocess.run(['/usr/bin/osascript','-e','activate','-e','POSIX path of (choose folder with prompt "Choose the folder that holds your manga" default location (path to downloads folder))'],capture_output=True,text=True,timeout=900); return r.stdout.strip() or None
def cover(i):
    if i not in COVER:
        s=next((s for s in PLAN['series'] if s['id']==i),None); b=b''
        for u in sorted((u for u in s['U'] if u['how'] in('zip','dir')),key=lambda u:natural(u['chapter'] or '~'))[:3] if s else []:
            try:
                from PIL import Image; N,cl=pages(u['path'],u['inside'],u['how']); im=Image.open(io.BytesIO(N[0][1]())).convert('RGB'); cl(); im.thumbnail((160,240)); o=io.BytesIO(); im.save(o,'WEBP',quality=78); b=o.getvalue(); break
            except Exception: pass
        COVER[i]=b
    return COVER[i]
def pages(p,ins,how):
    """the pages of one chapter as (name, function that gives the bytes), and a function that closes it"""
    if how=='zip':
        z=zipfile.ZipFile(p); G,_=inside(z); L=G.get(ins,[]) if ins else [i for g in G.values() for i in g]; return [(i.filename,lambda i=i:z.read(i)) for i in sorted(L,key=lambda i:natural(i.filename))],z.close
    if how=='nest':
        t=tempfile.mkdtemp(prefix='manga_'); q=os.path.join(t,'a'+os.path.splitext(ins)[1].lower())
        with zipfile.ZipFile(p) as z,z.open(ins) as f,open(q,'wb') as o: shutil.copyfileobj(f,o,1<<20)
        s=Source([q]); return s.items,lambda:(s.close(),shutil.rmtree(t,ignore_errors=True))
    s=Source([p]); return s.items,s.close
def add(sel,versions):
    """sel: {series id: name}. Puts the chosen chapters in line"""
    R=[]
    for s in PLAN['series']:
        t=(sel.get(str(s['id'])) or '').strip()
        if not t: continue
        for st in('new','version') if versions else('new',):
            for u in s['U']:
                if u['state']==st: v,c=u['volume'],u['chapter']; R.append((u['path'],u['inside'],u['how'],t,v,c,' '.join(x for x in(f'Vol. {v}' if v else '',f'Ch. {c}' if c else '') if x) or clean(u['name']) or 'Pages',int(st=='version')))
    if not R: raise Bad('Nothing new to add in what you selected.')
    a=app(); a.execute("delete from coll where state<>'wait'"); a.executemany('insert into coll(path,inside,how,series,volume,chapter,label,extra) values(?,?,?,?,?,?,?,?)',R); a.commit(); a.close(); ST['step']='add'; PLAN['series']=[]; COVER.clear(); run()
RUN=dict(on=False)
def run():
    """work through the line. One chapter failing never stops the others"""
    with LK:
        if RUN['on']: return
        RUN['on']=True; STOP.clear()
    def go():
        try:
            while not STOP.is_set():
                a=app(); j=a.execute("select * from coll where state='wait' order by id limit 1").fetchone(); a.close()
                if not j: ST['step']='done' if ST['step']=='add' or not ST['step'] else ST['step']; break
                try: one(j); st,no='done',None
                except Full as e: ST['error']=str(e); break
                except Bad as e: st,no='failed',str(e)
                except FileNotFoundError: st,no='failed','The original file is no longer there.'
                except PermissionError: ST['error']='macOS doesn’t let the app open the original folder. In System Settings, open Privacy & Security, then Files and Folders, and turn it on for Terminal. Then press Continue.'; break
                except sqlite3.OperationalError: time.sleep(2); continue
                except Exception as e: print('collection',j['path'],repr(e),flush=True); st,no='failed','This chapter couldn’t be read. It may be damaged.'
                a=app(); a.execute('update coll set state=?,note=? where id=?',(st,no,j['id'])); a.commit(); a.close()
        finally: RUN['on']=False
    threading.Thread(target=go,daemon=True).start()
class Full(Exception): pass
def ready(p):
    """can this .cbz be used just as it is? Every page checked against its own checksum on the way"""
    from PIL import Image
    with zipfile.ZipFile(p) as z:
        G,N=inside(z); L=[i for g in G.values() for i in g]; A=[n for n in z.namelist() if n.lower().endswith(IMG)]
        if not L: raise Bad('No pages were found inside.')
        bad=z.testzip()
        if bad: raise Bad(f'Page {os.path.basename(bad)} is damaged, so the chapter was left out. Download it again.')
        if len(A)!=len(L) or len(G)>1 or sorted(A)!=sorted(A,key=natural): return False
        for i in L:
            try: im=Image.open(io.BytesIO(z.read(i)))
            except Exception: return False      # one broken picture: the chapter is rewritten without it
            if im.format not in('JPEG','PNG','WEBP') or im.height>3*im.width and im.height>2500 or getattr(im,'is_animated',False) or im.getexif().get(274,1)>1: return False
    return True
def clone(a,b):
    if sys.platform=='darwin' and subprocess.run(['/bin/cp','-c',a,b],capture_output=True).returncode==0: return
    if shutil.disk_usage(LIB).free<os.path.getsize(a)+KEEP: raise Full('This Mac is almost full, so adding is paused. Free some space, then press Continue.')
    shutil.copyfile(a,b)
def one(j):
    p,how=j['path'],j['how']
    if not os.path.exists(p): raise FileNotFoundError(p)
    c=main(); r=next((x for x in I.series_list() if same(j['series']) in(same(x['name']),same(x['title']))),None); f0=clean(r['name'] if r else j['series']) or 'Unsorted'; d=os.path.join(LIB,f0)
    if r and not j['extra']:      # added just before the app was closed, or added another way since
        q=c.execute("select file from volume where series_id=? and coalesce(chapter,'')=? and coalesce(number,'')=? and coalesce(title,'')=?",(r['id'],j['chapter'] or '',j['volume'] or '','' if j['chapter'] or j['volume'] else j['label'])).fetchone()
        if q and os.path.exists(os.path.join(ROOT,q[0])): c.close(); return
    c.close(); os.makedirs(d,exist_ok=True); label=clean(j['label']); f=f'{label}.cbz'; k=2
    while os.path.exists(os.path.join(d,f)): f=f'{label} ({k}).cbz'; k+=1
    tmp=os.path.join(d,'.'+f+'.part'); skip=0
    try:
        if how=='zip' and not j['inside'] and ready(p): clone(p,tmp); n=len([x for x in zipfile.ZipFile(tmp).namelist() if x.lower().endswith(IMG)])
        else:
            if shutil.disk_usage(LIB).free<2*(os.path.getsize(p) if os.path.isfile(p) and how=='file' else 2*10**8)+KEEP: raise Full('This Mac is almost full, so adding is paused. Free some space, then press Continue.')
            N,done=pages(p,j['inside'],how); n=0
            try:
                with zipfile.ZipFile(tmp,'w',zipfile.ZIP_STORED) as z:
                    for m,g in N:
                        try: P=to_pages(m,g())
                        except Exception: skip+=1; continue
                        for x,b in P: n+=1; z.writestr(f'{n:04d}{x}',b)
            finally: done()
            if not n: raise Bad('None of the pages could be read.')
        os.replace(tmp,os.path.join(d,f)); rel=os.path.relpath(os.path.join(d,f),ROOT)
    except OSError as e:
        if e.errno==28: raise Full('This Mac is full, so adding is paused. Free some space, then press Continue.')
        raise
    finally:
        if os.path.exists(tmp): os.remove(tmp)
        try: os.rmdir(d)      # only goes if nothing was added
        except OSError: pass
    c=main(True)
    try:
        sid=r['id'] if r else c.execute('insert into series(name,title) values(?,?)',(f0,j['series'])).lastrowid; vid=c.execute('insert into volume(series_id,number,chapter,title,file) values(?,?,?,?,?)',(sid,j['volume'] or None,j['chapter'] or None,None if j['chapter'] or j['volume'] else label,rel)).lastrowid; c.commit()
    except Exception: c.rollback(); os.remove(os.path.join(ROOT,rel)); raise
    finally: c.close()
    a=app(); a.execute("insert into import(method,name,kind,series,volume,chapter,file,volume_id,pages,skipped,state) values('Collection',?,?,?,?,?,?,?,?,?,'kept')",(os.path.basename(p),KIND.get(os.path.splitext(p)[1].lower(),'Folder of pictures'),j['series'],j['volume'],j['chapter'],rel,vid,n,skip)); a.commit(); a.close()
def stop(): STOP.set()
def forget():
    """drop what is still waiting. Chapters already added stay"""
    STOP.set(); a=app(); a.execute('delete from coll'); a.commit(); a.close(); ST.update(step='',error=None); PLAN['series']=[]

def ask():
    """a short question for any AI: one line for each series, never the whole list of files"""
    L=[f"{s['id']+1}. {s['title']}  |  {os.path.relpath(s['U'][0]['path'],PLAN['root'])[:110]}"+(f"  |  {os.path.basename(s['U'][-1]['path'])[:70]}" if len(s['U'])>1 else '')+f"  |  {len(s['U'])} files" for s in PLAN['series']]
    return f"""These are folders of manga, comics or webtoons on my computer. An app guessed the series name for each. Please fix the names.

Each line is: number. guessed name  |  first file  |  last file  |  how many files

"""+'\n'.join(L)+"""

Rules:
- Use the official English title, or the most common one. Look it up if you can.
- Keep the edition in parentheses if there is one, like (Official) or (Color).
- If two lines are the same series, give both the same name.
- If a line is not manga or a comic, write "skip" for its name.
- Only list lines that need a change.
- Answer with nothing but lines like this:
3: Blue Exorcist
7: skip"""
def rename(text):
    """the AI's answer, line by line. Only names change; code does everything else"""
    by={s['id']+1:s for s in PLAN['series']}; n=0
    for l in text.splitlines():
        m=re.match(r'^[\s*\-`"]*(\d+)[*`"]*\s*[:.)\-=]+\s*(.+?)\s*$',l); s=m and by.get(int(m[1]))
        if not s: continue
        t=m[2].strip(' *`"')[:120]
        if t.lower()=='skip': s['doubt']=True; n+=1
        elif t and t!=s['title']: s['title']=t; s['known']=False; n+=1
    if not n: raise Bad('No “3: Name” lines were found in that answer.')
    c=main(); nm={}
    for r in c.execute("select coalesce(title,name) t,name n from series"): nm.setdefault(same(r['t']),r['t']); nm.setdefault(same(r['n']),r['t'])
    c.close(); G=collections.OrderedDict(); [G.setdefault(same(s['title']),[]).append(s) for s in PLAN['series']]; K=I.library_crc(); H=collections.defaultdict(set); c=main()
    for r in c.execute("select coalesce(s.title,s.name) t,v.number,v.chapter from series s join volume v on v.series_id=s.id where v.file like '%.cbz'"): H[same(r['t'])].add(('c',ZERO(str(r['chapter']))) if r['chapter'] else('v',ZERO(str(r['number']))))
    c.close(); O=[]
    for k,L in G.items():      # lines with the same name become one series, and repeated chapters are sorted out again
        U=[u for s in L for u in s['U']]; choose(U,H.get(k,set()),K); O.append(dict(L[0],title=nm.get(k) or L[0]['title'],known=k in nm,U=U))
    PLAN['series']=O; COVER.clear(); return n
