"""Read manga pages -> panels, figures, joints -> SQLite. Crops are never saved, only coordinates."""
import sys,glob,json,sqlite3,cv2,numpy as np,onnxruntime as ort
from ai_edge_litert.interpreter import Interpreter
ROOT,MODELS,DB=sys.argv[1:4]
yolo=ort.InferenceSession(MODELS+'/yolox_s.onnx'); mv=ort.InferenceSession(MODELS+'/movenet_singlepose_thunder_4.onnx')
mp=Interpreter(MODELS+'/pose_landmark_heavy.tflite',num_threads=2); mp.allocate_tensors()
MI=mp.get_input_details()[0]['index']; MO={d['name']:d['index'] for d in mp.get_output_details()}
MP17=[0,2,5,7,8,11,12,13,14,15,16,23,24,25,26,27,28]
sig=lambda x:1/(1+np.exp(-np.clip(x,-50,50)))
grid=np.concatenate([np.c_[np.stack(np.meshgrid(np.arange(640//s),np.arange(640//s)),-1).reshape(-1,2),np.full((640//s)**2,s)] for s in (8,16,32)])
def persons(im,thr):
    h,w=im.shape[:2]; r=min(640/h,640/w); c=np.full((640,640,3),114,np.uint8)
    rs=cv2.resize(im,(max(1,int(w*r)),max(1,int(h*r))),interpolation=cv2.INTER_AREA if r<1 else cv2.INTER_LINEAR); c[:rs.shape[0],:rs.shape[1]]=rs
    o=yolo.run(None,{'images':c.transpose(2,0,1)[None].astype(np.float32)})[0][0]
    xy=(o[:,:2]+grid[:,:2])*grid[:,2:]; wh=np.exp(o[:,2:4])*grid[:,2:]; s=o[:,4]*o[:,5]; k=s>thr
    b=np.c_[xy-wh/2,xy+wh/2][k]/r; b[:,0::2]=b[:,0::2].clip(0,w); b[:,1::2]=b[:,1::2].clip(0,h); return b,s[k]
def panels(im):
    g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY); h,w=g.shape; best=[]
    for m in ((g<235),(g>25)):          # white gutters, black gutters
        m=cv2.morphologyEx(m.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((3,3)))
        cs,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        p=[(x,y,x+a,y+b) for x,y,a,b in map(cv2.boundingRect,cs) if a*b>.025*w*h and a>.1*w and b>.06*h and a*b<.9*w*h]
        if len(p)>len(best): best=p
    return best or [(0,0,w,h)]
def nms(b,s,t=.55):
    o=np.argsort(-s); keep=[]
    for i in o:
        ok=True
        for j in keep:
            iw=min(b[i,2],b[j,2])-max(b[i,0],b[j,0]); ih=min(b[i,3],b[j,3])-max(b[i,1],b[j,1])
            if iw>0 and ih>0:
                I=iw*ih; A=(b[i,2]-b[i,0])*(b[i,3]-b[i,1]); B=(b[j,2]-b[j,0])*(b[j,3]-b[j,1])
                if I/(A+B-I)>t or I/min(A,B)>.85: ok=False;break
        if ok: keep.append(i)
    return keep
def crop(im,b,pad):
    cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; L=max(b[2]-b[0],b[3]-b[1])*pad; M=np.float32([[256/L,0,128-cx*256/L],[0,256/L,128-cy*256/L]])
    return cv2.cvtColor(cv2.warpAffine(im,M,(256,256),flags=cv2.INTER_AREA,borderValue=(255,255,255)),cv2.COLOR_BGR2RGB),L,cx-L/2,cy-L/2
def pose(im,b):
    c,L,ox,oy=crop(im,b,1.25); mp.set_tensor(MI,(c/255.).astype(np.float32)[None]); mp.invoke()
    k=mp.get_tensor(MO['Identity'])[0].reshape(39,5)[MP17]; f=float(mp.get_tensor(MO['Identity_1']).ravel()[0]); w3=mp.get_tensor(MO['Identity_4'])[0].reshape(39,3)[MP17]
    m=np.c_[k[:,0]*L/256+ox,k[:,1]*L/256+oy,k[:,2]*L/256,sig(k[:,3])*sig(k[:,4])]
    o=mv.run(None,{'input':c[None].astype(np.int32)})[0][0,0]; v=np.c_[o[:,1]*L+ox,o[:,0]*L+oy,o[:,2]]
    return m,v,f,w3
db=sqlite3.connect(DB); db.executescript('''drop table if exists page; drop table if exists figure;
create table page(id integer primary key,series text,path text,w int,h int,panels text);
create table figure(id integer primary key,page_id int,panel int,x0 real,y0 real,x1 real,y1 real,det real,flag real,mp text,mv text,world text,model text);''')
pg=[]
for s in sorted(glob.glob(ROOT+'/*')):
    pg+=[(s.split('/')[-1],p) for p in sorted(glob.glob(s+'/ja/*.jpg'))]
pg=[pg[i] for i in np.linspace(0,len(pg)-1,200).astype(int)]
for n,(s,p) in enumerate(pg):
    im=cv2.imread(p); h,w=im.shape[:2]; P=panels(im); B,Sc=persons(im,.25)
    for q in P:
        b,sc=persons(im[q[1]:q[3],q[0]:q[2]],.25); B=np.r_[B,b+[q[0],q[1],q[0],q[1]]]; Sc=np.r_[Sc,sc]
    pid=db.execute('insert into page(series,path,w,h,panels) values(?,?,?,?,?)',(s,p,w,h,json.dumps(P))).lastrowid
    for i in nms(B,Sc):
        b=B[i]
        if min(b[2]-b[0],b[3]-b[1])<40: continue
        m,v,f,w3=pose(im,b); c=((b[0]+b[2])/2,(b[1]+b[3])/2)
        pi=next((j for j,q in enumerate(P) if q[0]<=c[0]<=q[2] and q[1]<=c[1]<=q[3]),-1)
        db.execute('insert into figure(page_id,panel,x0,y0,x1,y1,det,flag,mp,mv,world,model) values(?,?,?,?,?,?,?,?,?,?,?,?)',(pid,pi,*map(float,b),float(Sc[i]),f,json.dumps(m.round(3).tolist()),json.dumps(v.round(3).tolist()),json.dumps(w3.round(3).tolist()),'yolox_s+mediapipe_heavy+movenet_thunder'))
    db.commit()
print(db.execute('select count(*) from page').fetchone(),db.execute('select p.series,count(*),avg(det),avg(flag) from figure f join page p on p.id=page_id group by 1').fetchall())
