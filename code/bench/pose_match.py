"""The recommended matcher: 3D depth estimate (network + library) + optional toward/flat/away tags, blended 50/50 with the round-1 matcher.
index(X, tags)  -> per-figure 3D description (do once per figure, store it)
compare(a, b)   -> n x m distances (smaller = more alike) and whether the match is a mirror image"""
import os; from algos import *
class Net:
    def __init__(s,path=os.path.join(os.path.dirname(os.path.abspath(__file__)),'depth_net.npz')): z=np.load(path); s.mu,s.sd=z['mu'],z['sd']; s.W=[(z[f'w{i}'],z[f'b{i}']) for i in range(int(z['n']))]
    def raw(s,X):
        a=(nnfeat(X)-s.mu)/s.sd
        for i,(w,b) in enumerate(s.W): a=a@w+b; a=np.maximum(a,0) if i<len(s.W)-1 else a
        return a.reshape(-1,11,3)
def lift(X,M):
    """keep each limb's drawn direction; take only its tilt toward/away from M"""
    F2,_=dirs2d(X); L=np.linalg.norm(M,axis=-1); D=unit(M); c=part_vis(~np.isnan(X[...,0]))*L.clip(.05,1)**0
    for p in range(11):
        if p==1: continue
        ok=np.linalg.norm(F2[:,p,:2],axis=1)>.5
        if p in BONE: u,v=BONE[p]; ok&=~np.isnan(X[:,[J[u],J[v]],0]).any(1)
        if p==0: ok&=~np.isnan(X[:,[J['RH'],J['LH']],0]).any(1)
        z=M[:,p,2].clip(-.98,.98); D[ok,p]=np.c_[unit(F2[ok,p,:2])*np.sqrt(1-z[ok]**2)[:,None],z[ok]]
    return unit(D),c
def index(X,net,lib,tags=None,known=None):
    """tags [n,11]: +1 toward viewer, 0 flat, -1 away; known [n,11]: 1 where a tag was given"""
    vis=part_vis(~np.isnan(X[...,0])); D,c=lib(X); M=(D*np.sqrt(np.where(vis>0,c/np.maximum(vis,1e-9),.05))[...,None]+net.raw(X))/2
    if tags is not None:
        U=unit(M); P_=[p for p in range(11) if p not in(1,2)]
        for p in P_: m=known[:,p]>0; z=.7*tags[:,p]; M[m,p]=np.c_[unit(U[:,p,:2]+1e-6)*np.sqrt(1-z**2)[:,None],z][m]
    A,cc=lift(X,M)
    if tags is not None: cc=np.where((known>0)&np.isin(np.arange(11),P_),np.maximum(cc,known*.8),cc)
    return dict(X=X,D=A,c=cc)
def compare(a,b,w=.5):
    d,_=part_dist(a['D'],a['c'],b['D'],b['c']); dm,_=part_dist(a['D'],a['c'],b['D'][:,MP]*[-1,1,1],b['c'][:,MP]); dm=dm+.02; s=np.minimum(d,dm); r=current(a['X'],b['X']); return w*s/np.median(s)+(1-w)*r/np.median(r),dm<d
