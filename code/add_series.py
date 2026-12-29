"""Adds the cast list and the 240 ground-truth figures from your two series to mangaposer.db. Safe to run again; never overwrites your own edits."""
import sqlite3,json,os,hashlib,glob,re; from models import *
d=sqlite3.connect(os.path.join(ROOT,'mangaposer.db')); cols=lambda t:[r[1] for r in d.execute(f'pragma table_info({t})')]
for t,c in(('series','title text'),('volume','chapter text'),('character','also text'),('character','role text'),('character','look text')):
    if c.split()[0] not in cols(t): d.execute(f'alter table {t} add column {c}')
TT=dict(balloon_dream='Balloon Dream',tojime_no_siora='Bound Eye Siora',tencho_isoro='Tencho Isoro',boureisougi='Boureisougi',rasetugari='Rasetugari')
for k,v in TT.items(): d.execute('update series set title=? where name=?',(v,k))
FO={'Toilet-Bound Hanako-kun':'Toilet-Bound Hanako-kun',"Monthly Girls' Nozaki-kun":"Monthly Girls' Nozaki-kun"}
sid={}
for t,f in FO.items():
    d.execute('insert or ignore into series(name,title) values(?,?)',(f,t)); sid[t]=d.execute('select id from series where name=?',(f,)).fetchone()[0]
    for p in glob.glob(glob.escape(os.path.join(ROOT,'library',f))+'/*.cbz'):
        rel=os.path.relpath(p,ROOT); ch=re.search(r'Ch\. ([\d.]+)\.cbz$',rel)
        if not d.execute('select 1 from volume where file=?',(rel,)).fetchone(): d.execute('insert into volume(series_id,chapter,file) values(?,?,?)',(sid[t],ch.group(1) if ch else None,rel))
for t,k in((v,k) for k,v in TT.items()): sid[t]=d.execute('select id from series where name=?',(k,)).fetchone()[0]
cid={}
for l in open('cast.txt'):
    if l[0]=='#': continue
    t,n,al,ro,lo=l.rstrip('\n').split('|'); s=sid[t]; old=d.execute('select id from character where series_id=? and name in(?,?)',(s,n,al)).fetchone()
    if old: d.execute('update character set name=?,also=?,role=?,look=? where id=? and confirmed=0',(n,al,ro,lo,old[0])); cid[t,n]=old[0]
    else: cid[t,n]=d.execute('insert into character(series_id,name,also,role,look) values(?,?,?,?,?)',(s,n,al,ro,lo)).lastrowid
N='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split(); ST=dict(stand='standing',sit='sitting',floor='on the floor',run='running',u=None)
C={k:json.load(open(ROOT+f'/cache/check/cand_{s}.json')) for k,s in(('H','hanako'),('N','nozaki'))}; add=0
S2={o['id']:o for o in json.load(open(ROOT+'/cache/check/sample200.json'))}; L=[l.rstrip('\n').split('|') for l in open('truth_series.txt') if l[0]!='#']
for l in open('truth_random.txt'):
    if l[0]!='#': q=(l.rstrip('\n').split('|')+['']*5)[:5]; L.append(q[:4]+[q[4],''])
for i,a,b,dep,ch,ac in L:
    if i in S2: ref,box,conf=S2[i]['ref'],S2[i]['box'],S2[i]['conf']; t=list(FO)[i[0]=='B']
    else: ref,box,conf=C[i[0]][int(i[1:])]; t=list(FO)[i[0]=='N']
    bare=a in 'xn'; tn='truth '+i+{'x':' close-up','n':' unreadable'}.get(a,''); y,st,ar=a.split() if not bare else (None,'u',None); b=b or ' '.join('-'*13); f,_,m=ref.partition('::'); v=d.execute('select id from volume where file=?',(f,)).fetchone()[0]
    pg=d.execute('select id from page where file=?',(ref,)).fetchone()
    if not pg:
        im=imread(ref); h=hashlib.sha256(zipfile.ZipFile(os.path.join(ROOT,f)).read(m)).hexdigest(); pg=(d.execute('insert into page(volume_id,number,file,w,h,sha256) values(?,?,?,?,?,?)',(v,int(re.sub(r'\D','',m) or 0),ref,im.shape[1],im.shape[0],h)).lastrowid,)
    if d.execute('select 1 from figure where page_id=? and note=?',(pg[0],tn)).fetchone(): continue
    x0,y0,x1,y1=box; k={n:None if q=='-' else [round(x0+float(q.split(',')[0])*(x1-x0)/100,1),round(y0+float(q.split(',')[1])*(y1-y0)/100,1)] for n,q in zip(N,b.split())}
    has=lambda *q:any(k[n] for n in q); crop='full body' if has('r_ankle','l_ankle') else 'knees up' if has('r_knee','l_knee') else 'waist up' if has('r_hip','l_hip','r_wrist','l_wrist') else 'bust'
    fid=d.execute('insert into figure(page_id,x0,y0,x1,y1,detector,confidence,character_id,crop,action,note,meta_source) values(?,?,?,?,?,?,?,?,?,?,?,?)',(pg[0],*box,'manga109_m',conf,cid.get((t,ch)),(None if bare else crop),ac or None,tn,'ai by eye')).lastrowid
    add+=1
    if bare: continue
    d.execute('insert into pose(figure_id,source,joints,facing,stance,arms,depth) values(?,?,?,?,?,?,?)',(fid,'ai by eye',json.dumps(k),int(y),ST[st],ar,json.dumps(dict(x.split('=') for x in dep.split()))))
d.executescript('''drop view if exists figure_card; create view figure_card as select f.id,s.title series,v.number volume,v.chapter,p.number page,case when c.id is null then null else c.name||' ('||s.title||')' end character,c.confirmed character_confirmed,f.crop,f.action,f.favorite,q.facing,q.stance,q.arms,q.depth,p.file,f.x0,f.y0,f.x1,f.y1
 from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id join series s on s.id=v.series_id left join character c on c.id=f.character_id left join pose q on q.figure_id=f.id and q.source='ai by eye';''')
d.commit(); print('added',add,{t:d.execute(f'select count(*) from {t}').fetchone()[0] for t in('series','volume','page','character','figure')},d.execute('pragma foreign_key_check').fetchall()); print(d.execute("select character,count(*) from figure_card where character is not null group by 1 order by 2 desc").fetchall())
