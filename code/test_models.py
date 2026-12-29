"""One command to test every model on this computer against the ground truth in mangaposer.db.
    pip install numpy scipy scikit-learn opencv-python onnxruntime ai-edge-litert
    python3 code/test_models.py            all tests       |  joints / match / characters   just one"""
import sys,os,time,json,sqlite3,warnings; warnings.filterwarnings('ignore'); HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,HERE+'/bench']
from models import *; from algos import *; import pose_match as pm, csv
d=sqlite3.connect('file:'+ROOT+'/mangaposer.db?mode=ro',uri=True); what=sys.argv[1:] or ['joints','match','characters']; OUT=[]
N='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split()
rows=d.execute("select f.id,p.file,f.x0,f.y0,f.x1,f.y1,q.joints,q.facing,q.depth,c.character,s.id,f.note from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id join series s on s.id=v.series_id join figure_card c on c.id=f.id join pose q on q.figure_id=f.id and q.source='ai by eye' order by f.id").fetchall()
new=[i for i,r in enumerate(rows) if (r[11] or '').startswith('truth')]; H=np.array([r[5]-r[3] for r in rows]); G=np.array([[json.loads(r[6])[n] or [np.nan]*2 for n in N] for r in rows]); im_={}
def img(f):
    if f not in im_: im_.clear(); im_[f]=imread(f)
    return im_[f]
def truth_dirs(X):
    D=np.zeros((len(X),11,3));C=np.zeros((len(X),11))
    for i,r in enumerate(rows):
        k=X[i]; q=json.loads(r[8]); g=lambda n:k[J[n]]; el=np.radians(float(q.get('T',0))); yw=np.radians(r[7]); hp=np.nanmean([g('RH'),g('LH')],0) if not np.isnan([g('RH')[0],g('LH')[0]]).all() else None; ms=(g('RS')+g('LS'))/2; t=unit(ms-hp) if hp is not None else np.array([0,-1.])
        T=np.r_[t*np.cos(el),np.sin(el)]; F=np.array([np.sin(yw),0,np.cos(yw)]); D[i,0],D[i,1]=T,unit(F-T*(F@T)); C[i,:2]=1
        if not np.isnan(g('H')[0]): D[i,2]=np.r_[unit(g('H')-ms),0]; C[i,2]=1
        for p,(u,v) in BONE.items():
            s=q.get(PARTS[p])
            if s and ':' in s: a,e=np.radians(list(map(float,s.split(':')))); D[i,p]=(np.cos(a)*np.cos(e),np.sin(a)*np.cos(e),np.sin(e)); C[i,p]=1
            elif not np.isnan([g(u)[0],g(v)[0]]).any(): e=np.radians(float(s or 0)); D[i,p]=np.r_[unit(g(v)-g(u))*np.cos(e),np.sin(e)]; C[i,p]=1
    return D,C
class Photo:
    """the two photo-trained models from the first round"""
    def __init__(s,k):
        s.k=k
        if k=='movenet': s.s=session('movenet_singlepose_thunder_4.onnx')
        else:
            from ai_edge_litert.interpreter import Interpreter; s.i=Interpreter(MD+'/pose_landmark_heavy.tflite',num_threads=4); s.i.allocate_tensors(); s.o={q['name']:q['index'] for q in s.i.get_output_details()}
    def __call__(s,im,b):
        cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; L=max(b[2]-b[0],b[3]-b[1])*1.25; c=cv2.cvtColor(cv2.warpAffine(im,np.float32([[256/L,0,128-cx*256/L],[0,256/L,128-cy*256/L]]),(256,256),flags=cv2.INTER_AREA,borderValue=(255,255,255)),cv2.COLOR_BGR2RGB)
        if s.k=='movenet': o=s.s.run(None,{'input':c[None].astype(np.int32)})[0][0,0]; return np.c_[o[:,1]*L+cx-L/2,o[:,0]*L+cy-L/2,o[:,2]]
        s.i.set_tensor(s.i.get_input_details()[0]['index'],(c/255.).astype(np.float32)[None]); s.i.invoke(); k=s.i.get_tensor(s.o['Identity'])[0].reshape(39,5)[[0,2,5,7,8,11,12,13,14,15,16,23,24,25,26,27,28]]; sg=lambda x:1/(1+np.exp(-np.clip(x,-50,50))); return np.c_[k[:,0]*L/256+cx-L/2,k[:,1]*L/256+cy-L/2,sg(k[:,3])*sg(k[:,4])]
def readall(m): t=time.time(); P=np.array([COCO13(m(img(r[1]),r[2:6])) for r in rows]); return P,(time.time()-t)/len(rows)*1e3
P={}
if 'joints' in what or 'match' in what:
    for nm,mk in(('MediaPipe heavy',lambda:Photo('mp')),('MoveNet thunder',lambda:Photo('movenet')),('DWPose large',DWPose)):
        q,ms=readall(mk()); P[nm]=q; e=np.linalg.norm(q[...,:2]-G,axis=2)/H[:,None]; ok=np.where(np.isnan(e),np.nan,e<.1); fb=(q[:,4,0]>q[:,1,0])==(G[:,4,0]>G[:,1,0])
        o=dict(test='joints',method=nm,all_joints=np.nanmean(ok),your_series=np.nanmean(ok[new]),front_back=fb.mean(),front_back_your_series=fb[new].mean(),ms=ms); OUT.append(o); print('JOINTS  %-18s right place %.0f%% (your series %.0f%%)  front/back %.0f%% (%.0f%%)  %.0f ms/figure'%(nm,*[100*o[k] for k in('all_joints','your_series','front_back','front_back_your_series')],ms),flush=True)
