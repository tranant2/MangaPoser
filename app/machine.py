"""Which computer is this, which machine scanned what and how fast, when a scan has to wait, and "Test this computer".
Every machine that ever scanned has a row in the table machine of app.db: a computer under a fingerprint of its own (so a copy of the library on another
Mac adds a row), a rented card as provider-card, like modal-l40s. A new provider only needs its card and price in PRICE in cloud.py."""
import hashlib,platform,shutil,signal,tempfile; from core import *
NOW,SAID,STOP=CACHE+'/test_now.json',CACHE+'/test_said.txt',CACHE+'/pass1_stop'; STEPS=('find','joints','who','body'); PP=os.getppid(); NEED=4.5e9; ROOM=6e9      # memory and disk that must be free before a test
def tool(n): return shutil.which(n) or next((p for p in(f'/usr/sbin/{n}',f'/usr/bin/{n}',f'/sbin/{n}') if os.path.exists(p)),None)
def ask(n,*a,t=8):
    """what a small system program says, or '' when there is no such program here"""
    p=tool(n)
    try: return subprocess.run([p,*a],capture_output=True,text=True,timeout=t).stdout if p else ''
    except Exception: return ''
def first(p,s,d=''): m=re.search(p,s,re.M); return m[1].strip() if m else d
def text(p):
    try: return open(p,encoding='utf8',errors='ignore').read()
    except OSError: return ''
# ---- this computer ----
def memory():
    try: return os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')
    except (ValueError,OSError,AttributeError): return win()[0]
def win():
    """Windows: memory in all, and free"""
    try:
        import ctypes as t; b=(t.c_ulonglong*8)(); t.cast(b,t.POINTER(t.c_ulong))[0]=64; t.windll.kernel32.GlobalMemoryStatusEx(b); return b[1],b[2]
    except Exception: return 0,0
def spare():
    """memory that programs can still get, in bytes. None: not known"""
    if sys.platform=='darwin':
        s=ask('vm_stat'); z=int(first(r'page size of (\d+)',s,'0')); n=sum(int(first(rf'^Pages {k}:\s+(\d+)',s,'0')) for k in('free','inactive','speculative','purgeable')); return n*z or None
    m=first(r'^MemAvailable:\s+(\d+)',text('/proc/meminfo')); return int(m)*1024 if m else win()[1] or None
_me={}
def me():
    """what this computer is. Anything it doesn't tell is left empty"""
    if _me: return _me
    import uuid; d=dict(kind='computer',cores=os.cpu_count(),ram=round(memory()/2**30) or None)
    if sys.platform=='darwin':
        L=range(3); s=ask('sysctl','hw.model','hw.memsize','hw.physicalcpu','machdep.cpu.brand_string',*(f'hw.perflevel{i}.{k}' for i in L for k in('name','physicalcpu'))); g=lambda k:first(rf'^{re.escape(k)}: (.+)$',s); p=ask('system_profiler','SPHardwareDataType',t=20)
        u=first(r'"IOPlatformUUID" = "([^"]+)"',ask('ioreg','-rd1','-c','IOPlatformExpertDevice')) or first(r'Hardware UUID: (.+)',p); d.update(model=g('hw.model'),name=first(r'Model Name: (.+)',p) or ('MacBook' if 'Book' in g('hw.model') else 'Mac'),chip=(g('machdep.cpu.brand_string') or first(r'Chip: (.+)',p)).replace('Apple ',''),os=('macOS '+(ask('sw_vers','-productVersion').strip() or platform.mac_ver()[0])).strip())
        K=[(int(g(f'hw.perflevel{i}.physicalcpu')),(g(f'hw.perflevel{i}.name') or('performance','efficiency','other')[i]).lower()) for i in L if g(f'hw.perflevel{i}.physicalcpu').isdigit()]; d['split']=' + '.join(f'{n} {k}' for n,k in K) or first(r'Total Number of Cores: \d+ \((.+)\)',p); d['ram']=round(int(g('hw.memsize') or 0)/2**30) or d['ram']; d['cores']=int(g('hw.physicalcpu') or 0) or d['cores']; d['laptop']='Book' in d['name']+d['model']
    elif sys.platform=='win32':
        r=lambda k,v:first(rf'{v}\s+REG_SZ\s+(.+)',ask('reg','query',k,'/v',v)); u=r(r'HKLM\SOFTWARE\Microsoft\Cryptography','MachineGuid'); d.update(model=r(r'HKLM\HARDWARE\DESCRIPTION\System\BIOS','SystemProductName'),name='Windows computer',chip=r(r'HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0','ProcessorNameString') or platform.processor(),os=f'Windows {platform.release()}')
    else: u=text('/etc/machine-id').strip(); d.update(model=text('/sys/class/dmi/id/product_name').strip(),name='Linux computer',chip=first(r'^model name\s*:\s*(.+)$',text('/proc/cpuinfo')) or platform.machine(),os=first(r'^PRETTY_NAME="?([^"\n]+)',text('/etc/os-release')) or 'Linux')
    _me.update({k:v for k,v in d.items() if v not in(None,'')},id=hashlib.sha256(f'mangaposer {u or f"{platform.node()} {uuid.getnode()}"}'.encode()).hexdigest()[:12]); return _me      # a fingerprint, so no serial number is kept
