"""Find the poses closest to one figure:  uv run python code/search.py FIGURE_ID [how many]     saves results/search_ID.jpg"""
import sys,json,sqlite3; from models import *; import final_model as fm
q=int(sys.argv[1]); n=int(sys.argv[2]) if len(sys.argv)>2 else 14; d=sqlite3.connect('file:'+os.environ.get('MANGA_DB',ROOT+'/mangaposer.db')+'?mode=ro',uri=True)
R=d.execute("select f.id,p.file,f.x0,f.y0,f.x1,f.y1,a.joints,a.joint_conf,b.parts3d from figure f join page p on p.id=f.page_id join pose a on a.figure_id=f.id and a.source='dwpose_l' join pose b on b.figure_id=f.id and b.source='sam3d_body'").fetchall()
if q not in [r[0] for r in R]: sys.exit('That figure has no final-model reading yet.')
X=np.array([fm.flat(np.c_[list(json.loads(r[6]).values()),json.loads(r[7])],r[2:6]) for r in R]); D=np.array([json.loads(r[8]) for r in R]); i=[r[0] for r in R].index(q); s=fm.match_score(X[[i]],D[[i]],X,D)[0]; s[i]=1e9; T=[]
for j in np.argsort(-s)[:n+1]:
    im=imread(R[j][1]); x0,y0,x1,y1=map(int,R[j][2:6]); c=im[y0:y1,x0:x1]; k=min(300/c.shape[0],220/c.shape[1]); c=cv2.resize(c,None,fx=k,fy=k); u=np.full((335,230,3),255,np.uint8); u[28:28+c.shape[0],:c.shape[1]]=c; cv2.putText(u,'your pick' if j==i else f'{max(0,s[j]):.0f}% match  #{R[j][0]}',(4,19),0,.55,(0,0,190) if j==i else (0,0,0),1); T.append(u)
while len(T)%5: T.append(np.full((335,230,3),255,np.uint8))
o=ROOT+f'/results/search_{q}.jpg'; cv2.imwrite(o,np.vstack([np.hstack(T[a:a+5]) for a in range(0,len(T),5)])); print('compared with',len(R)-1,'figures; saved',o)
