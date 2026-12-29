"""Turns almost any file into clean, ordered pages, works out what it is, and stores it so a single page can be fetched instantly.
Kept as they are: JPG, PNG, WebP. Converted to WebP: everything else. Very tall webtoon strips are cut at their blank gaps. Your originals are never changed."""
import difflib,hashlib,io,os,re,shutil,subprocess,tarfile,tempfile,uuid,zipfile,zlib; from core import *
KIND={'.cbz':'Comic archive','.zip':'Zip archive','.cbr':'RAR comic','.rar':'RAR archive','.cb7':'7-Zip comic','.7z':'7-Zip archive','.cbt':'Tar comic','.tar':'Tar archive','.pdf':'PDF','.epub':'EPUB book'}
OTHER=('.gif','.bmp','.tif','.tiff','.avif','.jp2','.psd','.heic','.heif'); PICS=IMG+OTHER; FILES=tuple(KIND)+PICS
E_={}   # prepared entries waiting for the person's OK
def tarbin(): return next((p for p in('/usr/bin/bsdtar',shutil.which('bsdtar')) if p and os.path.exists(p)),None)
class Bad(Exception): pass
class Source:
    """list of (name, function that returns the bytes), plus whatever the file says about itself"""
    def __init__(s,paths):
        s.tmp=None; s.info={}; s.items=[]; p=paths[0]; e=os.path.splitext(p)[1].lower()
        if os.path.isdir(p): s.kind='Folder of pictures'; s.items=[(n,lambda q=os.path.join(p,n):open(q,'rb').read()) for n in sorted(os.listdir(p),key=natural) if n.lower().endswith(PICS) and n[0]!='.']
        elif e in PICS: s.kind='Picture' if len(paths)==1 else 'Pictures'; s.items=[(os.path.basename(q),lambda q=q:open(q,'rb').read()) for q in sorted(paths,key=natural)]
        elif e=='.pdf': s.kind='PDF'; s.pdf(p)
        elif e=='.epub': s.kind='EPUB book'; s.epub(p)
        elif e in KIND: s.kind=KIND[e]; s.archive(p)
        else: raise Bad('This file type isn’t supported.')
        if not s.items: raise Bad('No pages found inside.')
    def archive(s,p):
        if zipfile.is_zipfile(p):
            z=zipfile.ZipFile(p); N=[i for i in z.infolist() if i.filename.lower().endswith(PICS) and '__MACOSX' not in i.filename and os.path.basename(i.filename)[0]!='.']
            if any(i.flag_bits&1 for i in N): raise Bad('This archive has a password. Unlock it first, then add it again.')
            s.items=[(i.filename,lambda i=i:z.read(i)) for i in sorted(N,key=lambda i:natural(i.filename))]; s.crc=[(i.CRC,i.file_size) for i in sorted(N,key=lambda i:natural(i.filename))]
            x=next((n for n in z.namelist() if n.lower().endswith('comicinfo.xml')),None)
            if x: s.comic(z.read(x))
        elif tarfile.is_tarfile(p):
            t=tarfile.open(p); N=sorted((i for i in t.getmembers() if i.isfile() and i.name.lower().endswith(PICS) and os.path.basename(i.name)[0]!='.'),key=lambda i:natural(i.name)); s.items=[(i.name,lambda i=i:t.extractfile(i).read()) for i in N]
        else:
            b=tarbin()
            if not b: raise Bad('This Mac has no tool to open this archive. Save it as .cbz or .zip and try again.')
            s.tmp=tempfile.mkdtemp(prefix='manga_'); r=subprocess.run([b,'-xf',p,'-C',s.tmp],capture_output=True,text=True,timeout=600,stdin=subprocess.DEVNULL,env=dict(os.environ,LC_ALL='en_US.UTF-8' if sys.platform=='darwin' else 'C.UTF-8')); P=[]
            for d,_,f in os.walk(s.tmp):
                for n in f:
                    q=os.path.join(d,n)
                    if os.path.islink(q): continue
                    if n.lower()=='comicinfo.xml': s.comic(open(q,'rb').read())
                    if n.lower().endswith(PICS) and n[0]!='.': P.append(q)
            if r.returncode and P:
                want=sum(1 for l in subprocess.run([b,'-tf',p],capture_output=True,stdin=subprocess.DEVNULL).stdout.decode('utf8','replace').splitlines() if l.lower().endswith(PICS))
                if len([q for q in P if os.path.getsize(q)])<max(want,1) or want==0: n=len(P); s.close(); raise Bad(f'Only {n} pages of this archive could be opened, so it was left out. Unpack it and save it as .cbz or .zip, then add that.')
            if r.returncode and not P: s.close(); raise Bad('This archive couldn’t be opened. It may be damaged or have a password.')
            s.items=[(os.path.relpath(q,s.tmp),lambda q=q:open(q,'rb').read()) for q in sorted(P,key=lambda q:natural(os.path.relpath(q,s.tmp)))]
    def comic(s,b):
        t=b.decode('utf8','replace'); import html
        for k,x in(('series','Series'),('chapter','Number'),('volume','Volume'),('artist','Writer')):
            m=re.search(f'<{x}>([^<]+)</{x}>',t)
            if m: s.info[k]=html.unescape(m.group(1)).strip()
    def epub(s,p):
        import html,posixpath; from urllib.parse import unquote
        z=zipfile.ZipFile(p); t=lambda n:z.read(n).decode('utf8','replace'); N=set(z.namelist())
        try:
            opf=html.unescape(re.search(r'full-path="([^"]+)"',t('META-INF/container.xml')).group(1)); o=t(opf); base=posixpath.dirname(opf); at=lambda tag,k:(re.search(rf'\b{k}="([^"]*)"',tag) or [None,''])[1]; mf={at(x,'id'):at(x,'href') for x in re.findall(r'<(?:\w+:)?item\b[^>]*>',o)}; out=[]
            for r in re.findall(r'<(?:\w+:)?itemref\b[^>]*>',o):
                h=posixpath.normpath(posixpath.join(base,unquote(mf.get(at(r,'idref'),''))))
                if h in N:
                    for i in re.findall(r'<(?:img|image)\b[^>]*?(?:src|href)="([^"]+)"',t(h)):
                        q=posixpath.normpath(posixpath.join(posixpath.dirname(h),unquote(html.unescape(i))))
                        if q in N and q.lower().endswith(PICS) and q not in out: out.append(q)
            m=re.search(r'<dc:title[^>]*>([^<]+)<',o); s.info={'title':html.unescape(m.group(1)).strip()} if m else {}
        except Exception: out=[]
        s.items=[(n,lambda n=n:z.read(n)) for n in (out or sorted((n for n in N if n.lower().endswith(PICS)),key=natural))]
    def pdf(s,p):
        try: import pypdfium2 as P; d=P.PdfDocument(p)
        except ImportError: raise Bad('PDF support is missing. Start the app with start.command.')
        except Exception: raise Bad('This PDF couldn’t be opened. It may be damaged or have a password.')
        def page(i):
            g=d[i]; w,h=g.get_size(); im=g.render(scale=min(8,2000/max(w,h))).to_pil().convert('RGB'); o=io.BytesIO(); im.save(o,'WEBP',quality=92); return o.getvalue()
        s.items=[(f'page {i+1}.webp',lambda i=i:page(i)) for i in range(len(d))]
        try: t=d.get_metadata_dict().get('Title','').strip(); s.info={'title':t} if t else {}
        except Exception: pass
    def close(s):
        if s.tmp: shutil.rmtree(s.tmp,ignore_errors=True); s.tmp=None