def disk():
    try: u=shutil.disk_usage(ROOT); return dict(disk=round(u.total/1e9),free=round(u.free/1e9))
    except OSError: return {}
# ---- who scanned what ----
def tables():
    a=app(); a.execute('create table if not exists machine(id text primary key,place text,info text,test text,at text)'); H=[r[1] for r in a.execute('pragma table_info(work)')]
    a.execute('create table if not exists spend(provider text,hour text,cost real,primary key(provider,hour))')      # what Modal and Runpod really charged, hour by hour in UTC
    a.execute('create table if not exists history(id text primary key,machine text,chapter text,joints text,bodies int,pace text,pages int,figures int,poses int,sec real,cost real,t_find real,t_joints real,t_who real,t_body real,at text)')      # every timed scan, also of chapters that were scanned again later, and of your other computers. Never overwritten
    for k in('machine text','born text','pages int','figures int','poses int',*(x+' real' for x in STEPS)):
        if k.split()[0] not in H: a.execute(f'alter table work add column {k}')
    a.commit(); a.close()
def keep(i,place,info): a=app(); a.execute("insert into machine(id,place,info,at) values(?,?,?,datetime('now','localtime')) on conflict(id) do update set info=excluded.info,at=excluded.at",(i,place,json.dumps(info))); a.commit(); a.close(); return i
def cardid(provider,name): return re.sub(r'[^a-z0-9]+','-',f'{provider} {name}'.lower())
def card(provider,name,memory,hour): return keep(cardid(provider,name),'cloud',dict(kind='card',provider=provider,name=name,ram=memory,hour=round(hour,3)))
def sign(cloud_id):
    """at the start of the app: this computer gets its row, and scans from before machines were noted are given to it, or to the only card there was then"""
    import gpu; m=me(); a=app(); others=a.execute("select count(*) from machine where place='mac' and id<>?",(m['id'],)).fetchone()[0]; a.close(); keep(m['id'],'mac',{**m,**disk()}); gpu.mine(m['id'],not others); a=app()
    for p,i in(('mac',m['id']),('cloud',cloud_id)): a.execute('update work set machine=? where machine is null and place=?',(i,p))
    a.execute("update work set pace='part' where pages is null and volume_id in(select volume_id from scan where state='find' union select volume_id from import where state='reading')")      # the app was closed while pages were read: the time of that part is not known
    a.commit(); a.close()
def settle(L):
    """finished chapters without a note (scanned in Terminal, or by an older version) are noted without a time, and counts that are missing are filled in. L: library()"""
    a=app(); a.executemany("insert or ignore into work(volume_id,place,machine,pace,at) values(?,'mac',?,'part',datetime('now','localtime'))",[(k['id'],me()['id']) for x in L for k in x['chapters'] if k['p']>=100 and k['by']=='mac' and not k['state']]); a.commit(); P={k['id'] for x in L for k in x['chapters'] if k['p']>=100}; V=[r[0] for r in a.execute('select volume_id from work where pages is null') if r[0] in P]; a.close(); finish(V)
