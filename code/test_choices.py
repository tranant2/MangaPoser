"""Which chapters a scan takes, and which series give poses. Offline, with made-up chapters: uv run --no-sync python code/test_choices.py"""
import os,sys,tempfile; d=tempfile.mkdtemp(); os.environ.update(MANGA_DB=d+'/m.db',MANGA_APPDB=d+'/a.db'); R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0]=[R+'/app',R+'/code']
import sqlite3; sys.argv=['server.py']
c=sqlite3.connect(d+'/m.db'); s=sqlite3.connect(f'file:{R}/mangaposer.db?mode=ro',uri=True) if os.path.exists(R+'/mangaposer.db') else None
if not s: sys.exit('needs a library once, for the layout of its tables')
[c.execute(r[0]) for r in s.execute("select sql from sqlite_master where sql is not null and type='table' and name not like 'sqlite_%'")]; c.commit(); s.close()
import server as S,cloud,numpy as np; cloud.DIR=d+'/cloud'; os.makedirs(cloud.DIR); S.setup()
ch=lambda i,read=10,p=100,by='cloud',j=1:dict(id=i,pages=10,read=read,p=p,by=by if read else None,j=j if read else None,state=None,want=1)
L=[dict(id=1,title='A',chapters=[ch(1),ch(2,j=0),ch(3,by='mac',j=0),ch(4,p=60),ch(5,read=0,p=0),ch(6,j=2),ch(7,j=9),ch(8,read=4,p=9)])]; S.library=lambda:L
for i in range(1,9): c.execute('insert into volume(id,series_id,file) values(?,1,?)',(i,f'library/A/{i}.cbz'))
c.execute("insert into series(id,name) values(1,'A')"); c.commit()
P=dict(cj='sdpose',cb='cloud',find=True,body=True); S.pace=lambda:P; got=lambda pl,again,vids=None:sorted(v for v,_ in S.picked(set() if vids else {1},pl,again,vids)); bad=[]
def ok(n,a,b): print('ok ' if a==b else 'BAD',n,a); a==b or bad.append(n)
ok('cloud, only new',got('cloud',[]),[5,8]); ok('cloud, improve: DWPose, and 3D missing',got('cloud',[1]),[2,3,4,5,8]); P['cj']='sdpose_l'; ok('larger pictures improve SDPose too',got('cloud',[1]),[1,2,3,4,5,8])
P['cj']='dwpose'; ok('never a less exact model',got('cloud',[1]),[5,8]); P.update(cj='sdpose',cb='off'); ok('no 3D wanted',got('cloud',[1]),[2,3,5,8]); P['cb']='cloud'
ok('one finished chapter chosen by hand',got('cloud',[1],[2]),[2]); ok('SDPose never runs again on what only larger pictures can improve',[got('cloud',True,[1]),got('cloud',[1],[1,7]),sorted(v for v,_ in S.picked({1},'cloud',[1],[1]))],[[],[],[2,3,4,5,8]]); ok('nothing left to improve',got('cloud',[1],[6]),[]); ok('this Mac, new and 3D',got('mac',[]),[4,5,8]); ok('this Mac never replaces the cloud',got('mac',[1]),[3,4,5,8]); ok('with any model',[k['id'] for k in L[0]['chapters'] if S.better(k)],[1,2,3,4])
ok('extra cards can be chosen',[cloud.choose('Runpod',x) for x in('L4','RTX 5090','A100')],[True,True,False])
# a result from the other computer replaces only what is worse
c.execute("insert into page(id,volume_id,number,file) values(1,1,1,'library/A/1.cbz::1')"); c.execute("insert into page_read(page_id,model) values(1,'final 2026-12')"); c.commit(); im=lambda **o:cloud.improves('library/A/1.cbz',o)
ok('Mac, then SDPose',im(joints='sdpose'),True); c.execute("update page_read set model='cloud 2026-12, SDPose'"); c.execute("insert into figure(id,page_id,x0,y0,x1,y1) values(1,1,0,0,9,9)"); c.execute("insert into pose(figure_id,source,joints) values(1,'sam3d_body','x')"); c.commit()
ok('the same again',im(joints='sdpose'),False); ok('less exact',im(joints='dwpose'),False); ok('larger pictures',im(joints='sdpose_l'),True); c.execute('delete from pose'); c.commit(); ok('3D that was missing',im(joints='sdpose'),True); ok('still no 3D',im(joints='sdpose',bodies=False),False)
# series that are left out
I=S.IX; A=dict(on=np.ones(4,bool),vid=np.array([1,1,2,2]),agree=np.array([90,10,90,90])); I.vol={1:(1,'',''),2:(2,'','')}; I.n=4; I.A=A
ok('all series',[S.Keep().mask(I,A,4).tolist(),len(I.at())],[[True,False,True,True],4]); I.hid={2}; ok('one left out',[S.Keep().mask(I,A,4).tolist(),S.Keep(weak=1).mask(I,A,4).tolist(),I.at().tolist(),S.Keep(weak=1)(dict(sid=2,agree=90))],[[True,False,False,False],[True,True,False,False],[0,1],False])
print('all good' if not bad else f'{len(bad)} BAD: {bad}'); sys.exit(bool(bad))
