"""Reads every page in library/ into mangaposer.db with the final model. Your original files are only read.
Stop it any time (Ctrl+C, sleep, crash, restart) and run the same command again: finished pages and figures are never read twice.
    uv run python code/read_library.py --time          speed test, saves nothing, shows how long everything would take
    uv run python code/read_library.py --status        how much is done
    caffeinate -i uv run python code/read_library.py   read everything (caffeinate keeps the Mac awake)
    options: --only "Nozaki"  just files whose path contains this     --pages 50  stop pass 1 after 50 pages     --figures 100  stop pass 2 after 100 figures
Pass 1 finds the figures and their joints (saved after every page). Pass 2 reads each figure in 3D (saved after every figure).
A page counts as read by its fingerprint, not just its name: renamed or moved files are recognised and copies are skipped. New .cbz files in library/<series>/ are picked up by themselves."""
import argparse,glob,hashlib,json,re,sqlite3,subprocess,sys,time; from models import *; import final_model as fm; sys.path.append(ROOT+'/app'); import store
A=argparse.ArgumentParser(); A.add_argument('--time',action='store_true'); A.add_argument('--status',action='store_true'); A.add_argument('--only',default=''); A.add_argument('--pages',type=int,default=0); A.add_argument('--figures',type=int,default=0); A.add_argument('--pass',dest='p',type=int,default=0); a=A.parse_args()
MODEL='final 2026-12'; CUT=fm.CFG['has_pose']['cutoff']; db=store.connect(os.environ.get('MANGA_DB',ROOT+'/mangaposer.db')); db.row_factory=None; pack=store.pack_joints
def setup():
    for t,c in(('pose','parts3d text'),('pose','joint_conf text'),('figure','pose_chance real')):
        if c.split()[0] not in [r[1] for r in db.execute(f'pragma table_info({t})')]: db.execute(f'alter table {t} add column {c}')
    db.execute('create table if not exists page_read(page_id integer primary key references page(id),model text,at text default current_timestamp)'); store.ready_main(db)
    for p in sorted(glob.glob(ROOT+'/library/*/*.cbz')):
        f=os.path.relpath(p,ROOT)
        if not db.execute('select 1 from volume where file=?',(f,)).fetchone(): s=f.split(os.sep)[1]; db.execute('insert or ignore into series(name,title) select ?,? where not exists(select 1 from series where name=?)',(s,s,s)); c=re.search(r'Ch\. ([\d.]+)\.cbz$',f); db.execute('insert into volume(series_id,chapter,file) values((select id from series where name=?),?,?)',(s,c.group(1) if c else None,f))
    db.commit()
def pages():
    for v,f in db.execute("select id,file from volume where file like '%.cbz' order by id").fetchall():
        if a.only in f and os.path.exists(os.path.join(ROOT,f)):
            for m in sorted(zipfile.ZipFile(os.path.join(ROOT,f)).namelist()):
                if m.lower().endswith(('.webp','.jpg','.jpeg','.png')): yield v,f'{f}::{m}'
def todo(): done={r[0] for r in db.execute('select p.file from page_read r join page p on p.id=r.page_id')}; T=list(pages()); return T,[t for t in T if t[1] not in done]
Q3="from figure f join page p on p.id=f.page_id where f.pose_chance>=? and p.file like ? and not exists(select 1 from pose q where q.figure_id=f.id and q.source='sam3d_body')"
TOOK=dict(find=0.,joints=0.); PP=os.getppid(); halt=lambda:'MANGA_STOP' in os.environ and (os.path.exists(os.environ['MANGA_STOP']) or os.getppid()!=PP)      # the app asks to stop after this page, or is gone
def analyse(im,det,dw):
    t=time.time(); B=det(im); TOOK['find']+=time.time()-t; t=time.time(); fc=[b for k,_,b in B if k=='face']; o=[]
    for k,c,b in B:
        if k=='body' and b[3]-b[1]>=80 and b[2]-b[0]>=40: z=COCO13(dw(im,b)); o.append((c,b,z,fm.has_pose(fm.pose_features(z,b,fc))))
    TOOK['joints']+=time.time()-t; return [b for k,_,b in B if k=='frame'],o