def finish(V):
    """a chapter is done: count its pages, figures and poses. Only chapters with these counts are called done"""
    if not V: return
    c=main(); a=app(); side={r[0] for r in a.execute('select figure_id from pose3d')}; O=[]
    for v in V:
        n=c.execute('select count(*) from page p join page_read r on r.page_id=p.id where p.volume_id=?',(v,)).fetchone()[0]; F=c.execute("select f.id,exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body') from figure f join page p on p.id=f.page_id where p.volume_id=? and f.pose_chance is not null",(v,)).fetchall(); O.append((n,len(F),sum(bool(d) or i in side for i,d in F),v))
    a.executemany('update work set pages=?,figures=?,poses=? where volume_id=?',O); a.commit(); a.close(); c.close(); mine(V)
HC='id machine chapter joints bodies pace pages figures poses sec cost t_find t_joints t_who t_body at'.split()
def log(R,own=True):
    """rows for the history. The same scan has the same id on every computer, so it counts once. own=False: from another computer, whose list may have grown"""
    a=app(); a.executemany(f"insert or {'ignore' if own is None else 'replace'} into history({','.join(HC)}) values({','.join('?'*len(HC))})",[[r.get(k) for k in HC] for r in R]); a.commit(); a.close()
def chap(f): return hashlib.sha1(f.encode()).hexdigest()[:16]
def mine(V):
    """chapters this computer has read, into the history"""
    a=app(); W=[dict(r) for r in a.execute(f"select * from work where place='mac' and sec>0 and pages>0 and volume_id in({','.join(str(int(v)) for v in V)})")]; a.close(); c=main(); N=dict(c.execute('select id,file from volume').fetchall()); c.close()
    log([dict(id=hashlib.sha1(f"{w['machine']}|{chap(N[w['volume_id']])}|{w['born'] or ''}".encode()).hexdigest()[:16],machine=w['machine'],chapter=chap(N[w['volume_id']]),joints='dwpose',bodies=int(bool(w['body'])),pace=w['pace'] or 'full',pages=w['pages'],figures=w['figures'],poses=w['poses'],sec=w['sec'],cost=0,at=w['at'],**{'t_'+k:w[k] for k in STEPS}) for w in W if w['volume_id'] in N])
def past(what='*'): a=app(); R=[dict(r) for r in a.execute(f'select {what} from history')]; a.close(); return R
def pack(ids):
    """the history and the machines in it, for your other computers"""
    a=app(); M=[dict(r) for r in a.execute('select * from machine')]; a.close(); R=past(); U={r['machine'] for r in R if r['machine'] in ids or r['machine']==me()['id']}; return dict(rows=sorted([r for r in R if r['machine'] in U],key=lambda r:r['id']),machines=sorted([m for m in M if m['id'] in U|{me()['id']}],key=lambda m:m['id']))
def merge(d):
    """the list of another computer"""
    i=me()['id']; R=[r for r in d['rows'] if r.get('id') and r.get('pages') and r['machine']!=i]; mac={m['id'] for m in d['machines'] if m['place']=='mac'}; log([r for r in R if r['machine'] in mac],False); log([r for r in R if r['machine'] not in mac],None)
    a=app(); a.executemany('insert into machine(id,place,info,test,at) values(?,?,?,?,?) on conflict(id) do update set info=excluded.info,test=coalesce(excluded.test,test),at=excluded.at where place=\'mac\'',[(m['id'],m['place'],m['info'],m['test'],m['at']) for m in d['machines'] if m['id']!=i]); a.commit(); a.close()
