"""Can the model tell a close-up (no pose) from a readable figure? Tested on the 200 random figures."""
import json; from models import *
S=json.load(open(ROOT+'/cache/check/sample200.json')); L={l.split('|')[0]:l.split('|')[1].strip() for l in open(ROOT+'/code/truth_random.txt') if l[0]!='#'}; dw=DWPose(); det=MangaDetector(); V=[]
for o in S:
    im=imread(o['ref']); b=o['box']; q=COCO13(dw(im,b)); f=[x for n,c,x in det(im) if n=='face' and x[0]>=b[0]-10 and x[2]<=b[2]+10 and x[1]>=b[1]-10 and x[3]<=b[3]+10]; fh=max([(x[3]-x[1])/(b[3]-b[1]) for x in f],default=0); ins=[(q[i,0]>b[0]-5)&(q[i,0]<b[2]+5)&(q[i,1]>b[1]-5)&(q[i,1]<b[3]+5) for i in(1,4)]
    V.append([*q[:,2],fh,ins[0],ins[1]])
V=np.array(V,float); y=np.array([L[o['id']] not in'xn' for o in S]); json.dump(dict(V=V.tolist(),y=y.tolist()),open(ROOT+'/cache/has_pose.json','w')); half=np.arange(200)%2==0
sh=np.minimum(V[:,1],V[:,4]); 
for nm,s in(('weaker shoulder confidence',sh),('mean body confidence',V[:,1:13].mean(1)),('face height share (small=pose)',-V[:,13]),('elbows+shoulders',V[:,[1,2,4,5]].mean(1))):
    t=max(np.unique(s[half]),key=lambda t:((s[half]>=t)==y[half]).mean()); print('%-32s cutoff %.2f  right on unseen half %.0f%%'%(nm,t,100*((s[~half]>=t)==y[~half]).mean()),'keeps %.0f%% of real poses'%(100*(s[~half&y]>=t).mean()))
from sklearn.linear_model import LogisticRegression; from sklearn.preprocessing import StandardScaler; from sklearn.pipeline import make_pipeline; from sklearn.model_selection import cross_val_predict
p=cross_val_predict(make_pipeline(StandardScaler(),LogisticRegression(C=.3)),V,y,cv=10,method='predict_proba')[:,1]
for t in(.3,.4,.5): print('all signals, cutoff %.1f: right %.0f%%, keeps %.0f%% of poses, drops %.0f%% of close-ups'%(t,100*((p>=t)==y).mean(),100*(p[y]>=t).mean(),100*(p[~y]<t).mean()))
D=json.load(open(ROOT+'/cache/sample_detections.json')); import collections; pg=collections.Counter(d[0] for d in {(d[0],d[1]):d for d in D}.values()); print('pages',pg,'bodies >=150px, conf>.5:',collections.Counter(d[0] for d in D if d[2]=='body' and d[3]>.5 and d[4][3]-d[4][1]>=150 and d[4][2]-d[4][0]>=60),'all bodies',collections.Counter(d[0] for d in D if d[2]=='body'))