def pass1():
    T,left=todo(); print('Pass 1, finding figures: %d of %d pages already done'%(len(T)-len(left),len(T)),flush=True); left=left[:a.pages] if a.pages else left
    if not left: return
    det,dw=FigureFinder(),DWPose(); t0=time.time()
    for n,(vid,ref) in enumerate(left,1):
        if halt(): break
        f,m=ref.split('::'); raw=zipfile.ZipFile(os.path.join(ROOT,f)).read(m); sha=hashlib.sha256(raw).hexdigest(); num=int(re.sub(r'\D','',m) or 0)
        same=db.execute('select id,file from page where sha256=? and file<>? limit 1',(sha,ref)).fetchone()
        if same:   # same picture, already in the database under another name
            of,_,om=same[1].partition('::'); gone=not os.path.exists(os.path.join(ROOT,of)) or (om and om not in zipfile.ZipFile(os.path.join(ROOT,of)).namelist())
            if gone: db.execute('update page set file=?,volume_id=?,number=? where id=?',(ref,vid,num,same[0]))      # renamed or moved: point to the new place
            else: pid=db.execute('insert into page(volume_id,number,file) values(?,?,?)',(vid,num,ref)).lastrowid; db.execute('insert into page_read(page_id,model) values(?,?)',(pid,f'copy of page {same[0]}'))
            db.commit()
            if not gone or db.execute('select 1 from page_read where page_id=?',(same[0],)).fetchone(): continue
        im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
        if im is None: print('could not open',ref,flush=True); continue
        frames,out=analyse(im,det,dw); r=db.execute('select id from page where file=?',(ref,)).fetchone()
        if r: pid=r[0]; db.execute('update page set panels=?,sha256=? where id=?',(json.dumps(frames),sha,pid))
        else: pid=db.execute('insert into page(volume_id,number,file,w,h,panels,sha256) values(?,?,?,?,?,?,?)',(vid,num,ref,im.shape[1],im.shape[0],json.dumps(frames),sha)).lastrowid
        old=db.execute('select id,x0,y0,x1,y1 from figure where page_id=?',(pid,)).fetchall()
        for c,b,z,p in out:
            cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; pn=next((i for i,q in enumerate(frames) if q[0]<=cx<=q[2] and q[1]<=cy<=q[3]),None); v=iou(b,[o[1:] for o in old]) if old else np.zeros(1)
            if v.max()>.9: fid=old[int(v.argmax())][0]; db.execute('update figure set pose_chance=?,panel=coalesce(panel,?) where id=?',(p,pn,fid)); db.execute("delete from pose where figure_id=? and source='dwpose_l'",(fid,))
            else: fid=db.execute('insert into figure(page_id,panel,x0,y0,x1,y1,detector,confidence,pose_chance) values(?,?,?,?,?,?,?,?,?)',(pid,pn,*b,'manga109_m + anime_person',c,p)).lastrowid
            db.execute('insert into pose(figure_id,source,joints,joint_conf) values(?,?,?,?)',(fid,'dwpose_l',pack(z),store.pack_conf(z[:,2])))
        db.execute('insert into page_read(page_id,model) values(?,?)',(pid,MODEL)); db.commit()   # page, figures and "done" mark are saved together or not at all
        if n%20==0 or n==len(left): e=(time.time()-t0)/n; print(f'  {n}/{len(left)} pages, {e:.1f} s each, about {e*(len(left)-n)/3600:.1f} hours left in pass 1',flush=True)
def pass2():
    k=(CUT,f'%{a.only}%'); R=db.execute('select f.id,p.file,f.x0,f.y0,f.x1,f.y1 '+Q3+' order by p.id,f.id',k).fetchall(); d=db.execute("select count(distinct figure_id) from pose where source='sam3d_body'").fetchone()[0]; print(f'Pass 2, reading poses in 3D: {d} figures already done, {len(R)} to go',flush=True); R=R[:a.figures] if a.figures else R
    if not R: return
    sam=SAM3D(); t0=time.time(); last=im=None
    for n,r in enumerate(R,1):
        if r[1]!=last: im=imread(r[1]); last=r[1]
        j,D=sam(im,r[2:]); db.execute('insert into pose(figure_id,source,joints,facing,parts3d) values(?,?,?,?,?)',(r[0],'sam3d_body',pack(j),int(round(np.degrees(np.arctan2(D[1,0],D[1,2]))))%360,store.pack_parts(D))); db.commit()
        if n%20==0 or n==len(R): e=(time.time()-t0)/n; print(f'  {n}/{len(R)} figures, {e:.1f} s each, about {e*(len(R)-n)/3600:.1f} hours left',flush=True)
if a.time:
    import gc; T=list(pages()); S=T[::max(1,len(T)//12)][:12]; det,dw=FigureFinder(),DWPose(); t=time.time(); O=[]
    for v,ref in S: im=imread(ref); O+=[(ref,b) for _,b,_,p in analyse(im,det,dw)[1] if p>=CUT]
    e1=(time.time()-t)/len(S); del det,dw; gc.collect(); sam=SAM3D(); t=time.time(); U=O[::max(1,len(O)//8)][:8]
    for ref,b in U: sam(imread(ref),b)
    e2=(time.time()-t)/max(1,len(U)); g=len(O)/len(S); print('%d pages. Pass 1: %.1f s a page, %.1f hours. Pass 2: %.1f s a figure, about %.1f figures a page, %.0f hours. Rough guess from %d pages.'%(len(T),e1,e1*len(T)/3600,e2,g,e2*g*len(T)/3600,len(S)))
elif a.p==1: pass1(); 'MANGA_STOP' in os.environ and print('@'+json.dumps(TOOK),flush=True)
elif a.p==2: pass2()
else:
    setup(); T,left=todo()
    if a.status: print('Pages read: %d of %d. Figures: %d read in 3D, %d waiting.'%(len(T)-len(left),len(T),db.execute("select count(distinct figure_id) from pose where source='sam3d_body'").fetchone()[0],db.execute('select count(*) '+Q3,(CUT,f'%{a.only}%')).fetchone()[0]))
    else:
        try:
            for p in('1','2'):     # separate processes, so only one set of models is in memory
                c=subprocess.run([sys.executable,os.path.abspath(__file__),'--pass',p,'--only',a.only,'--pages',str(a.pages),'--figures',str(a.figures)]).returncode
                if c: sys.exit('Stopped early. Everything finished so far is saved. Run the same command again to carry on.')
            print('Finished for now. Run with --status to see the totals.')
        except KeyboardInterrupt: print('\nPaused. Run the same command again to carry on.')
