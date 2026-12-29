"""Second round on top of final_test.py: fix swapped left/right joints using the 3D reading, average with a mirrored reading, and put error bars on the choice."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from final_test import *
import final_test as ft
FL=json.load(open(ROOT+'/cache/sam3d_flip.json')); has=np.array([str(r[0]) in FL for r in rows]); Df=np.array([FL.get(str(r[0]),dict(d=D[i]))['d'] for i,r in enumerate(rows)])
Xz=Z[...,:2]/H[:,None,None]; Xs=K/H[:,None,None]
# swap DWPose left/right when the 3D reading says so (shoulders decide, whole arm+leg set follows)
a=np.linalg.norm(Xz[:,1:]-Xs[:,1:],axis=2).mean(1); b=np.linalg.norm(Xz[:,MJ][:,1:]-Xs[:,1:],axis=2).mean(1); sw=b<a; Zs=np.where(sw[:,None,None],Z[:,MJ],Z); Xf=Zs[...,:2]/H[:,None,None]
def vis_(Zq,Xq): x=np.where((Zq[...,2]>.3)[...,None],Xq,np.nan); bad=np.isnan(x[:,[1,4],0]).any(1); x[bad]=Xq[bad]; return x
Xm=vis_(Z,Xz); Xc=vis_(Zs,Xf); w=np.where(part_vis(~np.isnan(Xm[...,0]))>0,1,.05); wc=np.where(part_vis(~np.isnan(Xc[...,0]))>0,1,.05); dd=lambda D,c:with_mirror(D,c,D,c)[0]
D2=unit(D+Df); D2[:,1]=unit(D2[:,1]-D2[:,0]*(D2[:,1]*D2[:,0]).sum(1,keepdims=True)); r=current(Xm,Xm); rc=current(Xc,Xc); sam=dd(D,w); samc=dd(D,wc); s2=dd(D2,wc)
print('left/right swaps fixed: old',sw[~rnd].sum(),'new',sw[rnd].sum()); q=Zs[...,:2]
for l,m in(('old',~rnd),('new',rnd)): e=np.linalg.norm(q-G,axis=2)/H[:,None]; print(l,'joints in place after fix %.1f%%'%(100*np.nanmean(np.where(np.isnan(e),np.nan,e<.1)[m])),'shoulder order %.1f%%'%(100*((q[:,4,0]>q[:,1,0])==(G[:,4,0]>G[:,1,0]))[m].mean()))
md=lambda a,i:a[np.ix_(i,i)]/np.median(a[np.ix_(i,i)])
C={'Round 1':lambda i:md(r,i),'Round 1, swaps fixed':lambda i:md(rc,i),'SAM alone':lambda i:md(sam,i),'SAM + round 1':lambda i:md(sam,i)+md(r,i),'SAM + round 1, swaps fixed':lambda i:md(samc,i)+md(rc,i),'  weight 70/30':lambda i:.7*md(samc,i)+.3*md(rc,i),'SAM twice (mirrored) + round 1 fixed':lambda i:md(s2,i)+md(rc,i),'SAM twice alone':lambda i:md(s2,i)}
Q={}
for n,f in C.items():
    o=[]
    for l,m in(('old',~rnd),('new',rnd)):
        i=np.where(m)[0]; s=score(f(i),dict(D=Dt[i],c=Ct[i]),ntrip=400); Q[n,l]=s; o.append('%s %.1f / %.0f fb %.0f'%(l,100*s['closer'],100*s['quality'],100*s['frontback']))
    print('%-38s'%n,' | '.join(o),flush=True)
g=np.random.default_rng(1)
for x,y in(('SAM + round 1, swaps fixed','Round 1'),('SAM + round 1, swaps fixed','SAM alone'),('SAM twice (mirrored) + round 1 fixed','SAM + round 1, swaps fixed')):
    for l in('old','new'): z=Q[x,l]['_ok']-Q[y,l]['_ok']; bs=[z[g.integers(len(z),size=len(z))].mean() for _ in range(4000)]; print(x.strip(),'minus',y,l,'%.1f points (95%%: %.1f to %.1f)'%(100*z.mean(),*100*np.percentile(bs,[2.5,97.5])))
print('mirrored readings available',has.sum(),'of which new',(has&rnd).sum())