def to_pages(name,b):
    """bytes of one picture -> list of (extension, bytes) the reader can use"""
    from PIL import Image,ImageOps,ImageSequence; e=os.path.splitext(name)[1].lower()
    if e in('.heic','.heif'):
        t=tempfile.mkdtemp(); i,o=t+'/a'+e,t+'/a.png'; open(i,'wb').write(b)
        try: subprocess.run(['/usr/bin/sips','-s','format','png',i,'--out',o],capture_output=True,timeout=60); b=open(o,'rb').read(); e='.heicpng'
        finally: shutil.rmtree(t,ignore_errors=True)
    im=Image.open(io.BytesIO(b)); fr=[f.copy() for f in ImageSequence.Iterator(im)] if e in('.tif','.tiff') and getattr(im,'n_frames',1)>1 else [im]; out=[]
    for f in fr:
        f.load(); tall=f.height>3*f.width and f.height>2500; ex={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}.get(im.format)
        if ex and not tall and e in IMG and not(im.getexif().get(274,1)>1) and not getattr(im,'is_animated',False): out.append((ex,b)); continue
        f=ImageOps.exif_transpose(f).convert('RGBA'); g=Image.new('RGB',f.size,'white'); g.paste(f,mask=f.split()[3])
        for c in cut(g) if tall else [g]: o=io.BytesIO(); c.save(o,'WEBP',quality=92); out.append(('.webp',o.getvalue()))
    return out