def worked(vid,place,sec,cost=0,new=False,by=None,part=False,**T):
    """note where a chapter was scanned and how long it took, in all and for each step. The comparison counts this.
    pace says at which speed. 'part' (some pages were read before) and 'mixed' (two speeds, or two computers) are left out of the averages"""
    by=by or me()['id']; a=app(); r=None if new else a.execute('select place,machine,pages,coalesce(pace,?) pace from work where volume_id=?',('full',vid)).fetchone(); p='part' if part or not new and not r else os.environ.get('MANGA_PACE','full')
    if new: a.execute('delete from work where volume_id=?',(vid,))
    if not r: a.execute(f"insert into work(volume_id,place,sec,cost,at,born,pace,machine,{','.join(STEPS)}) values(?,?,?,?,datetime('now','localtime'),datetime('now','localtime'),?,?,?,?,?,?)",(vid,place,sec,cost,p,by,*(T.get(k) for k in STEPS)))
    elif r['place']==place and (r['pages'] is None or r['machine']==by and r['pace'] in(p,'part','mixed')):      # a few more bodies, fitted later, don't change who did a finished chapter or its time
        a.execute("update work set sec=coalesce(sec,0)+?,cost=coalesce(cost,0)+?,at=datetime('now','localtime'),machine=?,pace=? where volume_id=?",(sec,cost,by,r['pace'] if r['pace'] in('part','mixed') else p if (p,by)==(r['pace'],r['machine'] or by) else 'mixed',vid)); [a.execute(f'update work set {k}=coalesce({k},0)+? where volume_id=?',(T[k],vid)) for k in STEPS if T.get(k)]
    a.commit(); a.close()
def fresh(vid):
    """before pages are read: a chapter that starts from nothing gets a new note, one with pages from before is marked as part"""
    c=main(); half=c.execute('select 1 from page_read r join page p on p.id=r.page_id where p.volume_id=? and r.model not like ? limit 1',(vid,'copy%')).fetchone(); c.close(); a=app(); had=a.execute('select 1 from work where volume_id=?',(vid,)).fetchone(); a.close()
    if not half or not had: worked(vid,'mac',0,0,not half,part=bool(half))
def spread(R):
    """seconds a page over chapters, and the standard deviation from chapter to chapter"""
    P=sum(r['pages'] for r in R)
    if not P: return None
    m=sum(r['sec'] for r in R)/P; return dict(page=m,sd=(sum(r['pages']*(r['sec']/r['pages']-m)**2 for r in R)/P)**.5 if len(R)>2 else None,n=len(R),pages=P)
def compare():
    """one row for each machine: what it did, how fast, how much that differs from chapter to chapter, and at what cost. From the history, so also what was scanned again later, and your other computers"""
    a=app(); M=[dict(r) for r in a.execute('select * from machine')]; a.close(); H=past(); out=[]
    for m in M:
        R=[h for h in H if h['machine']==m['id']]; here=m['id']==me()['id']; cl=m['place']=='cloud'; o=dict(id=m['id'],place=m['place'],here=here,info=json.loads(m['info']),test=json.loads(m['test']) if m['test'] else None,chapters=len({h['chapter'] for h in R}),scans=len(R),spent=sum(h['cost'] or 0 for h in R),**{k:sum(h[k] or 0 for h in R) for k in('pages','figures','poses')})
        if here: o['info'].update(disk())
        ok=[h for h in R if h['sec'] and h['pace'] not in('part','mixed')]; G={}
        for h in ok: G.setdefault((h['joints'],h['bodies'],h['pace']),[]).append(h)
        o['kinds']=sorted([dict(joints=j,bodies=b,pace=p,cost=1000*sum(h['cost'] or 0 for h in L)/sum(h['pages'] for h in L) if cl else 0,**spread(L)) for (j,b,p),L in G.items()],key=lambda x:-x['pages'])
        top=next((k for k in o['kinds'] if k['bodies'] and k['pace']!='quiet'),o['kinds'][0] if o['kinds'] else None); T=[h for h in ok if top and (h['joints'],h['bodies'],h['pace'])==(top['joints'],top['bodies'],top['pace']) and (h['t_find'] or h['t_body'])]; n=sum(h['pages'] for h in T)
        o['full']=top if top and top['pace']!='quiet' else None; o['quiet']=next((k for k in o['kinds'] if k['pace']=='quiet'),None); o['cost']=top['cost']/10 if cl and top else None if cl else 0; o['steps']={k:sum(h['t_'+k] or 0 for h in T)/n for k in STEPS} if n else None
        if R or here or o['test']: out.append(o)
    return sorted(out,key=lambda o:(not o['here'],o['place']=='cloud',-o['pages']))
# ---- waiting, and staying awake ----
def testing():
    try: return 'Waiting for the test of this computer' if any(os.path.exists(f) and time.time()-os.path.getmtime(f)<2400 for f in(NOW,CACHE+'/gpu_now.json')) else ''
    except OSError: return ''
