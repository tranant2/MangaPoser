"""Reads figures with SAM 3D Body, a few seconds each. Safe to stop and restart: finished ones are kept in cache/sam3d.json."""
import sys,time,json,sqlite3,resource; from models import *
F=ROOT+'/cache/sam3d.json'; R=json.load(open(F)) if os.path.exists(F) else {}; d=sqlite3.connect('file:'+ROOT+'/mangaposer.db?mode=ro',uri=True)
T=[r for r in d.execute("select f.id,p.file,f.x0,f.y0,f.x1,f.y1 from figure f join page p on p.id=f.page_id join pose q on q.figure_id=f.id and q.source='ai by eye' order by f.id") if str(r[0]) not in R]
t=time.time(); m=SAM3D(); print('load %.0f s'%(time.time()-t),flush=True); t=time.time(); lim=float(sys.argv[1]) if len(sys.argv)>1 else 1e9; n=0
for r in T:
    if time.time()-t>lim: break
    k,D=m(imread(r[1]),r[2:]); R[str(r[0])]=dict(k=np.round(k,1).tolist(),d=np.round(D,3).tolist()); n+=1
    if n%5==0: json.dump(R,open(F,'w'))
json.dump(R,open(F,'w')); print(n,'read, %.2f s each, %d left, peak %.0f MB'%((time.time()-t)/max(n,1),len(T)-n,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024))
