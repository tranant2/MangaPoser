"""Puts everything in mangaposer.db and app.db into the private git on this computer (.git-data). Nothing is uploaded. Used by save_data.command.
The databases are written down as sorted text, 10,000 rows to a file, and git keeps each version of a file only once. So a save adds what is new and
not the whole library again. Both databases are read as they were at one moment, also while a scan is writing.
    python code/save_data.py                          save
    python code/save_data.py --restore DIR [SAVE]     build the two databases again in the empty folder DIR. SAVE: a number from the list, the newest if left out"""
import base64,json,os,shutil,sqlite3,subprocess,sys,time; HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path.append(ROOT+'/app'); import store
P=dict(app=os.environ.get('MANGA_APPDB',ROOT+'/app.db'),mangaposer=os.environ.get('MANGA_DB',ROOT+'/mangaposer.db')); GIT=os.environ.get('MANGA_GIT',ROOT+'/.git-data'); STEP=10000; APART={'who':'vec'}      # who is who changes often, the looks never do, so they go into files of their own
def g(*a,data=None,ok=True):
    r=subprocess.run(['git','--git-dir='+GIT,'--work-tree='+ROOT,'-c','user.name=MangaPoser','-c','user.email=mangaposer@localhost','-c','core.autocrlf=false','-c','pack.windowMemory=100m','-c','pack.threads=2',*a],input=data,capture_output=True)
    if ok and r.returncode: raise SystemExit('Saving did not work: '+r.stderr.decode()[-400:])
    return r
def line(r): return json.dumps([{'b':base64.b64encode(v).decode()} if isinstance(v,bytes) else v for v in r],ensure_ascii=False,separators=(',',':'))
def back(l): return [base64.b64decode(v['b']) if isinstance(v,dict) else v for v in json.loads(l)]
def snapshot():
    """read connections that both stay at the same moment"""
    C={n:store.connect(p,False) for n,p in P.items() if os.path.exists(p)}; W={n:store.connect(P[n],False) for n in C}; v=lambda:[c.execute('pragma data_version').fetchone()[0] for c in W.values()]
    for _ in range(200):
        a=v(); [(c.execute('begin'),c.execute('select count(*) from sqlite_master').fetchone()) for c in C.values()]
        if v()==a: break
        [c.execute('rollback') for c in C.values()]; time.sleep(.05)
    [c.close() for c in W.values()]; return C
def files(n,c):
    """(name, text) for everything in one database"""
    S=[tuple(r) for r in c.execute("select type,name,sql from sqlite_master where sql is not null and name not like 'sqlite_%' order by type='table' desc,type='view',name")]; yield f'{n}/schema.json',json.dumps(dict(sql=S,**{k:c.execute(f'pragma {k}').fetchone()[0] for k in('user_version','page_size')}),indent=0,ensure_ascii=False)
    for t in [s[1] for s in S if s[0]=='table' and s[1]!='news']:
        cols=[r[1] for r in c.execute(f'pragma table_info("{t}")')]; x=APART.get(t)
        for part,L in((t,[k for k in cols if k!=x]),(f'{t}_{x}',[cols[0],x]))[:2 if x in cols else 1]:
            q=','.join(f'"{k}"' for k in L); at=None; B=[]; head=json.dumps(L)
            for r in c.execute(f'select {q} from "{t}" order by {"1,2" if len(L)>1 else "1"}'):
                k=r[0]//STEP if isinstance(r[0],int) else 0
                if k!=at:
                    if B: yield f'{n}/{part}/{at:05d}.jsonl','\n'.join([head]+B)+'\n'
                    at=k; B=[]
                B.append(line(r))
            if B: yield f'{n}/{part}/{at:05d}.jsonl','\n'.join([head]+B)+'\n'
def save():
    size=sum(os.path.getsize(p) for p in P.values() if os.path.exists(p))
    if shutil.disk_usage(ROOT).free<1.2*size+1e9: raise SystemExit('This disk is almost full, so nothing was saved. Free some space and try again.')
    if not os.path.exists(GIT+'/HEAD'): g('init','-q')
    print('Saving…',flush=True); C=snapshot(); I=[]
    for n,c in C.items():
        for f,t in files(n,c): I.append(f"100644 {g('hash-object','-w','--stdin',data=t.encode()).stdout.decode().strip()}\tdata/{f}\n")
    [c.close() for c in C.values()]; m=ROOT+'/results/moved_files.json'
    if os.path.exists(m): I.append(f"100644 {g('hash-object','-w','--stdin',data=open(m,'rb').read()).stdout.decode().strip()}\tresults/moved_files.json\n")
    g('read-tree','--empty'); g('update-index','--index-info',data=''.join(I).encode())
    if g('rev-parse','-q','--verify','HEAD',ok=False).returncode==0 and g('diff','--cached','--quiet',ok=False).returncode==0: print('Nothing new to save.')
    else: g('commit','-q','-m',time.strftime('Saved %Y-%m-%d %H:%M')); print('Saved.')
    print(g('log','--oneline','-5').stdout.decode(),end='')
def restore(d,at='HEAD'):
    os.makedirs(d,exist_ok=True); show=lambda f:g('cat-file','blob',f'{at}:{f}').stdout; T=g('ls-tree','-r','--name-only','-z',at).stdout.decode().split('\0')
    if any(os.path.exists(f'{d}/{n}.db') for n in P): raise SystemExit('There are databases in that folder already. Choose an empty one.')
    for n in P:
        o=f'{d}/{n}.db'
        if f'{n}.db' in T: open(o,'wb').write(show(f'{n}.db')); continue      # an older save, with the whole file in it
        if f'data/{n}/schema.json' not in T: continue
        s=json.loads(show(f'data/{n}/schema.json')); c=sqlite3.connect(o); c.execute(f"pragma page_size={s['page_size']}"); c.execute('pragma journal_mode=off'); [c.execute(q) for k,_,q in s['sql'] if k=='table']; late=[]
        for f in sorted(x for x in T if x.startswith(f'data/{n}/') and x.endswith('.jsonl')):
            t=f.split('/')[2]; L=show(f).decode().split('\n')[:-1]; K=json.loads(L[0]); own=next((a for a,b in APART.items() if t==f'{a}_{b}'),None)
            if own: late.append((f,own)); continue
            c.executemany(f'''insert into "{t}"({','.join(f'"{k}"' for k in K)}) values({','.join('?'*len(K))})''',map(back,L[1:]))
        for f,t in late: L=show(f).decode().split('\n')[:-1]; K=json.loads(L[0]); c.executemany(f'update "{t}" set "{K[1]}"=? where "{K[0]}"=?',(back(l)[::-1] for l in L[1:]))
        [c.execute(q) for k,_,q in s['sql'] if k!='table']; c.execute(f"pragma user_version={s['user_version']}"); c.commit(); ok=c.execute('pragma integrity_check').fetchone()[0]; c.close(); print(o,ok)
if __name__=='__main__': restore(*sys.argv[2:4]) if sys.argv[1:2]==['--restore'] and len(sys.argv)>2 else save()