def cut(im):
    """webtoon strip -> page-sized pieces, cut where a row is one flat colour if there is one nearby"""
    import numpy as np; a=np.asarray(im.convert('L').resize((64,im.height)),float); flat=a.std(1); H,W=im.height,im.width; y=0; out=[]
    while H-y>2.2*W: lo,hi=int(y+1.0*W),int(min(H,y+2.0*W)); q=np.convolve(flat[lo:hi],np.ones(9)/9,'same'); c=lo+int(q.argmin()); out.append(im.crop((0,y,W,c))); y=c
    return out+[im.crop((0,y,W,H))]
SITES=r'\b(bato|mangakakalot|manganato|mangadex|mangaplus|viz|official|digital|english|eng|raw|scan(?:s|lation)?)\b'
norm=lambda s:re.sub(r'[^a-z0-9]+',' ',re.sub(r"['’]",'',s.lower())).strip()
def series_list():
    c=main(); r=c.execute('select id,name,coalesce(title,name) title from series order by 3').fetchall(); c.close(); return r
def match_series(t):
    n=norm(t); best=(0,None)
    for r in series_list():
        for k in(r['name'],r['title']): best=max(best,(difflib.SequenceMatcher(None,n,norm(k)).ratio() if n else 0,r['title']),key=lambda x:x[0])
    return best[1] if best[0]>.82 else None
def guess(path,info,base=None):
    """series, volume, chapter from the file's own notes, its name, or its folder"""
    st=os.path.splitext(os.path.basename(path.rstrip('/')))[0] if not os.path.isdir(path) else os.path.basename(path.rstrip('/')); s=re.sub(r'[\[\(\{][^\]\)\}]*[\]\)\}]',' ',st).replace('_',' '); cut_=len(s); vol=ch=None
    m=re.search(r'\b(?:volume|vol|v)\.?\s*(\d+)',s,re.I)
    if m: vol=m.group(1).lstrip('0') or '0'; cut_=min(cut_,m.start())
    m=re.search(r'(?:\b(?:chapter|chap|ch|c|episode|ep)\.?\s*|#)(\d+(?:\.\d+)?)',s,re.I)
    if m: ch=m.group(1); cut_=min(cut_,m.start())
    elif not vol:
        m=re.search(r'(?:^|[\s\-–])(\d{1,4}(?:\.\d+)?)\s*$',s)
        if m: ch=m.group(1); cut_=min(cut_,m.start())
    if ch: ch=re.sub(r'^0+(?=\d)','',ch)
    t=re.sub(SITES,' ',s[:cut_],flags=re.I).strip(' -–.,'); par=os.path.basename(os.path.dirname(path.rstrip('/'))); par='' if base and os.path.realpath(os.path.dirname(path.rstrip('/')))==os.path.realpath(base) else par; own=info.get('series') or ''
    if norm(par) in('downloads','desktop','documents','manga','comics','inbox','library','pictures','new folder',''): par=''
    ti=info.get('title') or ''; m=re.match(r'(.{3,}?)[\s,:-]*(?:\b(?:vol(?:ume)?|v|ch(?:apter)?|c)\.?\s*)?(\d{1,4})\s*$',ti,re.I)
    if m: ti=m.group(1); ch=ch or (m.group(2).lstrip('0') if not vol else None)
    real=lambda x:len(re.sub(r'[^a-z\u00c0-\uffff]','',x.lower()))>=3 and norm(x) not in GENERIC; t=t if real(t) and (ch or vol or not par) else ''; cand=[x for x in(own,t,par,ti) if x]; hit=next((m for m in map(match_series,[own] if own else cand) if m),None); first=next((x for x in(own,t,ti,par) if x and real(x)),'').strip()
    return dict(series=hit or first,known=bool(hit),sure=bool(hit or own or t or par),volume=info.get('volume') or vol or '',chapter=info.get('chapter') or ch or '')
