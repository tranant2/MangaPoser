import sys,numpy as np,itertools; sys.argv=[sys.argv[0],sys.argv[1]]
from evaluate import *; import importlib.util
sp=importlib.util.spec_from_file_location('v1',S+'/matcher_v1.py'); v1=importlib.util.module_from_spec(sp); sp.loader.exec_module(v1)
F=[feat(a['k']) for a in L]; M=[feat(mirror(a['k'])) for a in L]
def DM(W): return np.array([[0 if i==j else min(_d(F[i],F[j],W),_d(F[i],M[j],W)+.02) for j in range(n)] for i in range(n)])
from matcher import _d
sameside=np.array([[side(a['yaw'])==side(b['yaw']) for b in L] for a in L])
def trip(D,qs,cand,only_same=True):
    ok=t=0
    for q in qs:
        c=[j for j in cand if j!=q and (sameside[q,j] or not only_same)]
        for a,b in itertools.combinations(c,2):
            if abs(G[q,a]-G[q,b])>=2: t+=1; ok+=(D[q,a]<D[q,b])==(G[q,a]>G[q,b])
    return ok/t
A=range(n)
for nm,D in (('2022',mat(paper2022)),('v1 angles only',mat(lambda a,b:v1.distance(a,b)[0])),('v2 +knee/hand',DM(W0))): print(f'{nm:16s}',score(D),'same-facing triplets %.3f'%trip(D,A,A))
rng=np.random.default_rng(1); base=[];fit=[];old=[];P=mat(paper2022);DV1=mat(lambda a,b:v1.distance(a,b)[0]); Ws=[W0]
for _ in range(60):
    w={k:v*np.exp(rng.normal(0,.7)) for k,v in W0.items()}; t=sum(w.values()); Ws.append({k:v/t for k,v in w.items()})
Ds=[DM(w) for w in Ws]; pick=[]
for r in range(20):
    o=rng.permutation(n); tr,te=o[:30],o[30:]; s=[trip(D,tr,tr) for D in Ds]; b=int(np.argmax(s)); pick.append(b)
    base.append(trip(Ds[0],te,te)); fit.append(trip(Ds[b],te,te)); old.append((trip(P,te,te),trip(DV1,te,te)))
print('held-out same-facing: 2022 %.3f v1 %.3f v2 hand-set %.3f v2 fitted %.3f'%(*np.mean(old,0),np.mean(base),np.mean(fit)),'fit-base sd %.3f'%np.std(np.array(fit)-base))
b=int(np.argmax([trip(D,A,A) for D in Ds])); print('best-on-all weights',{k:round(v,2) for k,v in Ws[b].items()},trip(Ds[b],A,A))
