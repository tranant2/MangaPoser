"""Works out the constants in final_model.json from the labelled figures, and checks what the match percentage means."""
from final_test import *; import final_model as fm; from sklearn.linear_model import LogisticRegression
B=[r[2:6] for r in rows]; Xm=np.array([fm.flat(z,b) for z,b in zip(Z,B)]); d,r=fm.distances(Xm,D,Xm,D); V=json.load(open(ROOT+'/cache/has_pose.json')); y=np.array(V['y']); V=np.array(V['V']); mu,sd=V.mean(0),V.std(0)+1e-9; c=LogisticRegression(alpha=3.3).fit((V-mu)/sd,y)
fm.CFG.update(median_3d=float(np.median(d)),median_flat=float(np.median(r)),has_pose=dict(mean=mu.tolist(),sd=sd.tolist(),w=c.coef_[0].tolist(),b=float(c.intercept_[0]),cutoff=.3)); json.dump(fm.CFG,open(HERE+'/final_model.json','w'))
P=fm.match_score(Xm,D,Xm,D); TR=truth(T); g,sh=TR; o=~np.eye(len(P),dtype=bool)&(sh>=.5); i=np.where(rnd)[0]
s=score(-P[np.ix_(i,i)],dict(D=Dt[i],c=Ct[i]),ntrip=400); print('check, new figures: closer %.1f quality %.0f'%(100*s['closer'],100*s['quality'])); cut=np.quantile(g[o],.1)
for a,b in((-999,10),(10,30),(30,50),(50,60),(60,70),(70,80),(80,101)):
    m=o&(P>=a)&(P<b); print('match %d-%d%%: %5d pairs, truly alike (closest tenth by eye) %.0f%%, average difference by eye %.2f, facing reversed %.0f%%'%(a,b,m.sum(),100*(g[m]<=cut).mean(),g[m].mean(),100*np.mean((Dt[:,1]@Dt[:,1].T)[m]<-.34)))
W=json.load(open(ROOT+'/web/figs.json'))['figs']; ix={r[0]:n for n,r in enumerate(rows)}; k=[ix[f['id']] for f in W]; Q=P[np.ix_(k,k)]; from bench import MP as mp
d1=part_dist(D[k],fm.weights(Xm[k]),D[k],fm.weights(Xm[k]))[0]; dm=part_dist(D[k],fm.weights(Xm[k]),D[k][:,mp]*[-1,1,1],fm.weights(Xm[k])[:,mp])[0]+.02
json.dump(dict(rank=[[[int(j),int(dm[a,j]<d1[a,j]),int(round(float(max(0,Q[a,j]))))] for j in np.argsort(-Q[a],kind='stable') if j!=a] for a in range(len(k))],med=[fm.CFG['median_3d'],fm.CFG['median_flat']],D=np.round(D[k],2).tolist(),C=np.where(fm.weights(Xm[k])>.5,1,0).tolist()),open(ROOT+'/cache/web_sam.json','w'))
