import sys,sqlite3,json,numpy as np,itertools
sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__))); from matcher import *
S=sys.argv[1]; db=sqlite3.connect(S+'/pose.db'); L=[]
for l in open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'labels.txt')):
    if l[0]=='#': continue
    a,b=l.split('|'); i,y,st,ar=a.split(); series,x0,y0,x1,y1,mp,mv=db.execute('select p.series,x0,y0,x1,y1,mp,mv from figure f join page p on p.id=page_id where f.id=?',(int(i),)).fetchone()
    w,h=x1-x0,y1-y0; k=np.array([[np.nan,np.nan,0] if v=='-' else [float(v.split(',')[0])*w/100,float(v.split(',')[1])*h/100,1] for v in b.split()])
    M=[]
    for src in (mp,mv):
        q=np.array(json.loads(src)); q=np.c_[q[:,0]-x0,q[:,1]-y0,q[:,-1]]; M.append(np.vstack([q[:5].mean(0),q[[6,8,10,5,7,9,12,14,16,11,13,15]]]))
    L.append(dict(id=int(i),yaw=int(y),st=st,ar=ar,series=series,k=k,mp=M[0],mv=M[1],h=h,w=w))
n=len(L); side=lambda y:'back' if 135<=y<=225 else 'front' if y<=45 or y>=315 else 'side'
def grade(a,b):   # independent of joints: categories read by eye
    legs=1 if 'u' in (a['st'],b['st']) else 2*(a['st']==b['st']); return 2*(side(a['yaw'])==side(b['yaw']))+legs+2*(a['ar']==b['ar'])
G=np.array([[grade(a,b) for b in L] for a in L])
def mat(fn,key='k'): return np.array([[0 if i==j else fn(a[key],b[key]) for j,b in enumerate(L)] for i,a in enumerate(L)])
def score(D,qs=range(n)):
    ok=t=0; g5=[];leak=[];st=[];ar=[]
    for q in qs:
        o=[j for j in np.argsort(D[q],kind='stable') if j!=q]
        for a,b in itertools.combinations(o,2):
            if abs(G[q,a]-G[q,b])>=3: t+=1; ok+=(D[q,a]<D[q,b])==(G[q,a]>G[q,b])
        T=o[:5]; g5.append(G[q,T].mean()); leak.append(np.mean([{side(L[q]['yaw']),side(L[j]['yaw'])}=={'front','back'} for j in T])); ar.append(np.mean([L[q]['ar']==L[j]['ar'] for j in T]))
        if L[q]['st']!='u':
            v=[L[q]['st']==L[j]['st'] for j in T if L[j]['st']!='u']; st+=[np.mean(v)] if v else []
    return dict(triplet=round(ok/t,3),grade5=round(np.mean(g5),2),frontback_mix=round(np.mean(leak),3),stance5=round(np.mean(st),3),arms5=round(np.mean(ar),3))
if __name__=='__main__':
    rng=np.random.default_rng(0); from collections import Counter
    print(Counter(side(a['yaw']) for a in L),Counter(a['st'] for a in L),Counter(a['ar'] for a in L))
    print('random   ',{k:round(np.mean([score((lambda R:R)(rng.random((n,n))))[k] for _ in range(8)]),3) for k in ('triplet','grade5','frontback_mix','stance5','arms5')})
    print('paper2022',score(mat(paper2022))); D=mat(lambda a,b:distance(a,b)[0]); print('ours     ',score(D))
    # robustness: does an altered copy still find its original among all 60?
    def rank(alter,fn,names=None):
        r=[]
        for q,a in enumerate(L):
            k=alter(a['k'].copy(),a)
            if k is None: continue
            d=[fn(k,b['k']) for b in L]; r.append(int(np.sum(np.array(d)<d[q]-1e-9)))
        r=np.array(r); return f'n={len(r)} top1={np.mean(r==0):.2f} top5={np.mean(r<5):.2f}'
    def cut(js):
        def f(k,a):
            if np.isnan(k[[J[x] for x in js],0]).all(): return None
            k[[J[x] for x in js]]=[np.nan,np.nan,0]; return k
        return f
    def jit(p):
        def f(k,a): k[:,:2]+=rng.normal(0,p*a['h'],(13,2)); return k
        return f
    def rot(d):
        def f(k,a): t=np.radians(d); k[:,:2]=k[:,:2]@np.array([[np.cos(t),np.sin(t)],[-np.sin(t),np.cos(t)]]); return k
        return f
    ours=lambda a,b:distance(a,b)[0]
    for nm,al in (('legs cut off',cut(['RK','RA','LK','LA'])),('waist-up only',cut(['RK','RA','LK','LA','RH','LH'])),('one arm hidden',cut(['LE','LW'])),('joint noise 2% of height',jit(.02)),('joint noise 4%',jit(.04)),('chibi: legs+arms x0.6',lambda k,a:chibi(k))):
        if nm.startswith('chibi'):
            def chibi(k):
                for r,c in (('RS',['RE','RW']),('LS',['LE','LW']),('RH',['RK','RA']),('LH',['LK','LA'])):
                    for x in c: k[J[x],:2]=k[J[r],:2]+.6*(k[J[x],:2]-k[J[r],:2])
                return k
        print(f'{nm:26s} ours {rank(al,ours)} | 2022 {rank(al,paper2022)}')
    full=[a for a in L if not np.isnan(a['k'][:,0]).any()]; dd=lambda al,fn:np.mean([fn(a['k'],al(a['k'].copy())) for a in full])
    def bend(r,js,deg):
        def f(k):
            t=np.radians(deg); R=np.array([[np.cos(t),np.sin(t)],[-np.sin(t),np.cos(t)]])
            for x in js: k[J[x],:2]=k[J[r],:2]+(k[J[x],:2]-k[J[r],:2])@R
            return k
        return f
    def turn(k): return mirror(mirror(k)[MIR])[:, :] if False else k[MIR]
    print('sensitivity (full figures n=%d)'%len(full)); 
    for nm,al in (('forearm swings 10',bend('RE',['RW'],10)),('forearm swings 45',bend('RE',['RW'],45)),('thigh swings 45',bend('RH',['RK','RA'],45)),('whole body tips 45',lambda k:rot(45)(k,None)),('whole body tips 90',lambda k:rot(90)(k,None)),('turned front<->back',turn)):
        print(f'  {nm:22s} ours {dd(al,lambda a,b:distance(a,b,flip=False)[0]):.3f} 2022 {dd(al,paper2022):.3f}')
    # how good are the photo-trained models?
    for key in ('mp','mv'):
        e=[];fb=[];per={x:[] for x in N}
        for a in L:
            v=~np.isnan(a['k'][:,0]); d=np.linalg.norm(a[key][:,:2]-a['k'][:,:2],axis=1)/a['h']; e+=list(d[v])
            for x in N:
                if v[J[x]]: per[x].append(d[J[x]]<.1)
            fb.append((a[key][J['LS'],0]>a[key][J['RS'],0])==(a['k'][J['LS'],0]>a['k'][J['RS'],0]))
        print(key,'within 10%% of figure height: %.2f'%np.mean(np.array(e)<.1),'front/back right %.2f'%np.mean(fb),{x:round(np.mean(per[x]),2) for x in ('H','RS','RE','RW','RH','RK','RA')})
        print('   retrieval using its joints:',score(mat(lambda a,b:distance(a,b)[0],key)))