def hold(p):
    """a reason for the scan to wait, or ''"""
    if p.get('paused'): return 'Paused'
    w=testing() or tight(); mac=sys.platform=='darwin'
    if w: return w
    if p['when']=='night' and 7<=time.localtime().tm_hour<23: return 'Waiting until 23:00'
    if p['when']=='away' and mac:
        i=first(r'"HIDIdleTime" = (\d+)',ask('ioreg','-c','IOHIDSystem','-d','4'))
        if i and int(i)<300e9: return 'Waiting until nobody has used this Mac for 5 minutes'
    if p['pace']=='quiet' and mac:
        if battery(): return 'Waiting for the power cable'
        if int(first(r'CPU_Speed_Limit\s*=\s*(\d+)',ask('pmset','-g','therm'),'100'))<100: return 'Letting the Mac cool down'
    return ''
def battery(): return 'Battery Power' in ask('pmset','-g','batt')
def wake(w):
    """should the Mac be kept awake? Always while it scans; while it waits only on the power cable, or a MacBook would run empty for nothing; never when paused"""
    return not w or not(w=='Paused' or 'disk' in w or battery())
def says(p,w):
    """the same in words, for the Scanning tab"""
    if sys.platform!='darwin': return 'Scanning stops while this computer sleeps, and goes on after.'
    if not wake(w): return 'The Mac may sleep while it’s paused.' if w=='Paused' else 'The Mac may sleep meanwhile.'
    return ('The Mac stays awake until then.' if w else 'The Mac stays awake while scanning.')+(' Leave the lid open: closed and on battery, it always sleeps.' if me().get('laptop') else '')
# ---- "Test this computer" ----
def ten():
    """ten pages, spread evenly over the whole library, so two computers with the same library get the same ones"""
    c=main(); L=[]
    for r in c.execute("select file from volume where file like '%.cbz' order by file"):
        try: N=names(r[0])
        except Exception: continue
        L+=[f'{r[0]}::{n}' for n in(N[2:-2] if len(N)>8 else N)]
    c.close(); k=min(10,len(L)); return [L[int((i+.5)*len(L)/k)] for i in range(k)]
def say(**k):
    with open(NOW+'.part','w') as f: json.dump(k,f)
    os.replace(NOW+'.part',NOW)
def look(refs,by):
    """find, joints and character, on every page. Says which bodies are left to fit"""
    import models as K,final_model as fm,cast; det,dw=K.FigureFinder(),K.DWPose(); T=dict(find=0.,joints=0.,who=0.); F=0; B=[]; cut=fm.CFG['has_pose']['cutoff']; im=K.imread(refs[0]); b=[0,0,im.shape[1],im.shape[0]]; det(im); dw(im,b); cast.vec(im,b)      # the first time is always slow, and isn't counted
    for n,ref in enumerate(refs):
        say(what=f'Finding figures with the {by}',n=n,total=len(refs))
        if os.getppid()!=PP: return
        im=K.imread(ref)
        if im is None: continue
        t=time.time(); R=det(im); T['find']+=time.time()-t; fc=[x for k,_,x in R if k=='face']
        for k,_,x in R:
            if k!='body' or x[3]-x[1]<80 or x[2]-x[0]<40: continue
            t=time.time(); z=K.COCO13(dw(im,x)); T['joints']+=time.time()-t; F+=1
            if fm.has_pose(fm.pose_features(z,x,fc))>=cut: t=time.time(); cast.vec(im,x); T['who']+=time.time()-t; B.append([ref,x])
    print('@'+json.dumps(dict(T,figures=F,bodies=B)),flush=True)
def body(B,by,cap=90):
    """3D bodies, the slow part: as many as fit in a minute and a half, at least three"""
    import models as K; s=K.SAM3D(); s(K.imread(B[0][0]),B[0][1]); t=0.; n=0
    for ref,b in B:
        say(what=f'Fitting 3D bodies with the {by}',n=n,total=len(B))
        if os.getppid()!=PP or n>=3 and t>cap: break
        im=K.imread(ref); a=time.time(); s(im,b); t+=time.time()-a; n+=1
    print('@'+json.dumps(dict(body=t/n,timed=n)),flush=True)