if 'match' in what:
    X=G/H[:,None,None]; Dt,Ct=truth_dirs(X); T=dict(D=Dt,c=Ct); TR=truth(T); z=P['DWPose large']; Xm=np.where((z[...,2]>.3)[...,None],z[...,:2],np.nan)/H[:,None,None]; Xm=np.where(np.isnan(Xm[:,[J['RS'],J['LS']],0]).any(1)[:,None,None],z[...,:2]/H[:,None,None],Xm)
    net=pm.Net(); lib=Exemplar(70000,k=30); fit=Fit3D(); kn=Ct; tg=np.where(Dt[...,2]>.35,1,np.where(Dt[...,2]<-.35,-1,0)); fz=lambda a,b:.5*a/np.median(a)+.5*b/np.median(b)
    raw=lambda D,c,X:D*np.sqrt(np.where(part_vis(~np.isnan(X[...,0]))>0,c/np.maximum(part_vis(~np.isnan(X[...,0])),1e-9),.05))[...,None]; dd=lambda a:with_mirror(a[0],a[1],a[0],a[1])[0]
    def allm(X,tagged):
        f=raw(*lib(X),X); g3=raw(*fit(X),X); h=net.raw(X); r=current(X,X); o={'2022 paper':paper2022(X,X),'Round 1 matcher':r,'3D body fit':dd(pm.lift(X,g3)),'3D library lookup':dd(pm.lift(X,f)),'Neural network':dd(pm.lift(X,h)),'3D + round 1':fz(dd(pm.lift(X,(f+h)/2)),r)}
        if tagged: a=pm.index(X,net,lib,tg,kn); o['3D + round 1 + depth tags']=pm.compare(a,a)[0]
        return o
    for src,x,tagged in(('joints by eye',X,1),('joints by DWPose, no human',Xm,0)):
        for nm,S in allm(x,tagged).items():
            a,b=score(S,T,new,TR=TR),score(S,T,TR=TR); OUT.append(dict(test='match, '+src,method=nm,closer_your_series=a['closer'],quality_your_series=a['quality'],closer_all=b['closer'],quality_all=b['quality'],front_back_mix=b['frontback'])); print('MATCH   %-27s %-26s your series: closer %.0f%% quality %.0f | all %d: %.0f%% %.0f'%(src,nm,100*a['closer'],100*a['quality'],len(rows),100*b['closer'],100*b['quality']),flush=True)
if 'characters' in what:
    m=CCIP(); I=[i for i,r in enumerate(rows) if r[9]]; t=time.time(); F=np.array([m.feat(img(rows[i][1]),rows[i][2:6]) for i in I]); ms=(time.time()-t)/len(I)*1e3; Q=m.diff(F); same=np.array([[rows[a][9]==rows[b][9] for b in I] for a in I]); ser=np.array([[rows[a][10]==rows[b][10] for b in I] for a in I]); off=~np.eye(len(I),dtype=bool); u=np.triu(ser&off)
    p=Q<=m.thr; prec=(same&p&u).sum()/max((p&u).sum(),1); rec=(same&p&u).sum()/(same&u).sum(); n1=[];nn=[]
    for a in range(len(I)):
        c=np.where(ser[a]&off[a])[0]
        if (same[a]&off[a]).any(): j=c[np.argmin(Q[a,c])]; n1.append(same[a,j]); nn.append(I[a] in new); 
    base=np.mean([ (same[a]&off[a]&ser[a]).sum()/(ser[a]&off[a]).sum() for a in range(len(I)) if (same[a]&off[a]).any()]); n1,nn=np.array(n1),np.array(nn)
    OUT.append(dict(test='characters',method='CCIP',nearest_right=n1.mean(),nearest_right_your_series=n1[nn].mean(),chance=base,precision=prec,recall=rec,ms=ms)); print('CHARACTERS  CCIP: most similar figure is the same character %.0f%% (your series %.0f%% of %d, chance %.0f%%) | at its default cutoff: %.0f%% of its matches right, finds %.0f%% of true pairs | %.0f ms/figure'%(100*n1.mean(),100*n1[nn].mean(),nn.sum(),100*base,100*prec,100*rec,ms))
os.makedirs(ROOT+'/results',exist_ok=True); ks=[]; [ks.append(k) for o in OUT for k in o if k not in ks]; w=csv.DictWriter(open(ROOT+'/results/model_tests.csv','w',newline=''),ks); w.writeheader(); [w.writerow({k:(round(float(v),4) if not isinstance(v,str) else v) for k,v in o.items()}) for o in OUT]
import resource; pk=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss; print('peak memory %.0f MB'%(pk/(1024 if sys.platform!='darwin' else 1024**2)),'| saved results/model_tests.csv')
