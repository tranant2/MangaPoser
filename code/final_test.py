"""Compares ways to read and match poses with no human help. Choices were made on the 134 older figures ("old"); the 98 random ones ("new") are the exam."""
import sys,io,contextlib; sys.argv=[sys.argv[0],'none']; sys.path.insert(0,__import__('os').path.dirname(__file__))
with contextlib.redirect_stdout(io.StringIO()): from test_models import *
S=json.load(open(ROOT+'/cache/sam3d.json')); K=np.array([S[str(r[0])]['k'] for r in rows]); D=np.array([S[str(r[0])]['d'] for r in rows]); X=G/H[:,None,None]; Dt,Ct=truth_dirs(X); T=dict(D=Dt,c=Ct)
rnd=np.array([(r[11] or '')[:7] in('truth A','truth B') for r in rows]); F=ROOT+'/cache/dwpose_truth.json'; Zc=json.load(open(F)) if os.path.exists(F) else {}
if not all(str(r[0]) in Zc for r in rows):
    dw=DWPose(); Zc={str(r[0]):COCO13(dw(img(r[1]),r[2:6])).tolist() for r in rows}; json.dump(Zc,open(F,'w'))
Z=np.array([Zc[str(r[0])] for r in rows]); yt=np.array([r[7] for r in rows]); yp=np.degrees(np.arctan2(D[:,1,0],D[:,1,2])); dy=np.abs((yp-yt+180)%360-180); tg=lambda z:np.where(z>.35,1,np.where(z<-.35,-1,0))
if __name__=='__main__':
    print('figures old',(~rnd).sum(),'new',rnd.sum())
    for l,m in(('old',~rnd),('new',rnd)):
        for nm,q in(('DWPose',Z[...,:2]),('SAM 3D Body',K),('average',(Z[...,:2]+K)/2)):
            e=np.linalg.norm(q-G,axis=2)/H[:,None]; ok=np.where(np.isnan(e),np.nan,e<.1)[m]; fb=((q[:,4,0]>q[:,1,0])==(G[:,4,0]>G[:,1,0]))[m]; print(l,'%-12s joints in place %.1f%%  shoulders order %.1f%%'%(nm,100*np.nanmean(ok),100*fb.mean()))
        print(l,'SAM facing: median off %.0f deg, within 45: %.1f%%, reversed: %.1f%%'%(np.median(dy[m]),100*(dy[m]<45).mean(),100*(dy[m]>90).mean()))
    Xz=Z[...,:2]/H[:,None,None]; Xs=K/H[:,None,None]; Xm=np.where((Z[...,2]>.3)[...,None],Xz,np.nan); bad=np.isnan(Xm[:,[1,4],0]).any(1); Xm[bad]=Xz[bad]; w=np.where(part_vis(~np.isnan(Xm[...,0]))>0,1,.05)
    net=pm.Net(); lib=Exemplar(70000,k=30); raw=lambda D,c,X:D*np.sqrt(np.where(part_vis(~np.isnan(X[...,0]))>0,c/np.maximum(part_vis(~np.isnan(X[...,0])),1e-9),.05))[...,None]
    dd=lambda D,c:with_mirror(D,c,D,c)[0]; oldM=(raw(*lib(Xm),Xm)+net.raw(Xm))/2; old3=dd(*pm.lift(Xm,oldM)); r=current(Xm,Xm); L=pm.lift(Xm,D)[0]; A=unit(L+D); A[:,1]=D[:,1]; Xa=np.where(np.isnan(Xm),np.nan,(Xm+Xs)/2); ra=current(Xa,Xa)
    mix=lambda *p:lambda i:sum(k*a[np.ix_(i,i)]/np.median(a[np.ix_(i,i)]) for k,a in p); sam=dd(D,w); av=dd(A,w); C={'Round 1 (DWPose)':mix((1,r)),'Previous best: 3D + round 1':mix((.5,old3),(.5,r)),'SAM 3D Body alone':mix((1,sam)),'SAM + DWPose lines':mix((1,av)),
     'SAM + round 1':mix((.5,sam),(.5,r)),'SAM + lines + round 1':mix((.5,av),(.5,r)),'SAM + lines + round 1 (30/70)':mix((.3,av),(.7,r)),'SAM + lines + round 1 (70/30)':mix((.7,av),(.3,r)),'joints averaged + SAM + round 1':mix((.5,av),(.5,ra)),'everything':mix((.35,av),(.3,old3),(.35,r))}
    out=[]
    for n,f in C.items():
        line=[n]
        for m in(~rnd,rnd,rnd|True):
            i=np.where(m)[0]; t=dict(D=Dt[i],c=Ct[i]); qs=None if m.sum()<len(rows) else [a for a,x in enumerate(i) if rnd[x]]; s=score(f(i),t,qs,ntrip=400); line+=[100*s['closer'],100*s['quality'],100*s['frontback']]
        out.append(line); print('%-34s old %.1f / %.0f | new %.1f / %.0f fbmix %.0f | new asked against all %.1f / %.0f fbmix %.0f'%(n,line[1],line[2],line[4],line[5],line[6],line[7],line[8],line[9]),flush=True)
    csv.writer(open(ROOT+'/results/final_test.csv','w',newline='')).writerows([['method','old_closer','old_quality','old_fb','new_closer','new_quality','new_fb','newvsall_closer','newvsall_quality','newvsall_fb']]+[[l[0]]+[round(float(v),2) for v in l[1:]] for l in out])
