"""Pose-matching benchmark. Every figure = 2D joints (what a pose reader sees) + a hidden 3D answer.
Camera frame: x right, y DOWN (image), z toward the viewer. 11 parts, each a 3D unit direction:
0 torso(up) 1 front-of-chest 2 head 3/4 upper arm R/L 5/6 forearm R/L 7/8 thigh R/L 9/10 shin R/L"""
import numpy as np, sqlite3
JN='H RS RE RW LS LE LW RH RK RA LH LK LA'.split(); J={n:i for i,n in enumerate(JN)}
PARTS=['torso','chest','head','UR','UL','FR','FL','TR','TL','SR','SL']; P={n:i for i,n in enumerate(PARTS)}
BONE={3:('RS','RE'),4:('LS','LE'),5:('RE','RW'),6:('LE','LW'),7:('RH','RK'),8:('LH','LK'),9:('RK','RA'),10:('LK','LA')}
WT=np.array([.16,.20,.06,.08,.08,.06,.06,.10,.10,.05,.05])       # big masses count most
MP=[0,1,2,4,3,6,5,8,7,10,9]; MJ=[0,4,5,6,1,2,3,10,11,12,7,8,9]
unit=lambda v:v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-9)
def part_dist(A,ca,B,cb,w=WT,dead=10.,cap=90.):
    """A [n,11,3] unit dirs, ca [n,11] confidence -> n x m distance and shared weight"""
    ang=np.degrees(np.arccos(np.clip(np.einsum('apk,bpk->abp',A,B),-1,1))); e=np.clip((ang-dead)/(cap-dead),0,1)
    W=w*np.sqrt(ca[:,None]*cb[None]); s=W.sum(-1); return (W*e).sum(-1)/np.maximum(s,1e-9),s
def with_mirror(A,ca,B,cb,**k):
    d,s=part_dist(A,ca,B,cb,**k); M=B[:,MP]*[-1,1,1]; dm,sm=part_dist(A,ca,M,cb[:,MP],**k); u=dm+.02<d; return np.where(u,dm+.02,d),np.where(u,sm,s)
# ---------- 3D body: directions in body frame (x = person's left, y up, z front) -> joints
BASE=dict(neck=.0,torso=1.,sw=.36,hw=.2,ua=.6,fa=.52,th=.88,sh=.84,hd=.42)
def style(rng,n):
    S={k:np.full(n,v)*np.exp(rng.normal(0,.08,n)) for k,v in BASE.items()}
    chibi=rng.random(n)<.2; limb=np.where(chibi,rng.uniform(.45,.75,n),rng.uniform(.9,1.2,n))
    for k in('ua','fa','th','sh'): S[k]=S[k]*limb
    S['hd']=np.where(chibi,S['hd']*1.5,S['hd']); S['sw']=S['sw']*rng.uniform(.8,1.25,n); return S
def rot(ax,a):
    c,s=np.cos(a),np.sin(a); o,z=np.ones_like(a),np.zeros_like(a)
    m={'x':[o,z,z,z,c,-s,z,s,c],'y':[c,z,s,z,o,z,-s,z,c],'z':[c,-s,z,s,c,z,z,z,o]}[ax]; return np.stack(m,-1).reshape(-1,3,3)
