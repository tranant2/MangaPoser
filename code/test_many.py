"""Several cloud scans at once, and chapters that would be scanned twice. Free, offline: pretend scans that hand in real results. Works on copies of the databases.
    uv run --no-sync python code/test_many.py        needs some chapters that were scanned in the cloud"""
import os,sys,json,gzip,glob,shutil,sqlite3,tempfile,time; R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D=tempfile.mkdtemp(); os.makedirs(D+'/cloud')
for k,x in(('MANGA_DB','mangaposer.db'),('MANGA_APPDB','app.db')): a=sqlite3.connect(f'file:{R}/{x}?mode=ro',uri=True); b=sqlite3.connect(f'{D}/{x}'); a.backup(b); b.close(); a.close(); os.environ[k]=f'{D}/{x}'
sys.path[:0]=[R+'/app',R+'/code']; sys.argv=['server.py']; import server as S,cloud,machine; cloud.DIR=D+'/cloud'; S.setup(); machine.tables(); bad=[]
def ok(n,a,b): print('ok ' if a==b else 'BAD',n,a if len(str(a))<200 else '...'); a==b or bad.append(n)
def until(f,t=20):
    e=time.time()+t
    while not f() and time.time()<e: time.sleep(.05)
    return bool(f())
# a pretend scan: writes its job, hands in one result after the other, and waits while the file "wait" is there
open(D+'/scan.py','w').write("""import os,sys,json,time,shutil,hashlib
D,src,z=sys.argv[1],sys.argv[2],os.environ['MANGA_SLOT']; J=f'{D}/job{z}.json'; say=lambda **k:print('@'+json.dumps(k),flush=True)
if sys.argv[3]=='new': j=dict(files=[x.strip() for x in open(f'{D}/files{z}.txt')],got=[],pre=0,cap=1,at=time.time(),card=os.environ['MANGA_CARD'],model='sdpose'); j['total']=len(j['files'])
else: j=json.load(open(J))
def save(): json.dump(j,open(J+'.p','w')); os.replace(J+'.p',J)
save(); say(step='start')
def held():
    if os.path.exists(f'{D}/stop{z}'): os.remove(f'{D}/stop{z}'); j['over']='stopped'; save(); say(step='stopped'); sys.exit()
    return os.path.exists(D+'/wait')
while held(): print('',flush=True); time.sleep(.05)
for f in j['files']:
    if f in j['got']: continue
    held(); k=hashlib.sha1(f.encode()).hexdigest()[:16]+'.json.gz'; shutil.copyfile(f'{src}/{k}',f'{D}/{k}'); j['got'].append(f); save(); say(step='chapter',file=f,n=len(j['got']),total=j['total'],spent=.01)
j['over']='done'; save(); say(step='done')
""")
real=cloud.launch; cloud.cmd=lambda:['modal','modal','modal','modal']; cloud.CK.update(env=True,ok=True); cloud.os.path.expanduser=lambda p:__file__ if p=='~/.modal.toml' else p
cloud.launch=lambda a,r=None,card='':real([sys.executable,D+'/scan.py',D+'/cloud',R+'/cache/cloud','back' if 'cloud_follow.py' in a[-1] else 'new'],r,card); cloud.back.__globals__['keep_sharing']=lambda d:None
L=[]
for p in sorted(glob.glob(R+'/cache/cloud/*.json.gz'),key=os.path.getsize)[20:]:
    f=json.load(gzip.open(p,'rt'))['file']
    if os.path.exists(f'{R}/{f}'): L.append(f)
    if len(L)==15: break
c=sqlite3.connect(D+'/mangaposer.db'); id_=lambda f:c.execute('select id from volume where file=?',(f,)).fetchone()[0]
n_=lambda:sum(bool(c.execute("select 1 from page_read r join page p on p.id=r.page_id where p.volume_id=? limit 1",(id_(f),)).fetchone()) for f in L)
for f in L:
    v=id_(f); F='(select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?)'
    for q in(f'delete from pose where figure_id in{F}','delete from page_read where page_id in(select id from page where volume_id=?)',f'delete from figure where id in{F}'): c.execute(q,(v,))
