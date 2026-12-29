import json,sqlite3,sys,os; sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from models import *
F=ROOT+'/cache/sam3d_flip.json'; R=json.load(open(F)) if os.path.exists(F) else {}; d=sqlite3.connect('file:'+ROOT+'/mangaposer.db?mode=ro',uri=True)
T=[r for r in d.execute("select f.id,p.file,f.x0,f.y0,f.x1,f.y1 from figure f join page p on p.id=f.page_id join pose q on q.figure_id=f.id and q.source='ai by eye' order by f.id desc") if str(r[0]) not in R]; m=SAM3D(); MP=[0,1,2,4,3,6,5,8,7,10,9]; MJ=[0,4,5,6,1,2,3,10,11,12,7,8,9]
for n,r in enumerate(T):
    im=imread(r[1]); k2,k3=m.run(im,r[2:],flip=True); k=m.joints(k2)[MJ]; k[:,0]=im.shape[1]-k[:,0]; R[str(r[0])]=dict(k=np.round(k,1).tolist(),d=np.round(m.dirs(k3)[MP]*[-1,1,1],3).tolist())
    if n%5==0: json.dump(R,open(F+'.t','w')); os.replace(F+'.t',F)
json.dump(R,open(F,'w')); print('done')
