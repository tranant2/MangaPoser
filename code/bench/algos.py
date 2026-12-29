"""Competing pose matchers. Each takes 2D joints [n,13,2] (NaN = not visible) and returns an n x m distance matrix, or 3D part directions."""
import sys,numpy as np; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from bench import *
g=lambda X,n:X[:,J[n]]
def size2d(X):
    ms=(g(X,'RS')+g(X,'LS'))/2; mh=np.nanmean(np.stack([(g(X,'RH')+g(X,'LH'))/2,g(X,'RH'),g(X,'LH')])[0:1],0); L=lambda a:np.linalg.norm(a,axis=1)
    return np.nanmax(np.stack([L(ms-mh),1.35*L(g(X,'RS')-g(X,'LS')),1.5*L(g(X,'H')-ms),np.full(len(X),1e-3)]),0),ms,mh
mir=lambda X:X[:,MJ]*[-1,1]
# --- A: 2022 paper
def paper2022(X,Y):
    def D(X): s=np.nanmax(np.nanmax(X,1)-np.nanmin(X,1),1); return (np.linalg.norm(X[:,:,None]-X[:,None],axis=-1)/s[:,None,None])[(slice(None),*np.triu_indices(13,1))]
    a,b=D(X),D(Y); return np.stack([np.sqrt(np.nanmean((q-b)**2,1)) for q in a])
# --- B: matcher from the first round
def current(X,Y):
    import matcher as M; f=lambda X:[M.feat(np.c_[x,1.*~np.isnan(x[:,0])]) for x in X]; a,b,c=f(X),f(Y),f(mir(Y))
    return np.array([[min(M._d(p,q,M.W0),M._d(p,r,M.W0)+.02) if p and q else 1. for q,r in zip(b,c)] for p in a])
# --- C: normalised joint positions
def positions(X,Y):
    def N(X): s,ms,_=size2d(X); return (X-ms[:,None])/s[:,None,None]
    a,b,c=N(X),N(Y),N(mir(Y)); f=lambda q,b:np.nan_to_num(np.sqrt(np.nanmean(((q-b)**2).sum(-1),1)),nan=9.); return np.stack([np.minimum(f(q,b),f(q,c)+.02) for q in a])
# --- D/E: flat directions, and directions with depth from limb shortening (Taylor 2000 idea)
def dirs2d(X,depth=False):
    n=len(X); s,ms,mh=size2d(X); D=np.zeros((n,11,3)); c=part_vis(~np.isnan(X[...,0])); t=np.where(np.isnan(mh),[0,1.],mh-ms); D[:,0,:2]=-unit(t); 
    sw=(g(X,'LS')-g(X,'RS'))[:,0]/s/.72; z=np.clip(sw,-1,1); hx=np.nan_to_num((g(X,'H')-ms)[:,0]); D[:,1]=np.stack([np.sqrt(1-z**2)*np.where(hx>=0,1,-1),0*z,z],1)
    D[:,2,:2]=np.nan_to_num(unit(g(X,'H')-ms)); L0=dict(U=.6,F=.52,T=.88,S=.84)
    for p,(u,v) in BONE.items():
        d=g(X,v)-g(X,u); L=np.linalg.norm(d,axis=1)/s; bad=np.isnan(L); c[bad,p]=0; d=np.nan_to_num(d); L=np.nan_to_num(L)
        if depth: r=np.clip(L/L0[PARTS[p][0]],0,1); sg=np.sign(D[:,1,2])*(1 if PARTS[p][0]!='S' else -1); D[:,p]=np.c_[unit(d)*r[:,None],sg*np.sqrt(1-r**2)]
        else: D[:,p,:2]=unit(d); c[:,p]*=np.minimum(1,L/.35)
    return unit(D+1e-9),c
def by_dirs(fn):
    def f(X,Y): A,a=fn(X);B,b=fn(Y); return with_mirror(A,a,B,b)[0]
    return f