c.commit(); G=[L[i::5] for i in range(5)]; back=[]; go=lambda F,card='L40S',model='sdpose':(cloud.choose('Modal',card),cloud.start(F,1.,False,back.append,model=model))[1]
def why(F,p='Modal',card='L40S'):
    cloud.choose(p,card)
    try: return cloud.start(F,1.,False,back.append)
    except cloud.Left as e: return str(e)
open(D+'/cloud/wait','w').close()
ok('five scans at once',[go(F,k,m) for F,k,m in zip(G,('L40S','A10','L4','L40S','L40S'),('sdpose','sdpose','dwpose','sdpose_l','sdpose'))],[True]*5); ok('each with its own files',len({r['slot'] for r in cloud.runs()}),5); ok('cards and models',sorted((r['card'],r['model']) for r in cloud.runs())[0:2],[('A10','sdpose'),('L4','dwpose')])
ok('the sixth has to wait',why(['library/x/y.cbz'])[:27],'Modal already runs 5 scans,'); ok('the same chapters again',why(G[0]),'These chapters are being scanned already.'); ok('shown',[cloud.state()['room'],len([r for r in cloud.state()['runs'] if r['running']])],[dict(Modal=[5,5],Runpod=[0,1]),5])
ok('not offered for another scan',S.picked({x['id'] for x in S.library()},'cloud',[]) and [f for _,f in S.picked({x['id'] for x in S.library()},'cloud',[]) if f in L],[])
until(lambda:all(os.path.exists(f"{D}/cloud/job{r['slot']}.json") for r in cloud.RS[:5])); z=next(r for r in cloud.RS if r['files']==G[4]); cloud.stop(z['slot']); ok('stopping one',[until(lambda:not cloud.live(z)),len(cloud.runs())],[True,4])
cloud.leave(); until(lambda:not cloud.runs()); os.remove(D+'/cloud/wait'); ok('the app starts again and picks up all four',cloud.resume(back.append),4)
ok('all are done',until(lambda:not cloud.runs() and len(back)==12,60),True); ok('results in the library, also when they come together',[n_(),len(set(back)),len(cloud.added())],[12,12,12]); ok('no error',[r['error'] for r in cloud.RS if r['error']],[]); ok('kept in the history',len({h['id'] for h in machine.past()}),len(machine.past()))
ok('a place is free again',go(G[4]),True); until(lambda:not cloud.runs()); ok('and that one too',n_(),15)
# twice
v=[id_(f) for f in L]; os.makedirs(D+'/l'); x=c.execute('select series_id from volume where id=?',(v[0],)).fetchone()[0]; shutil.copyfile(f'{R}/{L[0]}',D+'/l/Other name.cbz'); shutil.copyfile(f'{R}/{L[1]}',D+'/l/Vol. 3 Ch. 98765.cbz'); shutil.copyfile(f'{R}/{L[2]}',D+'/l/Ch. 98765.cbz'); import zipfile; z=zipfile.ZipFile(D+'/l/Vol. 4 Ch. 98765.cbz','w'); [z.writestr(f'{i}.png',os.urandom(99)) for i in range(20)]; z.close()
for n,ch in(('Other name',''),('Vol. 3 Ch. 98765','98765'),('Vol. 4 Ch. 98765','98765'),('Ch. 98765','98765')): c.execute('insert into volume(series_id,file,chapter) values(?,?,?)',(x,f'{D}/l/{n}.cbz',ch))
c.commit(); S._w.clear(); N=c.execute("select id,file from volume where file like ?",(D+'/l/%',)).fetchall(); pages=S.prints; T={os.path.basename(dict(N)[t['id']]):(t['why'],t['now']) for t in S.twice(N)}
ok('same pages under another name',T.get('Other name.cbz'),('pages','done')); ok('the same number with and without a volume',T.get('Ch. 98765.cbz') is not None,True); ok('the same number in another volume is no duplicate',[k for k in T if 'Vol. 4' in k and T[k][0]=='number'],[])
P,q=S.once(N,{}); ok('asks first',[bool(q),q['of']],[True,4]); ok('skip, only the new one is left',[os.path.basename(f) for _,f in S.once(N,dict(dup='skip'))[0]],['Vol. 4 Ch. 98765.cbz']); ok('all',len(S.once(N,dict(dup='all'))[0]),4)
shutil.rmtree(D); print('all good' if not bad else f'{len(bad)} BAD: {bad}',flush=True); os._exit(bool(bad))
