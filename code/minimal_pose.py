"""How little can you store and still pin a pose down?  python3 code/minimal_pose.py
Four tests per description:
 find   - hide a pose among 20,000 others (half everyday poses, half random), read it again with ~20 deg error and a slightly moved camera, search. How often is it 1st / in the first 10?
 trap   - put it beside look-alikes that draw the same lines on paper (one limb pointing away instead of toward you, or the whole body seen from behind). How often does the true one win?
 rank   - 134 by-eye manga figures: how well the short description keeps the order given by the full one (quality 0-100)
 redraw - rebuild the 13 joints from the description alone: average joint error, % of body height"""
import sys,os,io,contextlib,csv; sys.argv=[sys.argv[0],'none']
with contextlib.redirect_stdout(io.StringIO()): from test_models import *
Dr,Cr=truth_dirs(G/H[:,None,None]); T=dict(D=Dr,c=Cr); TR=truth(T); rng=np.random.default_rng(5); n=10000
a,_=archetypes(rng,n,16.); b=random_bodies(rng,n); B={k:np.r_[a[k],b[k]] for k in PARTS}; y,p,r=camera(rng,2*n); S0={k:np.full(2*n,v) for k,v in BASE.items()}; X0,GA=render(B,y,p,r,S0)
Q=np.r_[rng.choice(n,300,False),n+rng.choice(n,300,False)]; BQ={k:B[k][Q] for k in PARTS}; m=len(Q)
_,q=render(BQ,y[Q]+rng.normal(0,.09,m),p[Q]+rng.normal(0,.06,m),r[Q],{k:v[Q] for k,v in S0.items()}); QU=unit(q+rng.normal(0,np.radians(20)/np.sqrt(2),q.shape)); QU[:,1]=unit(QU[:,1]-QU[:,0]*(QU[:,1]*QU[:,0]).sum(1,keepdims=True))
lim=list(range(3,11)); DC=np.repeat(GA[Q][:,None],9,1); DV=np.zeros((m,9),bool)
for j,k in enumerate(lim): DC[:,j,k,2]*=-1; DV[:,j]=np.abs(GA[Q][:,k,2])>.35
DC[:,8,1]=GA[Q][:,1]*[-1,1,-1]; DC[:,8,1]=unit(DC[:,8,1]-DC[:,8,0]*(DC[:,8,1]*DC[:,8,0]).sum(-1,keepdims=True)); DV[:,8]=np.abs(GA[Q][:,1,2])>.35
def quant(D,ang=None,dep=None,face=None):
    """ang = number of image directions, dep = depth levels (0 none, 3, 5), face = number of facing directions"""
    D=D.copy()
    for k in range(11):
        v=D[:,k]
        if k==1:
            if face: t=np.round(np.arctan2(v[:,0],v[:,2])/(2*np.pi/face))*2*np.pi/face; f=np.c_[np.sin(t),0*t,np.cos(t)]; t_=D[:,0]; D[:,1]=unit(f-t_*(f*t_).sum(1,keepdims=True)+1e-6)
            continue
        th=np.arctan2(v[:,1],v[:,0]); z=v[:,2]
        if ang: th=np.round(th/(2*np.pi/ang))*2*np.pi/ang
        if dep is not None: z={0:0*z,3:.7*np.sign(z)*(np.abs(z)>.35),5:np.sign(z)*np.where(np.abs(z)>.87,.97,np.where(np.abs(z)>.35,.65,0))}[dep]
        s=np.sqrt(np.clip(1-z**2,0,1)); D[:,k]=np.c_[np.cos(th)*s,np.sin(th)*s,z]
    return D
def redraw(D):
    X=np.zeros((len(D),13,2)); L=np.cross(D[:,0]*[1,-1,1],D[:,1]*[1,-1,1])*[1,-1,1]; l=lambda v:v[:,:2]; N=l(D[:,0])*BASE['torso']; X[:,0]=N+l(D[:,2])*BASE['hd']
    for g_,(i,s) in((-1,(1,0)),(1,(4,1))): X[:,i]=N+g_*l(L)*BASE['sw']; X[:,i+1]=X[:,i]+l(D[:,3+s])*BASE['ua']; X[:,i+2]=X[:,i+1]+l(D[:,5+s])*BASE['fa']; h=i+6; X[:,h]=g_*l(L)*BASE['hw']; X[:,h+1]=X[:,h]+l(D[:,7+s])*BASE['th']; X[:,h+2]=X[:,h+1]+l(D[:,9+s])*BASE['sh']
    return X