def render(body,yaw,pitch,roll,S,persp=.12):
    """body: dict torso[n,3](world up-ish), chest[n,3], head, UR.. in WORLD-upright person frame. returns joints2d [n,13,2], dirs cam [n,11,3]"""
    R=rot('z',roll)@rot('x',pitch)@rot('y',yaw); D=np.stack([body[k] for k in PARTS],1); D=unit(D)
    left=np.cross(D[:,0],D[:,1]); n=len(D); X=np.zeros((n,13,3)); l=lambda k:S[k][:,None]
    neck=D[:,0]*l('torso'); X[:,J['H']]=neck+D[:,2]*l('hd')
    for s,q in(('R',-1),('L',1)):
        i=0 if s=='R' else 1
        X[:,J[s+'S']]=neck+q*left*l('sw'); X[:,J[s+'E']]=X[:,J[s+'S']]+D[:,3+i]*l('ua'); X[:,J[s+'W']]=X[:,J[s+'E']]+D[:,5+i]*l('fa')
        X[:,J[s+'H']]=q*left*l('hw'); X[:,J[s+'K']]=X[:,J[s+'H']]+D[:,7+i]*l('th'); X[:,J[s+'A']]=X[:,J[s+'K']]+D[:,9+i]*l('sh')
    C=np.einsum('nij,npj->npi',R,X); d=np.einsum('nij,npj->npi',R,D); f=1/(1-persp*C[...,2]/2)
    return np.stack([C[...,0]*f,-C[...,1]*f],-1),d*[1,-1,1]
# ---------- TEST poses: hand-written archetypes. limb vectors = (outward, up, forward)
A={ # torso(lean fwd deg, side deg) ; arms R,L (upper, fore) ; legs R,L (thigh, shin)
'stand':(0,0,'d d','d d','s s','s s'),'relaxed':(2,6,'d f1','d d','s s','o s'),'crossed':(0,0,'df in','df in','s s','s s'),
'akimbo':(0,0,'od in','od in','o s','o s'),'handsback':(0,0,'db ib','db ib','s s','s s'),'onehip':(0,8,'od in','d d','o s','s s'),
'point':(3,0,'f f','d d','s s','o s'),'punch':(12,5,'f f','db uf','lf s','lb lb'),'wave':(0,0,'o u','d d','s s','s s'),
'armsup':(0,0,'uo u','uo u','o s','o s'),'reach':(5,8,'uo uo','d d','s s','o s'),'handface':(4,0,'df u','d d','s s','s s'),
'pray':(3,0,'df uin','df uin','s s','s s'),'carry':(-5,0,'df f','df f','s s','s s'),'phone':(8,0,'df uf','d d','s s','s s'),
'walk':(4,0,'df df','db d','lf s','lb lb'),'run':(18,0,'df uf','db f','hf bk','lb bk'),'sprint':(30,0,'f u','b d','hf bk','b b'),
'kick':(-15,10,'od f','o o','f f','s s'),'jump':(5,0,'uo u','uo u','hf bk','o bk'),'lunge':(10,0,'od in','d f1','hf s','b b'),
'chair':(2,0,'df f1','df f1','hf s','hf s'),'chairlean':(35,0,'df f','df f','hf s','hf s'),'chaircross':(-8,0,'d in','od in','hf s','hf si'),
'desk':(20,0,'f in','f in','hf s','hf s'),'slouch':(-25,0,'d f1','od d','hf s','ho s'),'seiza':(3,0,'d f1','d f1','hf bb','hf bb'),
'kneel1':(5,0,'d f1','df f1','hf s','s bb'),'kneel2':(0,0,'d d','d d','s bb','s bb'),'crouch':(30,0,'df f','df f','uf bk','uf bk'),
'hugknees':(20,0,'f in','f in','uf bk','uf bk'),'crossleg':(8,0,'df in','df in','ho ci','ho ci'),'floorback':(-30,0,'db db','db db','uf bk','hf hf'),
'sitlegs':(0,0,'d d','d f1','hf hf','hf hf'),'allfours':(80,0,'dw dw','dw dw','dn bb2','dn bb2'),'bow':(55,0,'hang hang','hang hang','s s','s s'),
'lieback':(-88,0,'fl fl','fo fo','fl fl','fl fl'),'lieside':(-85,30,'f u','fl fl','hf bk','fl fl'),'swordup':(5,0,'uf uf','uf ui','lf s','lb s'),'fall':(-40,20,'uo u','o uo','hf f','uf f')}
V={'d':(.12,-1,.05),'f1':(-.1,-.75,.7),'df':(.15,-.85,.45),'db':(.2,-.9,-.4),'od':(.75,-.65,-.1),'in':(-.95,-.1,.45),'ib':(-.8,-.45,-.3),'f':(-.05,-.05,1),'uf':(-.1,.65,.7),
'o':(.28,-.95,.05),'u':(0,1,.1),'uo':(.6,.8,.1),'uin':(-.45,.8,.45),'ui':(-.5,.8,.2),'b':(.1,-.6,-.8),'s':(.04,-1,0),'lf':(.05,-.9,.42),'lb':(.05,-.9,-.42),'hf':(.12,-.05,1),
'ho':(.75,-.1,.65),'bk':(0,-.85,-.5),'bb':(0,-.12,-1),'bb2':(0,-.1,-1),'si':(-.5,-.75,.35),'ci':(-.95,-.2,-.05),'dw':(.05,-1,.05),'dn':(.05,-1,.05),'hang':(.05,-1,.05),
'fl':(.15,-.02,1),'fo':(.8,-.02,.6),'uf2':(.1,.5,.85)}
def _limb(k,side): v=np.array(V[k],float); v[0]*=side; return v
def archetypes(rng,n,jit=11.):
    names=list(A); lab=rng.integers(len(names),size=n); B={k:np.zeros((n,3)) for k in PARTS}
    for i,t in enumerate(lab):
        fw,sd,ar,al,lr,ll=A[names[t]]; f,s=np.radians(fw),np.radians(sd)*rng.choice([-1,1])
        B['torso'][i]=(np.sin(s),np.cos(f)*np.cos(s),np.sin(f)); tw=rng.normal(0,.2); c=np.array([np.sin(tw),-np.sin(f),np.cos(f)]); T=unit(B['torso'][i]); B['chest'][i]=unit(c-T*(c@T))
        B['head'][i]=T+[0,.35,.12]
        if rng.random()<.5: ar,al,lr,ll=al,ar,ll,lr
        for q,a,l in((-1,ar,lr),(1,al,ll)):
            s_='R' if q<0 else 'L'; u,o=a.split(); t_,h=l.split(); B['U'+s_][i]=_limb(u,q);B['F'+s_][i]=_limb(o,q);B['T'+s_][i]=_limb(t_,q);B['S'+s_][i]=_limb(h,q)
    for k in PARTS:
        if k!='chest': B[k]=unit(unit(B[k])+rng.normal(0,np.radians(jit*(.4 if k=='torso' else 1)),(n,3)))
    B['chest']=unit(B['chest']-B['torso']*(B['chest']*B['torso']).sum(1,keepdims=True)); return B,np.array(names)[lab]