# --- F: look the figure up in a library of random 3D bodies, blend the best matches
class Exemplar:
    def __init__(s,n=150000,seed=11,k=40,sig=.05):
        r=np.random.default_rng(seed); B=random_bodies(r,n); s.X,s.D=render(B,*camera(r,n),style(r,n)); s.X=s.X.astype(np.float32); s.D=s.D.astype(np.float32); s.k=k; s.sig=sig
    def near(s,x):
        v=~np.isnan(x[:,0]); q=(x[v]-x[v].mean(0)).astype(np.float32); q/=np.sqrt((q**2).sum()/v.sum()); L=s.X[:,v]; L=L-L.mean(1,keepdims=True); sc=(L*q).sum((1,2))/np.maximum((L**2).sum((1,2)),1e-6)
        r=np.where(sc>0,((L*sc[:,None,None]-q)**2).sum((1,2))/v.sum(),9.); i=np.argpartition(r,s.k)[:s.k]; return i,r[i]
    def __call__(s,X):
        D=np.zeros((len(X),11,3)); s.idx=[]
        for a,x in enumerate(X): i,r=s.near(x); o=np.argsort(r); s.idx.append(i[o]); w=np.exp(-(r-r.min())/(2*s.sig**2)); D[a]=(w[:,None,None]*s.D[i]).sum(0)/w.sum()
        return soft(D,X)
def soft(D,X):
    """average direction; the more the candidates disagree, the shorter it is -> less weight"""
    L=np.linalg.norm(D,axis=-1); return unit(D),part_vis(~np.isnan(X[...,0]))*np.clip(L,.05,1)**2
