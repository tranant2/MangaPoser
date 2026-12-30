"""Two pretend computers and a pretend Modal storage: do results travel, and does nothing else change? Free, offline. Works on copies in a temporary folder.
    uv run --no-sync python code/test_share.py        needs one chapter that was scanned in the cloud"""
import os,sys,json,gzip,glob,shutil,sqlite3,subprocess,tempfile
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv)<2:
    D=tempfile.mkdtemp(); os.makedirs(D+'/modal/results'); os.makedirs(D+'/py')
    open(D+'/py/modal.py','w').write('''import os
from types import SimpleNamespace as N
D=os.environ['FAKE_MODAL']
class Volume:
    from_name=staticmethod(lambda *a,**k:Volume())
    def listdir(s,p): return [N(path=p.strip('/')+'/'+f,size=os.path.getsize(D+p+'/'+f),mtime=int(os.path.getmtime(D+p+'/'+f))) for f in os.listdir(D+p)]
    def read_file(s,p): yield open(D+p,'rb').read()
    def batch_upload(s,force=False): return s
    def __enter__(s): return s
    def __exit__(s,*a): pass
    def put_file(s,a,b): import shutil; os.makedirs(os.path.dirname(D+b),exist_ok=True); shutil.copyfile(a,D+b); print('@{"put":1}',flush=True)
''')
    sys.path.insert(0,R+'/code'); from cloud_follow import key; C=[]
    for p in sorted(glob.glob(R+'/cache/cloud/*.json.gz'),key=os.path.getsize):
        o=json.load(gzip.open(p,'rt'))
        if len(o['pages'])>4 and o.get('bodies',True) and sum(len(q.get('figs',[])) for q in o['pages'])>8 and os.path.exists(f"{R}/{o['file']}"): C.append(o)
        if len(C)==4: break
    same,other,gone,had=C; print([o['file'] for o in C])
    for m in('A','B'):
        os.makedirs(f'{D}/{m}/cache/cloud')
        for x in('app','code'): shutil.copytree(f'{R}/{x}',f'{D}/{m}/{x}',ignore=shutil.ignore_patterns('__pycache__'))
        for x in('mangaposer.db','app.db'): a=sqlite3.connect(f'file:{R}/{x}?mode=ro',uri=True); b=sqlite3.connect(f'{D}/{m}/{x}'); a.backup(b); b.close(); a.close()
        for o in C: os.makedirs(os.path.dirname(f"{D}/{m}/{o['file']}"),exist_ok=True); shutil.copyfile(f"{R}/{o['file']}",f"{D}/{m}/{o['file']}")
    for o in C: o['provider']='Runpod'; json.dump(o,gzip.open(f"{D}/A/cache/cloud/{key(o['file'])}.json.gz",'wt'))
    # computer B: 'same' not scanned; 'other' not scanned and with another name; 'gone' isn't there at all; 'had' was scanned already
    new=os.path.dirname(other['file'])+'/Another name.cbz'; c=sqlite3.connect(D+'/B/mangaposer.db'); os.rename(f"{D}/B/{other['file']}",f'{D}/B/{new}'); os.remove(f"{D}/B/{gone['file']}")
    for o in(same,other,gone):
        v=c.execute('select id from volume where file=?',(o['file'],)).fetchone()[0]; F='(select f.id from figure f join page p on p.id=f.page_id where p.volume_id=?)'
        c.execute('delete from pose where figure_id in'+F,(v,)); c.execute('delete from page_read where page_id in(select id from page where volume_id=?)',(v,)); c.execute('delete from figure where id in'+F,(v,)); c.execute('delete from page where volume_id=?',(v,))
    c.execute('update volume set file=? where file=?',(new,other['file'])); c.execute('delete from volume where file=?',(gone['file'],)); c.commit(); c.close()
    def run(m,*a):
        r=subprocess.run([sys.executable,f'{D}/{m}/code/test_share.py',*a],capture_output=True,text=True,env=dict(os.environ,PYTHONPATH=D+'/py',FAKE_MODAL=D+'/modal',MANGA_DB=f'{D}/{m}/mangaposer.db',MANGA_APPDB=f'{D}/{m}/app.db'))
        if r.returncode: print(r.stdout[-3000:],r.stderr[-3000:]); sys.exit(1)
        print(m,r.stdout.strip()); return json.loads(r.stdout.strip().splitlines()[-1])
    poses=lambda m,f:sqlite3.connect(f'{D}/{m}/mangaposer.db').execute("select count(*) from pose q join figure f on f.id=q.figure_id join page p on p.id=f.page_id join volume v on v.id=p.volume_id where v.file=? and q.source='sam3d_body'",(f,)).fetchone()[0]
    before=poses('B',had['file']); a=run('A','go'); assert len(os.listdir(D+'/modal/results'))==4,'sent'; assert a['n']==0 and a['ids']==['testA'],a
    t={f:os.stat(f'{D}/modal/results/{f}').st_mtime_ns for f in os.listdir(D+'/modal/results')}
    b=run('B','go'); assert b['n']==2 and b['lost']==1,b; assert poses('B',same['file'])>0 and poses('B',new)>0,'poses'; assert poses('B',had['file'])==before
    want=lambda o:sum(bool(q.get('d')) for p in o['pages'] for q in p.get('figs',[])); al=lambda f:poses('B',f)+len({r[0] for r in sqlite3.connect(D+'/B/app.db').execute("select figure_id from aside where source='sam3d_body'")}&{r[0] for r in sqlite3.connect(D+'/B/mangaposer.db').execute('select f.id from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id where v.file=?',(f,))}); print('poses, with background characters',want(same),al(same['file']),want(other),al(new)); assert (al(same['file']),al(new))==(want(same),want(other)),'a pose was lost'
    b=run('B','go'); assert b['n']==2 and b['lost']==1,'nothing twice'; assert b['ids']==['testA','testB'],b; a=run('A','go'); assert a['ids']==['testA','testB'],'timings of the other computer'; n=a['hist']; assert run('A','go')['hist']==n,'timings counted twice'; assert t=={f:os.stat(f'{D}/modal/results/{f}').st_mtime_ns for f in os.listdir(D+'/modal/results')},'going round in circles'
    # the missing chapter is imported later, so its result has to find it
    os.makedirs(os.path.dirname(f"{D}/B/{gone['file']}"),exist_ok=True); g=os.path.dirname(gone['file'])+'/Later.cbz'; shutil.copyfile(f"{R}/{gone['file']}",f'{D}/B/{g}'); c=sqlite3.connect(D+'/B/mangaposer.db'); s=c.execute('select series_id from volume where file=?',(same['file'],)).fetchone()[0]; c.execute('insert into volume(series_id,title,file) values(?,?,?)',(s,'Later',g)); c.commit(); c.close()
    b=run('B','go'); assert b['n']==3 and b['lost']==0,b; assert poses('B',g)>0
    b=run('B','seen'); assert b['n']==0; shutil.rmtree(D); print('all good')
else:
    sys.path.insert(0,R+'/app'); import cloud,cast,machine; m='test'+os.path.basename(R); machine._me.update(id=m); machine.tables(); cast.tables(); machine.log([dict(id=m,machine=m,chapter='c',joints='dwpose',bodies=1,pace='full',pages=20,sec=100,cost=0,at='2026-12-29')]); cloud.cmd=lambda:['env','modal']; cloud.os.path.expanduser=lambda p:p if p[:2]!='~/' else __file__
    if sys.argv[1]=='seen': cloud.arrived(True)
    else: cloud.share(lambda f:print('added',f))
    print(json.dumps(dict(n=cloud.arrived()['n'],poses=cloud.arrived()['poses'],lost=cloud.SH['lost'],hist=len(machine.past()),ids=sorted(h['machine'] for h in machine.past() if h['machine'][:4]=='test'))))