# ---------- TRAINING poses: random joint rotations inside human limits; knows nothing of the archetypes above
def random_bodies(rng,n):
    up=np.tile([0,1.,0],(n,1)); f=np.radians(np.where(rng.random(n)<.7,rng.normal(4,14,n),rng.uniform(-90,90,n))); s=np.radians(rng.normal(0,10,n)); tw=rng.normal(0,.25,n)
    B={}; T=unit(np.stack([np.sin(s),np.cos(f)*np.cos(s),np.sin(f)],1)); c=np.stack([np.sin(tw),-np.sin(f),np.cos(f)],1); C=unit(c-T*(c*T).sum(1,keepdims=True)); L=np.cross(T,C)
    B['torso'],B['chest']=T,C; B['head']=unit(T+.35*up+.12*C+rng.normal(0,.2,(n,3))); grav=rng.random(n)[:,None]
    def flex(d,axis,a): a=a[:,None]; return d*np.cos(a)+np.cross(axis,d)*np.sin(a)+axis*(axis*d).sum(1,keepdims=True)*(1-np.cos(a))
    for q,s_ in((-1,'R'),(1,'L')):
        o=q*L; fwd=rng.normal(.35,.6,n)[:,None]; out=np.abs(rng.normal(.2,.35,n))[:,None]-.05; dn=np.where(rng.random(n)<.75,1,rng.uniform(-1,1,n))[:,None]
        base=-T*(1-grav)-up*grav; ua=unit(base*dn+C*fwd+o*out+rng.normal(0,.12,(n,3))); a=np.abs(rng.normal(0,1,n))*.9; a=np.minimum(a,2.5)
        h=unit(np.cross(ua,unit(C*1.0-o*rng.uniform(-.3,1.3,n)[:,None]+T*.3))); B['U'+s_]=ua; B['F'+s_]=unit(flex(ua,h,a))
        hip=np.where(rng.random(n)<.45,np.abs(rng.normal(0,.25,n))*rng.choice([-1,1],n),rng.uniform(.2,2.1,n)); 
        legdown=np.where(rng.random(n)[:,None]<.75,-up,-T); Cf=unit(C-legdown*(C*legdown).sum(1,keepdims=True)); ab=np.abs(rng.normal(0,.3,n))
        th=unit(legdown*np.cos(hip)[:,None]+Cf*np.sin(hip)[:,None]+o*np.tan(np.minimum(ab,1.1))[:,None]); kn=np.where(rng.random(n)<.45,np.abs(rng.normal(0,.2,n)),rng.uniform(0,2.6,n))
        B['T'+s_]=th; ax=unit(np.cross(th,unit(-Cf*np.cos(hip)[:,None]+legdown*np.sin(hip)[:,None]+1e-3*L+rng.normal(0,.15,(n,3))))); B['S'+s_]=unit(flex(th,ax,kn))
    return B
