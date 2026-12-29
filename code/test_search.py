"""Does the fast search still answer as the plain one does? The plain way is written out here: every figure against the one in the middle, one at a time,
with the functions the matcher was tested with. Random questions, all sliders and all filters. Nothing is written.
    python code/test_search.py [how many questions] [at most how many figures]        MANGA_DB and MANGA_APPDB choose other databases"""
import os,random,sys,time,numpy as np; R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,R+'/app'); from core import *; import final_model as fm,matcher as M; from bench import part_dist,MP,WT; from algos import mir
NQ=int(sys.argv[1]) if len(sys.argv)>1 else 200; MOST=int(sys.argv[2]) if len(sys.argv)>2 else 20000
def load():
    """[(id, page, card), X, D, looks, flat features], straight from the tables, in the order the search has them"""
    c=main(); a=app(); I=IX.A['id'][IX.at()].tolist(); U=dict(a.execute('select figure_id,vec from who').fetchall()); nm=dict(a.execute('select w.figure_id,p.name from who w join person p on p.id=w.person where p.name is not null').fetchall()); S={r[0]:(r[1],r[2]) for r in a.execute('select figure_id,joints,parts3d from pose3d')}; m=[];X=[];D=[];F=[]; g=lambda x:M.feat(np.c_[x,1.*~np.isnan(x[:,0])])
    for i in I:
        r=c.execute('select f.*,p.volume_id,v.series_id,h.name chr from figure f join page p on p.id=f.page_id join volume v on v.id=p.volume_id left join character h on h.id=f.character_id where f.id=?',(i,)).fetchone(); z=c.execute("select * from pose where figure_id=? and source in('sdpose','dwpose_l') order by source desc limit 1",(i,)).fetchone(); t=c.execute("select joints,parts3d from pose where figure_id=? and source='sam3d_body'",(i,)).fetchone() or S[i]
        b=[r['x0'],r['y0'],r['x1'],r['y1']]; q=np.c_[store.joints(z['joints']),store.conf(z['joint_conf'])]; d=np.array(store.parts(t[1])); x=fm.flat(q,b); X.append(x); D.append(d); F.append((g(x),g(mir(x[None])[0]))); m.append(dict(id=i,page=r['page_id'],sid=r['series_id'],chr=r['chr'] or nm.get(i),fav=r['favorite'],agree=agree(q,store.joints(t[0]),b[3]-b[1]),**tags(q,b,d)))
    return m,np.array(X),np.array(D),store.vecs([U.get(i) for i in I]),F
def plain(q,keep,T,look):
    T={**TUNE,**T}; k=np.array([T['body'],T['facing'],T['body']]+[T['arms']]*4+[T['legs']]*4); wt=WT*k; W0=dict(M.W0); [W0.__setitem__(g,W0[g]*T[t]) for g,t in(('torso','body'),('head','body'),('facing','facing'),('uparm','arms'),('forearm','arms'),('thigh','legs'),('shin','legs'))]; z=sum(W0.values())
    if wt.sum()<=0 or z<=0: wt=WT; W0=dict(M.W0); z=1
    wt=wt/wt.sum(); W0={g:w/z*sum(M.W0.values()) for g,w in W0.items()}; a3=T['depth']; J=np.array([j for j in range(len(m)) if j!=q and keep(m[j])],int)
    if not len(J): return {},0
    x=X[[q]]; d=D[[q]]; W=fm.weights(X[J]); w=fm.weights(x); e=part_dist(d,w,D[J],W,w=wt)[0][0]; dm=part_dist(d,w,D[J][:,MP]*[-1,1,1],W[:,MP],w=wt)[0][0]+.02; fl=dm<e; e=np.minimum(e,dm); p=F[q][0]; m3,mf=fm.CFG['median_3d'],fm.CFG['median_flat']; r=np.full(len(J),mf*1.5)
    ch=np.clip((.55-(1-V[J]@V[q]))/.35,0,1)*(np.abs(V[J]).sum(1)>0) if look and T['chr'] else np.zeros(len(J)); g0=100*(1-a3*e/m3-(1-a3)*.5)+50*T['chr']*ch
    if a3<1:
        for k in np.argsort(1e-6*e-g0,kind='stable')[:EXACT]: a,b=F[J[k]]; r[k]=min(M._d(p,a,W0),M._d(p,b,W0)+.02) if p and a else 1.
    g=100*(1-a3*e/m3-(1-a3)*r/mf); return {int(j):(g[k],bool(fl[k]),g[k]+50*T['chr']*ch[k]) for k,j in enumerate(J)},len(J)
IX.refresh()
while not IX.ready or IX.L.locked(): time.sleep(.05)
if len(IX)>MOST: sys.exit(f'{len(IX)} figures: too many for the plain way. Give a higher number to do it anyway.')
t=time.time(); m,X,D,V,F=load(); P=IX.at().tolist(); at={p:k for k,p in enumerate(P)}; print(f'{len(m)} figures read the plain way in {time.time()-t:.0f} s'); bad=sum(any(IX.card(p)[k]!=m[j][k] for k in m[j]) for j,p in enumerate(P)); print('cards that differ:',bad)
rng=random.Random(5); sids=sorted({str(x['sid']) for x in m}); chrs=sorted({x['chr'] for x in m if x['chr']}); top=far=0.; wrong=miss=0
for n in range(NQ):
    T={} if n%4==0 else {**{k:rng.choice([0,.3,1,1.6,2]) for k in('arms','legs','body','facing')},'depth':rng.choice([0,.25,.5,.75,1]),'chr':rng.choice([0,0,-1,.5,1,2])}; q={}
    for k,v in(('face',FACES),('stance',STANCES),('shows',SHOWS),('arms',ARMS),('sid',sids),('chr',chrs),('fav',['1']),('weak',['1'])):
        if n%2 and v and rng.random()<.2: q[k]=rng.choice(v)
    i=rng.randrange(len(m)); K=Keep(**q); A,_=plain(i,K,T,True); B=IX.near(P[i],K,T,True); L=B[0:len(B)]; C=[(at[j],g,f,s) for g,j,f,s in L]
    if set(A)!={c[0] for c in C} or len(A)!=len(C): miss+=1; continue
    if not C: continue
    s=sorted((v[2] for v in A.values()),reverse=True); d=np.abs(np.array(s)-[c[3] for c in C]); top=max(top,d[:EXACT].max()); far=max(far,d.max()); wrong+=sum(A[c[0]][1]!=c[2] for c in C); top=max(top,max(abs(A[c[0]][2]-c[3]) for c in C[:EXACT])); far=max(far,max(abs(A[c[0]][2]-c[3]) for c in C)); a=[x[1] for x in B[0:120]]; assert a==[x[1] for x in B[0:50]]+[x[1] for x in B[50:120]] and len({c[0] for c in C})==len(C)
print(f'{NQ} questions. Another set of figures: {miss}. Mirrored the other way: {wrong}. Largest difference in points of 100: {top:.5f} in the first {EXACT}, {far:.3f} further down'); sys.exit(bool(bad or miss or wrong or top>.001 or far>1))
