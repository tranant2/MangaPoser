"""The chosen model. Reading: manga detector -> DWPose joints -> is there a pose at all? -> SAM 3D Body. Matching: half 3D directions, half flat-joint matcher (round 1).
match_percent: 100 = same pose, 0 = no closer than two figures picked at random."""
import os,sys,json,numpy as np; HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,HERE+'/bench']
from bench import with_mirror,part_vis,MP; from algos import current,mir; import matcher as M
CFG=json.load(open(HERE+'/final_model.json')) if os.path.exists(HERE+'/final_model.json') else {}
def flat(z,b):
    """DWPose joints (x,y,confidence) -> joints divided by figure height, unsure ones dropped (all kept when a shoulder is unsure)"""
    z=np.asarray(z,float); x=z[:,:2]/(b[3]-b[1]); m=z[:,2]>.3
    if not(m[1] and m[4]): m[:]=True
    return np.where(m[:,None],x,np.nan)
def weights(X): return np.where(part_vis(~np.isnan(X[...,0]))>0,1.,.05)
def distances(Xa,Da,Xb,Db): d=with_mirror(Da,weights(Xa),Db,weights(Xb))[0]; return d,current(Xa,Xb)
def match_score(Xa,Da,Xb,Db): d,r=distances(Xa,Da,Xb,Db); return 100*(1-.5*d/CFG['median_3d']-.5*r/CFG['median_flat'])   # rank on this; it can go below 0
def match_percent(*a): return np.clip(match_score(*a),0,100)                                                                  # show this
def pose_features(q,box,faces):
    b=box; f=[x for x in faces if x[0]>=b[0]-10 and x[2]<=b[2]+10 and x[1]>=b[1]-10 and x[3]<=b[3]+10]; fh=max([(x[3]-x[1])/(b[3]-b[1]) for x in f],default=0); ins=[float((q[i,0]>b[0]-5)&(q[i,0]<b[2]+5)&(q[i,1]>b[1]-5)&(q[i,1]<b[3]+5)) for i in(1,4)]; return np.array([*q[:,2],fh,*ins])
def has_pose(v): g=CFG['has_pose']; return float(1/(1+np.exp(-(((v-np.array(g['mean']))/np.array(g['sd']))@np.array(g['w'])+g['b']))))