def camera(rng,n):
    yaw=np.where(rng.random(n)<.6,rng.normal(0,.6,n),rng.uniform(-np.pi,np.pi,n)); return yaw,rng.normal(.08,.22,n),rng.normal(0,.06,n)
def damage(rng,X,noise=.03,crop=True):
    n=len(X); X=X.copy(); size=np.ptp(X[...,1],1).clip(1.2); X+=rng.normal(0,1,X.shape)*(noise*size)[:,None,None]; vis=np.ones((n,13),bool); r=rng.random(n) if crop else np.ones(n)
    for lo,hi,js in((0,.25,'RK RA LK LA'),(.25,.4,'RA LA'),(.4,.5,'RK RA LK LA RH LH')): vis[np.ix_((r>=lo)&(r<hi),[J[j] for j in js.split()])]=False
    if crop:
        for js in('RE RW','LE LW','RW','LW','RH LH'): vis[np.ix_(rng.random(n)<.07,[J[j] for j in js.split()])]=False
    X[~vis]=np.nan; return X,vis
def part_vis(vis):
    """a part is judged if its far end is drawn (thighs behind a raised knee still count)"""
    v=lambda j:vis[:,J[j]]; sh=v('RS')&v('LS'); return np.stack([sh,sh,sh&v('H'),v('RE'),v('LE'),v('RW')&v('RE'),v('LW')&v('LE'),v('RK'),v('LK'),v('RA')&v('RK'),v('LA')&v('LK')],1).astype(float)
def synth_test(seed,n,noise=.03,crop=True):
    rng=np.random.default_rng(seed); B,lab=archetypes(rng,n); y,p,r=camera(rng,n); X,D=render(B,y,p,r,style(rng,n)); X2,v=damage(rng,X,noise,crop); 
    # twin: same pose and nearly same view, drawn with another body, other noise and other crop
    X3,_=render(B,y+rng.normal(0,.09,n),p+rng.normal(0,.06,n),r,style(rng,n)); X3,v3=damage(rng,X3,noise,crop)
    return dict(X=X2,D=D,c=part_vis(v),lab=lab,twin=X3)