P_={'facing':[1],'torso':[0],'head':[2],'upper arms':[3,4],'forearms':[5,6],'thighs':[7,8],'shins':[9,10]}; ALL=list(P_)
def test(names,**kw):
    ix=[i for k in names for i in P_[k]]; w=np.zeros(11); w[ix]=1
    g_,u=quant(GA,**kw)[:,ix].reshape(len(GA),-1),quant(QU,**kw)[:,ix].reshape(m,-1); s=u@g_.T; t=s[np.arange(m),Q]; rank=(s>t[:,None]+1e-6).sum(1)+((np.abs(s-t[:,None])<=1e-6).sum(1)-1)/2
    z=np.einsum('ndk,nk->nd',quant(DC.reshape(-1,11,3),**kw)[:,ix].reshape(m,9,-1),u); tie=np.abs(z-t[:,None])<1e-6; win=np.where(tie,.5,z<t[:,None])
    d,_=part_dist(quant(Dr,**kw),Cr,quant(Dr,**kw),Cr,w=WT*w); M=quant(Dr,**kw)[:,MP]*[-1,1,1]; dm,_=part_dist(quant(Dr,**kw),Cr,M,Cr[:,MP],w=WT*w); sc=score(np.minimum(d,dm+.02),T,TR=TR)
    J0,J1=redraw(GA[Q]),redraw(quant(GA[Q],**kw)); e=np.linalg.norm(J1-J0,axis=2).mean()/3.1*100 if len(names)==7 else np.nan
    return dict(first=(rank<1).mean()*100,top10=(rank<10).mean()*100,typical_rank=np.median(rank)+1,trap_limb=win[:,:8][DV[:,:8]].mean()*100,trap_back=win[:,8][DV[:,8]].mean()*100,quality=sc['quality']*100,redraw=e)
R=[]
def go(label,names,**kw): o=dict(description=label,**test(names,**kw)); R.append(o); print('%-46s 1st %3.0f%%  first ten %3.0f%%  typical place %5.0f | trap: limb %3.0f%% back %3.0f%% | order kept %3.0f | redraw error %s'%(label,o['first'],o['top10'],o['typical_rank'],o['trap_limb'],o['trap_back'],o['quality'],'%.1f%%'%o['redraw'] if o['redraw']==o['redraw'] else '-'),flush=True)
print('-- which parts (exact directions), best next part each time'); cur=[]
while len(cur)<7:
    c=max([k for k in ALL if k not in cur],key=lambda k:test(cur+[k])['quality']); cur.append(c); go(('+ ' if len(cur)>1 else '')+c,cur)
print('-- leave one out'); [go('all but '+k,[q for q in ALL if q!=k]) for k in ALL]
print('-- how precise (all parts)'); go('flat 2D lines only, no facing, no depth',[k for k in ALL if k!='facing'],dep=0)
for l,k in(('exact, no depth at all',dict(dep=0)),('exact + 3 depth levels',dict(dep=3)),('exact + 5 depth levels',dict(dep=5)),('16 directions, 3 depths, 16 facings',dict(ang=16,dep=3,face=16)),('16 directions, 5 depths, 16 facings',dict(ang=16,dep=5,face=16)),('12 directions, 3 depths, 8 facings',dict(ang=12,dep=3,face=8)),('8 directions, 3 depths, 8 facings',dict(ang=8,dep=3,face=8)),('8 directions, no depth, 8 facings',dict(ang=8,dep=0,face=8)),('8 directions, 3 depths, 4 facings',dict(ang=8,dep=3,face=4))): go(l,ALL,**k)
w=csv.DictWriter(open(ROOT+'/results/minimal_pose.csv','w',newline=''),R[0].keys()); w.writeheader(); [w.writerow({k:(round(float(v),2) if not isinstance(v,str) else v) for k,v in o.items()}) for o in R]