GENERIC={'book','page','pages','img','image','images','untitled','new folder','folder','file','document','chapter','volume','download','copy','comic','scan','dup'}
_crc=[0,set()]
def library_crc():
    """fingerprint of every page already in library/, read from the archives' own index"""
    n=0; S=set()
    for d,_,F in os.walk(LIB):
        for f in F:
            if f.endswith('.cbz'): n+=os.path.getmtime(os.path.join(d,f))
    if n!=_crc[0]:
        for d,_,F in os.walk(LIB):
            for f in F:
                if f.endswith('.cbz'):
                    try: S|={(i.CRC,i.file_size) for i in zipfile.ZipFile(os.path.join(d,f)).infolist() if i.filename.lower().endswith(IMG)}
                    except Exception: pass
        _crc[:]=[n,S]
    return _crc[1]
def filesha(paths):
    h=hashlib.sha256()
    for p in paths:
        for q in ([os.path.join(p,n) for n in sorted(os.listdir(p))] if os.path.isdir(p) else [p]):
            if os.path.isfile(q):
                with open(q,'rb') as f:
                    while b:=f.read(1<<20): h.update(b)
    return h.hexdigest()
def discover(paths):
    """files and folders the person picked -> one group per chapter"""
    G=[]; loose=[]
    def walk(p,top):
        b=os.path.basename(p)
        if b.startswith('.') or b=='__MACOSX' or os.path.islink(p): return
        if os.path.isdir(p):
            k=sorted(os.listdir(p),key=natural); 
            if any(n.lower().endswith(PICS) and n[0]!='.' for n in k): G.append([p])
            for n in k:
                q=os.path.join(p,n)
                if os.path.isdir(q) or n.lower().endswith(tuple(KIND)): walk(q,False)
        elif p.lower().endswith(tuple(KIND)): G.append([p])
        elif p.lower().endswith(PICS): loose.append(p)
        elif top: G.append([p])
    for p in paths: walk(p,True)
    return G+([loose] if loose else [])
def prepare(paths,base=None):
    """look inside without adding anything: pages, cover, guessed details, what is already in the library"""
    p=paths[0]; i=uuid.uuid4().hex[:10]; e=dict(id=i,paths=paths,name=os.path.basename(p.rstrip('/')) if len(paths)==1 else f'{len(paths)} pictures')
    try:
        s=Source(paths); g=guess(p if len(paths)==1 or os.path.isdir(p) else os.path.dirname(p),s.info,base); c=getattr(s,'crc',None); sha=filesha(paths); a=app(); b4=a.execute("select id from import where sha=? and state<>'failed'",(sha,)).fetchone(); a.close(); K=library_crc()
        if c is None and s.kind!='PDF': c=[(zlib.crc32(b),len(b)) for b in(f() for _,f in s.items)]
        dup=len(s.items) if b4 else sum(x in K for x in(c or []))
        e.update(kind=s.kind,pages=len(s.items),dup=dup,sha=sha,**g); cover=to_pages(s.items[0][0],s.items[0][1]())[0][1]; from PIL import Image; im=Image.open(io.BytesIO(cover)).convert('RGB'); im.thumbnail((240,360)); o=io.BytesIO(); im.save(o,'WEBP',quality=80); e['cover']=o.getvalue(); s.close()
    except Bad as x: e['error']=str(x)
    except Exception as x: e['error']='This file couldn’t be read. It may be damaged.'; e['detail']=repr(x)
    E_[i]=e; return {k:v for k,v in e.items() if k not in('cover','paths','detail')}
clean=lambda s:re.sub(r'\s+',' ',re.sub(r'[\\/:*?"<>|\x00-\x1f]',' ',s)).strip(' .')[:120]
def begin(e,series,volume,chapter,method):
    a=app(); r=a.execute("insert into import(method,name,kind,series,volume,chapter,pages,sha,state) values(?,?,?,?,?,?,?,?,'copying')",(method,e['name'],e['kind'],series.strip(),volume.strip(),chapter.strip(),e['pages'],e['sha'])).lastrowid; a.commit(); a.close(); return r