def synth_train(seed,n,noise=.03):
    rng=np.random.default_rng(seed); B=random_bodies(rng,n); X,D=render(B,*camera(rng,n),style(rng,n)); X,v=damage(rng,X,rng.uniform(0,.05,n),True); return X,D
def real(folder):
    db=sqlite3.connect(f'file:{folder}/pose.db?mode=ro&immutable=1',uri=True); dep={}
    for l in open(folder+'/bench/depth.txt'):
        if l[0]!='#': t=l.split(); dep[int(t[0])]=dict(x.split('=') for x in t[1:])
    X=[];D=[];C=[];M=[]
    for f,new in((folder+'/labels.txt',0),(folder+'/bench/labels_new.txt',1)):
        for l in open(f):
            if l[0]=='#': continue
            a,b=l.split('|'); i,y,st,ar=a.split(); i=int(i); x0,y0,x1,y1=db.execute('select x0,y0,x1,y1 from figure where id=?',(i,)).fetchone(); w,h=x1-x0,y1-y0
            k=np.array([[np.nan]*2 if v=='-' else [float(q)*s/100 for q,s in zip(v.split(','),(w,h))] for v in b.split()])/h; q=dep.get(i,{}); d=np.zeros((11,3)); c=np.zeros(11)
            g=lambda n:k[J[n]]; el=np.radians(float(q.get('T',0))); yw=np.radians(float(y)); hp=np.nanmean([g('RH'),g('LH')],0) if not np.isnan([g('RH')[0],g('LH')[0]]).all() else None
            ms=(g('RS')+g('LS'))/2; t=unit(ms-hp) if hp is not None else np.array([0,-1.]); T=np.r_[t*np.cos(el),np.sin(el)]; F=np.array([np.sin(yw),0,np.cos(yw)]); F=unit(F-T*(F@T)); d[0],d[1]=T,F; c[:2]=1
            if not np.isnan(g('H')[0]): d[2]=np.r_[unit(g('H')-ms),0]; c[2]=1
            for p,(u,v) in BONE.items():
                s=q.get(PARTS[p]); 
                if s and ':' in s: aa,e=map(float,s.split(':')); aa,e=np.radians(aa),np.radians(e); d[p]=(np.cos(aa)*np.cos(e),np.sin(aa)*np.cos(e),np.sin(e)); c[p]=1
                elif not np.isnan([g(u)[0],g(v)[0]]).any(): e=np.radians(float(s or 0)); d[p]=np.r_[unit(g(v)-g(u))*np.cos(e),np.sin(e)]; c[p]=1
            X.append(k);D.append(d);C.append(c);M.append((i,new,st,ar,int(y)))
    return dict(X=np.array(X),D=np.array(D),c=np.array(C),meta=M)
# ---------- scoring
def truth(T): return with_mirror(T['D'],T['c'],T['D'],T['c'])
def score(S,T,queries=None,seed=0,ntrip=200,TR=None):
    G,sh=TR if TR is not None else truth(T); n=len(G); rng=np.random.default_rng(seed); ok=[];qual=[];fb=[];nn=[]
    for q in(range(n) if queries is None else queries):
        c=np.array([j for j in range(n) if j!=q and sh[q,j]>=.5])
        if len(c)<12: continue
        a,b=rng.choice(c,ntrip),rng.choice(c,ntrip); m=np.abs(G[q,a]-G[q,b])>.12; a,b=a[m],b[m]
        ok.append(np.mean(((S[q,a]<S[q,b])==(G[q,a]<G[q,b])))) if m.any() else None
        top=c[np.argsort(S[q,c],kind='stable')[:5]]; best=np.sort(G[q,c])[:5].mean(); qual.append((G[q,c].mean()-G[q,top].mean())/(G[q,c].mean()-best))
        fb.append(np.mean((T['D'][q,1]@T['D'][top,1].T)<-.34))
    return dict(closer=np.mean(ok),quality=np.mean(qual),frontback=np.mean(fb),_q=np.array(qual),_ok=np.array(ok))
