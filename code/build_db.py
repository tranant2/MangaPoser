"""Build mangaposer.db (one database for everything) from the round-1 database and the by-eye readings.
Run from anywhere: python3 code/build_db.py            Refuses to replace an existing database, because it may hold your edits."""
import sqlite3,json,hashlib,os,sys
C=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(C); OUT=os.path.join(ROOT,'mangaposer.db')
if os.path.exists(OUT): sys.exit('mangaposer.db already exists; move it away first if you really want to rebuild it.')
src=sqlite3.connect(os.path.join(C,'pose.db')); d=sqlite3.connect(OUT); d.executescript('''
create table series(id integer primary key,name text unique not null,artist text);
create table volume(id integer primary key,series_id int not null references series,number text,title text,file text);
create table page(id integer primary key,volume_id int not null references volume,number int,file text not null,w int,h int,panels text,sha256 text unique);
create table character(id integer primary key,series_id int not null references series,name text not null,confirmed int not null default 0,unique(series_id,name));
create table figure(id integer primary key,page_id int not null references page,panel int,x0 real,y0 real,x1 real,y1 real,detector text,confidence real,
  character_id int references character,crop text check(crop in('full body','knees up','waist up','bust')),action text,favorite int not null default 0,note text,meta_source text);
create table pose(id integer primary key,figure_id int not null references figure,source text not null,joints text,facing int,stance text,arms text,depth text,created text default current_timestamp,unique(figure_id,source));
create index i1 on figure(character_id); create index i2 on figure(action); create index i3 on figure(crop); create index i4 on figure(page_id); create index i5 on volume(series_id);
create view figure_card as select f.id,s.name series,v.number volume,p.number page,c.name character,c.confirmed character_confirmed,f.crop,f.action,f.favorite,q.facing,q.stance,q.arms,q.depth,p.file,f.x0,f.y0,f.x1,f.y1
  from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id join series s on s.id=v.series_id left join character c on c.id=f.character_id left join pose q on q.figure_id=f.id and q.source='ai by eye';''')
vol={}
for i,s,path,w,h,pan in src.execute('select id,series,path,w,h,panels from page'):
    if s not in vol: a=d.execute('insert into series(name) values(?)',(s,)).lastrowid; vol[s]=(a,d.execute('insert into volume(series_id) values(?)',(a,)).lastrowid)
    f=os.path.join(ROOT,path); d.execute('insert into page values(?,?,?,?,?,?,?,?)',(i,vol[s][1],int(os.path.basename(path)[:3]),path,w,h,pan,hashlib.sha256(open(f,'rb').read()).hexdigest()))
for r in src.execute('select id,page_id,panel,x0,y0,x1,y1,det,mp,mv from figure'):
    d.execute('insert into figure(id,page_id,panel,x0,y0,x1,y1,detector,confidence) values(?,?,?,?,?,?,?,?,?)',(*r[:7],'yolox_s',r[7]))
    for n,j in(('mediapipe_heavy',r[8]),('movenet_thunder',r[9])): d.execute('insert into pose(figure_id,source,joints) values(?,?,?)',(r[0],n,j))
dep={}
for l in open(C+'/bench/depth.txt'):
    if l[0]!='#': t=l.split(); dep[int(t[0])]=dict(x.split('=') for x in t[1:])
N='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split()
ST=dict(stand='standing',sit='sitting',floor='on the floor',run='running',u=None)
for fn in('/labels.txt','/bench/labels_new.txt'):
    for l in open(C+fn):
        if l[0]=='#': continue
        a,b=l.split('|'); i,y,st,ar=a.split(); i=int(i); x0,y0,x1,y1=d.execute('select x0,y0,x1,y1 from figure where id=?',(i,)).fetchone()
        k={n:None if v=='-' else [round(x0+float(v.split(',')[0])*(x1-x0)/100,1),round(y0+float(v.split(',')[1])*(y1-y0)/100,1)] for n,v in zip(N,b.split())}
        has=lambda *q:any(k[n] for n in q); crop='full body' if has('r_ankle','l_ankle') else 'knees up' if has('r_knee','l_knee') else 'waist up' if has('r_hip','l_hip','r_wrist','l_wrist') else 'bust'
        d.execute('insert into pose(figure_id,source,joints,facing,stance,arms,depth) values(?,?,?,?,?,?,?)',(i,'ai by eye',json.dumps(k),int(y),ST[st],ar,json.dumps(dep.get(i,{})))); d.execute("update figure set crop=?,meta_source='ai by eye' where id=?",(crop,i))
for l in open(C+'/draft_meta.txt'):
    if l[0]=='#': continue
    i,ch,ac=l.rstrip('\n').split('|'); s=d.execute('select v.series_id from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id where f.id=?',(int(i),)).fetchone()[0]; cid=None
    if ch: d.execute('insert or ignore into character(series_id,name) values(?,?)',(s,ch)); cid=d.execute('select id from character where series_id=? and name=?',(s,ch)).fetchone()[0]
    d.execute('update figure set character_id=?,action=? where id=?',(cid,ac or None,int(i)))
d.commit(); assert not d.execute('pragma foreign_key_check').fetchall()
for t in('series','volume','page','character','figure','pose'): print(t,d.execute(f'select count(*) from {t}').fetchone()[0])
print({c:d.execute(f'select count({c}) from figure').fetchone()[0] for c in('character_id','crop','action')},dict(d.execute('select crop,count(*) from figure where crop is not null group by 1')))
