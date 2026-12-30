"""The most common poses in the library. A group is a real drawing and every pose that is nearly the same: close in 3D by the measure that search uses,
with no visible arm or leg pointing somewhere else. Poses near no group are left out rather than pushed into the closest one.
It runs in the background, works from a fixed sample so the answer is always the same, and is kept in cache/common.json."""
from core import *
NEAR=.12; TURN=45.; SAMPLE=3000; MOST=24; FILE=CACHE+'/common.json'; VER=2
S_=dict(got=None,run=None,why=''); L_=threading.Lock()
def apart(D,V,E,U,step=1024):
    """how far apart poses D and E are: part_dist from the matcher with its mirrored turn, in small pieces of 32-bit numbers. V, U: which parts show.
    A pair with a visible limb turned more than TURN degrees counts as 1, not alike"""
    import numpy as np; from bench import WT,MP
    out=np.empty((len(D),len(E)),np.float32); c=np.where(V,1,.05).astype(np.float32); k=np.where(U,1,.05).astype(np.float32); c,k=np.sqrt(c)*WT.astype(np.float32),np.sqrt(k); lim=(TURN-10)/80
    for a in range(0,len(D),step):
        d=D[a:a+step]; best=None
        for F,u,q,add in((E,U,k,0),(E[:,MP]*np.array([-1,1,1],np.float32),U[:,MP],k[:,MP],.02)):
            t=np.zeros((len(d),len(E)),np.float32); w=np.zeros_like(t); bad=np.zeros(t.shape,bool)
            for p in range(11):
                e=d[:,p]@F[:,p].T; np.clip(e,-1,1,out=e); np.arccos(e,out=e); e*=180/np.pi/80; e-=.125; np.clip(e,0,1,out=e); x=c[a:a+step,p,None]*q[None,:,p]; w+=x
                if p>2: bad|=(e>lim)&V[a:a+step,p,None]&u[None,:,p]
                e*=x; t+=e
            t/=w; t+=add; t[bad]=1; best=t if best is None else np.minimum(best,t,out=best)
        out[a:a+step]=best; time.sleep(0)      # lets a page through
    return out
def poses():
    """what the search holds in memory, as small arrays. Weak fits and close-ups without arms or legs are left out"""
    import numpy as np,final_model as fm; from bench import part_vis
    IX.refresh()
    with IX.L:
        A={k:IX.A[k][:IX.n] for k in('on','agree','shows','arms','stance','id')} if IX.n else None
        if A is None: return 0,None
        ok=A['on']&~IX.hidden(IX.n)&(A['agree']>=30); n=int(ok.sum()); J=np.flatnonzero(ok&(A['shows']>0)&(A['arms']<3))
        if not len(J): return n,None
        X,D=IX.pose(J); return n,dict(D=D.astype(np.float32),V=part_vis(~np.isnan(X[...,0]))>0,legs=A['stance'][J]>0,fit=A['agree'][J].astype(np.float32),id=A['id'][J].copy())
def grow(D,V,fit):
    """[(place of the drawing in the middle, places of its group)], largest first"""
    import numpy as np
    n=len(D); s=np.sort(np.random.default_rng(1).permutation(n)[:SAMPLE]); d=apart(D[s],V[s],D[s],V[s]); near=d<NEAR; left=np.ones(len(s),bool); free=left.copy(); C=[]
    while len(C)<MOST*2:      # the pose with the most others close by, then the same again among what is left
        k=np.where(free,(near&left).sum(1),0); i=int(k.argmax())
        if k[i]<2: break
        C.append(s[i]); left&=~near[i]; free&=d[i]>1.5*NEAR
    if not C: return []
    def share(C): e=apart(D,V,D[C],V[C]); w=e.argmin(1); return np.where(e[np.arange(n),w]<NEAR,w,-1)
    for _ in range(2):      # move each middle to the drawing that is closest to all of its group
        w=share(C); N=[]
        for g in range(len(C)):
            M=np.flatnonzero(w==g)
            if not len(M): continue
            M=M[np.linspace(0,len(M)-1,min(len(M),500)).astype(int)]; N.append((len(np.flatnonzero(w==g)),int(M[np.argmin(np.minimum(apart(D[M],V[M],D[M],V[M]),.5).mean(1)+.04*(1-fit[M]/100))])))
        C=[]
        for _,i in sorted(N,key=lambda x:(-x[0],x[1])):
            if not C or apart(D[[i]],V[[i]],D[C],V[C]).min()>1.25*NEAR: C.append(i)
    w=share(C); return sorted([(c,np.flatnonzero(w==g)) for g,c in enumerate(C)],key=lambda x:(-len(x[1]),x[0]))
def find():
    n,P=poses(); t=time.time(); G=[]
    if P is not None:
        import numpy as np
        for legs in(True,False):
            J=np.flatnonzero(P['legs']==legs)
            if len(J)>1: G+=[(len(M),int(P['id'][J[c]]),legs) for c,M in grow(P['D'][J],P['V'][J],P['fit'][J])]
    G=[g for g in sorted(G,key=lambda g:(-g[0],g[1])) if g[0]>=max(3,n*.001)][:MOST]
    out=[]
    with IX.L:      # everything a page needs is kept with the group, so it can be shown before the index is ready. Legs that are out of the picture are left out of the little figure
        for k,i,l in G:
            q=IX.pos.get(i)
            if q is not None: out.append(dict({x:IX.meta[q][x] for x in('id','stance','arms','face','shows','ar')},n=k,pct=round(100*k/max(1,n),1),d=[[round(float(v),2) for v in p] if l or j<7 else [0,0,0] for j,p in enumerate(IX.D[q])]))
    return dict(ver=VER,db=MAIN,hid=sorted(IX.hid),n=n,sec=round(time.time()-t,1),groups=out)
def fresh(g):
    """good enough: from this database, and the number of poses has not changed much since"""
    n=len(IX.ids); return bool(g) and g.get('ver')==VER and g.get('db')==MAIN and g.get('hid',[])==sorted(IX.hid) and abs(n-g['had'])<=max(15,.1*g['had']) and all(x['id'] in IX.pos for x in g['groups'])
def work():
    try:
        IX.refresh()      # waits while the index is being loaded
        if fresh(S_['got']): return
        g=find(); g['had']=len(IX.ids); os.makedirs(CACHE,exist_ok=True); t=FILE+str(threading.get_ident()); json.dump(g,open(t,'w')); os.replace(t,FILE); S_['got']=g
    except Exception as e: print('common poses failed',repr(e),flush=True); S_['why']=time.time()
    finally: S_['run']=None
def common():
    """what is known now, at once. When it is out of date a new count starts in the background, and busy says so"""
    if S_['got'] is None:
        try: S_['got']=json.load(open(FILE))
        except Exception: pass
    g=S_['got']; ready=IX.ready
    with L_:
        if not S_['run'] and not fresh(g) and time.time()-(S_['why'] or 0)>60: S_['run']=threading.Thread(target=work,daemon=True); S_['run'].start()
    out=[x for x in g['groups'] if not ready or x['id'] in IX.pos and IX.vol.get(int(IX.A['vid'][IX.pos[x['id']]]),(0,))[0] not in IX.hid] if g and g.get('ver')==VER and g.get('db')==MAIN else []
    return dict(total=g['n'] if out else 0,items=out,busy=bool(S_['run']))
