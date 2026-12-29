"""One-time tidy-up of the library, done when the app starts and nothing is being scanned.
  library/<series title>/Ch. 12.cbz   for every chapter. Files are moved, never rewritten. The old and new place of each file is kept in results/moved_files.json.
  library/open-mantra (loose pictures) becomes one .cbz per series; the originals move to sources/open-mantra."""
from core import *; from importer import clean
LOG=ROOT+'/results/moved_files.json'
def plan():
    c=main(); V=c.execute('select v.*,s.name sname,coalesce(s.title,s.name) stitle from volume v join series s on s.id=v.series_id order by v.id').fetchall(); c.close(); out=[]; used=set()
    for v in V:
        if not v['file']: continue
        n=os.path.basename(v['file']); m=re.match(r'^(?:Bato|Mangakakalot)_(Ch\. [\d.]+\.cbz)$',n); f=os.path.join('library',clean(v['stitle']),m.group(1) if m else n)
        if f!=v['file'] and f not in used and f not in {x['file'] for x in V}: used.add(f); out.append((v['id'],v['file'],f))
    return out
def mantra():
    d=LIB+'/open-mantra'
    if not os.path.isdir(d+'/images'): return
    c=main(True); done=True
    for s in c.execute("select v.id vid,s.id sid,s.name,coalesce(s.title,s.name) title from series s join volume v on v.series_id=s.id where v.file is null").fetchall():
        g=f"{d}/images/{s['name']}/ja"
        if not os.path.isdir(g): continue
        N=sorted((n for n in os.listdir(g) if n.lower().endswith(IMG) and n[0]!='.'),key=natural); f=os.path.join('library',clean(s['title']),'Ch. 1.cbz'); p=os.path.join(ROOT,f); os.makedirs(os.path.dirname(p),exist_ok=True)
        with zipfile.ZipFile(p+'.part','w',zipfile.ZIP_STORED) as z: [z.write(os.path.join(g,n),n) for n in N]
        ok=zipfile.ZipFile(p+'.part'); good=len(ok.namelist())==len(N) and ok.testzip() is None; ok.close()
        if not good: os.remove(p+'.part'); done=False; continue
        os.replace(p+'.part',p); old=f"library/open-mantra/images/{s['name']}/ja/"
        c.execute('update page set file=?||substr(file,?) where volume_id=? and file like ?',(f+'::',len(old)+1,s['vid'],old+'%')); c.execute("update volume set file=?,chapter='1' where id=?",(f,s['vid'])); c.execute('update series set name=? where id=?',(clean(s['title']),s['sid'])); c.commit()
    left=c.execute("select count(*) from page where file like 'library/open-mantra/%'").fetchone()[0]; c.close()
    if done and not left: os.makedirs(ROOT+'/sources',exist_ok=True); os.replace(d,ROOT+'/sources/open-mantra')
def run():
    if other_reader(): return
    mantra(); P=plan()
    if P:
        print(f'Tidying the library: {len(P)} chapters…',flush=True); log=json.load(open(LOG)) if os.path.exists(LOG) else {}; log.update({a:b for _,a,b in P}); os.makedirs(os.path.dirname(LOG),exist_ok=True); json.dump(log,open(LOG,'w'),indent=0,ensure_ascii=False); c=main(True)
        for v,a,b in P:      # one chapter at a time: move the file, then the database. If stopped in between, the next start finishes it
            x,y=os.path.join(ROOT,a),os.path.join(ROOT,b); os.makedirs(os.path.dirname(y),exist_ok=True)
            if os.path.exists(x) and not os.path.exists(y): os.rename(x,y)
            if not os.path.exists(y): continue
            c.execute('update page set file=?||substr(file,?) where volume_id=? and substr(file,1,?)=?',(b+'::',len(a)+3,v,len(a)+2,a+'::')); c.execute('update volume set file=? where id=?',(b,v)); c.commit()
        c.close()
    c=main(True)      # the folder name is the series name the scanner looks for
    for s in c.execute('select id,name,coalesce(title,name) title from series').fetchall():
        F={r[0].split('/')[1] for r in c.execute("select file from volume where series_id=? and file like 'library/%'",(s['id'],))}
        if len(F)==1 and s['name'] not in F: c.execute('update series set name=? where id=?',(F.pop(),s['id']))
    c.commit(); c.close(); log=json.load(open(LOG)) if os.path.exists(LOG) else {}
    for d in {os.path.dirname(a) for a in log}:
        q=os.path.join(ROOT,d)
        if os.path.isdir(q) and not [n for n in os.listdir(q) if n!='.DS_Store']: [os.remove(os.path.join(q,n)) for n in os.listdir(q)]; os.rmdir(q)
    if P:      # test files that point at pages by name
        for d in(CACHE,CACHE+'/check'):
            for n in(os.listdir(d) if os.path.isdir(d) else []):
                if n.endswith('.json'):
                    t=open(os.path.join(d,n),encoding='utf8').read(); u=t
                    for a,b in log.items(): u=u.replace(json.dumps(a+'::')[1:-1],json.dumps(b+'::')[1:-1]).replace(a+'::',b+'::')
                    if u!=t: open(os.path.join(d,n),'w',encoding='utf8').write(u)
        print('Library tidied.',flush=True)
    i=ROOT+'/Inbox'      # the old import folder, only if nothing was ever put in it
    if os.path.isdir(i) and not any(f!='.DS_Store' for _,_,F in os.walk(i) for f in F): import shutil; shutil.rmtree(i)