class Short(Exception): """the test can't go on, and why"""
def ready():
    """a reason not to test now, or ''"""
    if tight(): return tight().replace('Waiting: t','T')+'. Free some up, then test.'
    if shutil.disk_usage(ROOT).free<ROOM: return f'The test needs {ROOM/1e9:.0f} GB of free disk space.'
    m=spare()
    if m and m<NEED: return f'The test needs {NEED/1e9:.1f} GB of free memory, and {m/1e9:.1f} GB is free. Close some apps, then try again.'
    return '' if ten() else 'Add some manga first. The test uses ten pages from your library.'
def test():
    """each step is timed in a process of its own, watched all the time (see gpu.watch). Only the table machine is written, never a scan result"""
    import gpu; signal.signal(signal.SIGTERM,lambda *_:sys.exit(9)); w=ready()
    if w: raise Short(w)
    if sys.platform=='darwin' and tool('caffeinate'): subprocess.Popen([tool('caffeinate'),'-i','-w',str(os.getpid())])
    refs=ten(); m=me(); cuda=bool(os.environ.get('MANGA_GPU')); me_=os.path.abspath(__file__); no={k:v for k,v in os.environ.items() if k not in('MANGA_GPU','MANGA_WAY')}; note=''
    def part(k,x,by,env):
        o=gpu.watch([sys.executable,me_,k,json.dumps(x),by],1200,env,max(gpu.memory()*.4,5e9) if by=='processor' else None,spare)
        if o=='big': raise Short('The test was stopped, because memory or disk ran short. Close some apps, then try again.' if by=='processor' else 'The graphics chip needed too much memory.')
        if not o: raise Short('The test stopped early. Terminal may show why.')
        return o
    def both(by,env,L=None):
        o=part('look',refs,by,env); B=o['bodies']; L=L or B[::max(1,len(B)//12)][:12]; b=part('body',L,by,env) if L else dict(body=0,timed=0); return dict({k:o[k]/len(refs) for k in('find','joints','who')},figures=o['figures'],found=len(B),**b),L
    say(what='Getting ready',n=0,total=0)
    if not cuda and gpu.ways():
        if not gpu.sample(): note='The graphics chip can be tested after the first scan.'
        elif shutil.disk_usage(ROOT).free<gpu.DISK: note='The graphics chip was left out: that needs 12 GB of free disk space.'
        else: gpu.test(); os.path.exists(gpu.NOW) and os.remove(gpu.NOW); gpu.mine(m['id'],True)
    cpu,L=both('processor',dict(no,MANGA_WAY='["CPUExecutionProvider",{}]')); chip=None
    try: used=cuda or any(x['use'] for x in json.load(open(gpu.OUT))['models'].values())
    except Exception: used=False
    if used:
        try: chip=both('graphics card' if cuda else 'graphics chip',dict(no,**({'MANGA_GPU':'1'} if cuda else {})),L)[0]      # without MANGA_WAY every model runs where gpu.json says it is best
        except Short as x: note=str(x)
    c=main(); import final_model as fm; n=c.execute("select count(*) from page_read where model not like 'copy%'").fetchone()[0]; k=c.execute('select count(*) from figure where pose_chance>=?',(fm.CFG['has_pose']['cutoff'],)).fetchone()[0]; c.close(); rate=k/n if n>=100 else cpu['found']/len(refs)      # bodies on a page: over the whole library once enough of it is known
    for r in(cpu,chip):
        if r: r['one']=r['body']; r['body']=r['one']*rate; r['page']=sum(r[s] for s in STEPS)
    a=app(); a.execute('update machine set test=? where id=?',(json.dumps(dict(at=time.strftime('%Y-%m-%d'),pages=len(refs),rate=rate,cpu=cpu,chip=chip,note=note)),m['id'])); a.commit(); a.close()
if __name__=='__main__':
    k=sys.argv[1]
    if k in('look','body'): globals()[k](json.loads(sys.argv[2]),sys.argv[3])
    else:
        try: test()
        except Short as x: open(SAID,'w').write(str(x)); sys.exit(1)
        finally:
            for f in(NOW,NOW+'.part',CACHE+'/gpu_now.json'): os.path.exists(f) and os.remove(f)