def store(e,iid,scan=True):
    """write the pages into library/<series>/<chapter>.cbz and register it, so the reader can start"""
    a=app(); j=a.execute('select * from import where id=?',(iid,)).fetchone(); tmp=None
    try:
        c=main(); r=next((x for x in series_list() if norm(j['series']) in(norm(x['name']),norm(x['title']))),None); c.close(); folder=clean(r['name'] if r else j['series']) or 'Unsorted'; label=' '.join(x for x in(f"Vol. {j['volume']}" if j['volume'] else '',f"Ch. {j['chapter']}" if j['chapter'] else '') if x) or clean(os.path.splitext(e['name'])[0]) or 'Pages'
        d=os.path.join(LIB,folder); os.makedirs(d,exist_ok=True); label=clean(label); f=f'{label}.cbz'; k=2
        while os.path.exists(os.path.join(d,f)): f=f'{label} ({k}).cbz'; k+=1
        tmp=os.path.join(d,'.'+f+'.part'); s=Source(e['paths']); n=skip=0
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_STORED) as z:
            for m,g in s.items:
                try: P=to_pages(m,g())
                except Exception: skip+=1; continue
                for x,b in P: n+=1; z.writestr(f'{n:04d}{x}',b)
                if n%5==0: a.execute('update import set note=? where id=?',(f'{n} pages copied',iid)); a.commit()
        s.close()
        if not n: raise Bad('None of the pages could be read.')
        rel=os.path.relpath(os.path.join(d,f),ROOT)
        with main(True) as c:
            if r: sid=r['id']
            else: sid=c.execute('insert into series(name,title,artist) values(?,?,?)',(folder,j['series'],s.info.get('artist'))).lastrowid
            vid=c.execute('insert into volume(series_id,number,chapter,title,file) values(?,?,?,?,?)',(sid,j['volume'] or None,j['chapter'] or None,None if j['chapter'] or j['volume'] else label,rel)).lastrowid
        c.close(); os.replace(tmp,os.path.join(ROOT,rel)); a.execute("update import set state=?,file=?,volume_id=?,pages=?,skipped=?,note=null where id=?",('reading' if scan else 'kept',rel,vid,n,skip,iid)); a.commit(); return True
    except Exception as x:
        if tmp and os.path.exists(tmp): os.remove(tmp)
        a.execute("update import set state='failed',note=? where id=?",(str(x) if isinstance(x,Bad) else 'Something went wrong while copying. Your original is untouched. Try adding it again.',iid)); a.commit(); print('import failed',repr(x),flush=True); return False
    finally: a.close()
def remove(iid):
    """take an import back out: its pages, figures and readings. The .cbz moves to Removed/, nothing is destroyed."""
    a=app(); j=a.execute('select * from import where id=?',(iid,)).fetchone()
    if not j: return
    if j['volume_id']:
        with main(True) as c:
            v=j['volume_id']; F='select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?'; ids=[r[0] for r in c.execute(F,(v,))]; P=[r[0] for r in c.execute('select id from page where volume_id=?',(v,))]
            c.execute(f'delete from pose where figure_id in({F})',(v,)); c.execute('delete from figure where page_id in(select id from page where volume_id=?)',(v,))
            for p in P: c.execute('delete from page_read where page_id=? or model=?',(p,f'copy of page {p}'))
            c.execute('delete from page where volume_id=?',(v,)); s=c.execute('select series_id from volume where id=?',(v,)).fetchone(); c.execute('delete from volume where id=?',(v,))
            if s and not c.execute('select 1 from volume where series_id=?',(s[0],)).fetchone() and not c.execute('select 1 from character where series_id=?',(s[0],)).fetchone(): c.execute('delete from series where id=?',(s[0],))
        c.close()
        for i in ids:
            for t in('review','pose3d','now','who','aside'): a.execute(f'delete from {t} where figure_id=?',(i,))
        p=os.path.join(ROOT,j['file'])
        if os.path.exists(p):
            os.makedirs(ROOT+'/Removed',exist_ok=True); q=ROOT+'/Removed/'+clean(j['series'])+' - '+os.path.basename(p); k=2
            while os.path.exists(q): q=ROOT+'/Removed/'+clean(j['series'])+f' - {k} '+os.path.basename(p); k+=1
            os.replace(p,q)
            try: os.rmdir(os.path.dirname(p))
            except OSError: pass
    a.execute('delete from import where id=?',(iid,)); a.commit(); a.close(); IX.drop()