# --- G: fit a simple 3D body to the joints (SMPLify-style: reprojection + pose prior + body-shape prior, several starting guesses)
class Fit3D:
    def __init__(s,seed=21,K=12):
        from sklearn.mixture import GaussianMixture
        r=np.random.default_rng(seed); B=random_bodies(r,30000); v=s.tobody(np.stack([B[k] for k in PARTS],1)).reshape(-1,27); m=GaussianMixture(K,covariance_type='full',reg_covar=.01,random_state=0,max_iter=60).fit(v)
        s.mu=m.means_; s.L=np.transpose(m.precisions_cholesky_,(0,2,1)); s.ld=-np.log(m.weights_)-np.array([np.log(np.diag(c)).sum() for c in m.precisions_cholesky_])
    @staticmethod
    def tobody(D): T,C=D[:,0],D[:,1]; R=np.stack([np.cross(T,C),T,C],1); return np.einsum('nij,npj->npi',R,D[:,2:])
    # params: root rotation R (matrix, updated), v[27] body-frame limb directions, z[6] log body proportions, s log scale, t[2]
    KEYS=['ua','fa','th','sh','sw','hd']
    def proj(s,R,v,z,sc,t):
        V=v.reshape(-1,9,3); W=np.einsum('nji,npi->npj',R.transpose(0,2,1),V); l={k:BASE[k]*np.exp(z[:,i])[:,None] for i,k in enumerate(s.KEYS)}; T,Lf=R[:,1],R[:,0]; X=np.zeros((len(R),13,3)); X[:,0]=T+W[:,0]*l['hd']
        for q,(a,i) in ((-1,(1,0)),(1,(4,1))):
            X[:,a]=T+q*Lf*l['sw'];X[:,a+1]=X[:,a]+W[:,1+i]*l['ua'];X[:,a+2]=X[:,a+1]+W[:,3+i]*l['fa'];h=a+6;X[:,h]=q*Lf*BASE['hw'];X[:,h+1]=X[:,h]+W[:,5+i]*l['th'];X[:,h+2]=X[:,h+1]+W[:,7+i]*l['sh']
        return X[...,:2]*[1,-1]*np.exp(sc)[:,None,None]+t[:,None]
    def res(s,R,p,x,vis,k,lam):
        v,z,sc,t=p[:,:27],p[:,27:33],p[:,33],p[:,34:]; e=(s.proj(R,v,z,sc,t)-x)*vis[...,None]/.045; pr=np.einsum('nij,nj->ni',s.L[k],v-s.mu[k])*lam; un=(np.linalg.norm(v.reshape(-1,9,3),axis=-1)-1)/.06
        return np.concatenate([e.reshape(len(p),-1),pr,un,z/.18,((1-R[:,1,1])*.8)[:,None],((sc)/.35)[:,None]],1)
    def __call__(s,X,starts=None,iters=30,lam=.7):
        n=len(X); sz,ms,mh=size2d(X); x0=np.nan_to_num((X-ms[:,None])/sz[:,None,None]); vis=1.*~np.isnan(X[...,0]); Rs=[];ps=[]
        def add(R,v): Rs.append(R); ps.append(np.c_[v,np.zeros((n,7)),np.zeros((n,1)),np.ones((n,1))])
        if starts is None:
            stand=np.argmin(np.abs(s.mu[:,15+1]+1)+np.abs(s.mu[:,18+1]+1)); sit=np.argmin(np.abs(s.mu[:,15+2]-.8)+np.abs(s.mu[:,18+2]-.8))
            for y in(0,.9,-.9,np.pi,2.2,-2.2):
                for k in(stand,sit): add(rot('y',np.full(n,y)).transpose(0,2,1),np.tile(s.mu[k],(n,1)))
        else:
            for D in starts: D=D*[1,-1,1]; T=unit(D[:,0]); C=unit(D[:,1]-T*(D[:,1]*T).sum(1,keepdims=True)); D=D.copy(); D[:,0],D[:,1]=T,C; add(np.stack([np.cross(T,C),T,C],1),s.tobody(D).reshape(n,27))
        m=len(Rs); R=np.concatenate(Rs); p=np.concatenate(ps); x=np.tile(x0,(m,1,1)); vv=np.tile(vis,(m,1)); mu=np.full(len(p),1e-1); h=1e-4
        def comp(p): d=np.einsum('kij,nkj->nki',s.L,p[:,None,:27]-s.mu); return np.argmin(.5*(d**2).sum(-1)+s.ld,1)
        def upd(R,d): # rotate body axes (rows of R) by small rotation d
            a=np.linalg.norm(d,axis=1)+1e-12; u=d/a[:,None]; c,q=np.cos(a)[:,None,None],np.sin(a)[:,None,None]; U=u[:,None]; return R*c+np.cross(np.broadcast_to(U,R.shape),R)*q+U*(R@u[:,:,None])*(1-c)
        k=comp(p); r=s.res(R,p,x,vv,k,lam); E=(r**2).sum(1)
        for it in range(iters):
            Jm=np.zeros((len(p),r.shape[1],39))
            for j in range(3): d=np.zeros((len(p),3)); d[:,j]=h; Jm[...,j]=(s.res(upd(R,d),p,x,vv,k,lam)-r)/h
            for j in range(36): q=p.copy(); q[:,j]+=h; Jm[...,3+j]=(s.res(R,q,x,vv,k,lam)-r)/h
            H=Jm.transpose(0,2,1)@Jm; gr=np.einsum('nij,ni->nj',Jm,r); H[:,range(39),range(39)]*=1+mu[:,None]; H[:,range(39),range(39)]+=1e-6; st=-np.linalg.solve(H,gr[...,None])[...,0]
            R2,p2=upd(R,st[:,:3]),p+st[:,3:]; r2=s.res(R2,p2,x,vv,k,lam); E2=(r2**2).sum(1); ok=E2<E; R[ok],p[ok]=R2[ok],p2[ok]; mu=np.where(ok,mu*.4,mu*4).clip(1e-6,1e6); k=comp(p) if it%3==2 else k; r=s.res(R,p,x,vv,k,lam); E=(r**2).sum(1)
        Et=.5*E+lam**2*s.ld[k]; V=unit(p[:,:27].reshape(-1,9,3)); W=np.einsum('nij,npi->npj',R,V); D=np.concatenate([R[:,1:2],R[:,2:3],W],1)*[1,-1,1]; D=D.reshape(m,n,11,3); Et=Et.reshape(m,n); w=np.exp(-(Et-Et.min(0))); w/=w.sum(0)
        s.err=np.sqrt((((s.proj(R,p[:,:27],p[:,27:33],p[:,33],p[:,34:])-x)**2).sum(-1)*vv).sum(1)/vv.sum(1)).reshape(m,n)[Et.argmin(0),range(n)]; s.best=D[Et.argmin(0),range(n)]; return soft((w[...,None,None]*D).sum(0),X)
# --- H: small neural network, 2D joints -> 3D directions, trained only on random bodies
def nnfeat(X):
    s,ms,_=size2d(X); N=(X-ms[:,None])/s[:,None,None]; v=~np.isnan(X[...,0]); o=[np.nan_to_num(N).reshape(len(X),-1),v*1.]
    for u,w in list(BONE.values())+[('RS','LS'),('RH','LH'),('RS','RH'),('LS','LH')]: d=np.nan_to_num(g(N,w)-g(N,u)); o+=[unit(d),np.linalg.norm(d,axis=1)[:,None]]
    return np.concatenate(o,1).clip(-6,6).astype(np.float32)
