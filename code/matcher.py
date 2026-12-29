"""Pose difference tuned for drawing reference. Joints: 13x3 (x,y,confidence), NaN when not visible. 0 = same pose, 1 = nothing alike."""
import numpy as np
N='H RS RE RW LS LE LW RH RK RA LH LK LA'.split(); J={n:i for i,n in enumerate(N)}
MIR=[J[n if n=='H' else ('L' if n[0]=='R' else 'R')+n[1:]] for n in N]
# group weights: big masses first
# knee/hand (position rather than angle) help seated poses slightly but hurt chibi proportions, so they start at 0
W0=dict(torso=.20,head=.08,uparm=.16,forearm=.12,thigh=.18,shin=.08,facing=.18,knee=0,hand=0)
LIMB=[('uparm','RS','RE'),('uparm','LS','LE'),('forearm','RE','RW'),('forearm','LE','LW'),('thigh','RH','RK'),('thigh','LH','LK'),('shin','RK','RA'),('shin','LK','LA')]
DEAD=12.; CAP=90.
def feat(k):
    k=np.asarray(k,float); p=k[:,:2]; c=np.where(np.isnan(p[:,0]),0,k[:,2]); g=lambda n:p[J[n]]; cf=lambda *n:min(c[J[x]] for x in n)
    f={}; ms=(g('RS')+g('LS'))/2; mh=(g('RH')+g('LH'))/2; sc=cf('RS','LS'); hc=min(sc,cf('RH','LH'))
    if hc==0 and sc>0 and cf('RH')+cf('LH')>0: mh=g('RH') if c[J['RH']] else g('LH'); hc=.6*sc
    sw=np.linalg.norm(g('RS')-g('LS')) if sc else np.nan; th=np.linalg.norm(ms-mh) if hc else np.nan
    size=np.nanmax([th,1.2*sw]) if sc else np.nan
    if not size>0: return None
    ang=lambda a,b:np.degrees(np.arctan2(*(b-a)[::-1]))
    f['torso']=[(ang(ms,mh),hc)] ; f['head']=[(ang(ms,g('H')),min(sc,cf('H')))]
    for grp,a,b in LIMB:
        w=cf(a,b); L=np.linalg.norm(g(a)-g(b)) if w else 0
        f.setdefault(grp,[]).append((ang(g(a),g(b)) if w else 0,w*min(1,L/(.35*size))))   # a limb pointing at the viewer has no reliable angle
    # position features survive foreshortening: how far knees sit below the shoulders, where hands sit relative to the chest (in torso units)
    f['knee']=[((g(n)-ms)[1]/size if cf(n) else 0,min(sc,cf(n))) for n in ('RK','LK')]
    f['hand']=[((g(n)-ms)/size if cf(n) else np.zeros(2),min(sc,cf(n))) for n in ('RW','LW')]
    f['facing']=(float(np.clip((g('LS')-g('RS'))[0]/size,-.9,.9)/.9),sc)   # +1 front, 0 side, -1 back
    # which way a side-on figure faces cannot be read from shoulders; use head offset
    return f
def _d(f,g,W):
    num=den=tot=0
    for grp,w in W.items():
        if grp=='facing':
            c=min(f[grp][1],g[grp][1]); num+=w*c*min(1,max(0,abs(f[grp][0]-g[grp][0])-.25)/1.0); den+=w*c; tot+=w; continue
        for (a,ca),(b,cb) in zip(f[grp],g[grp]):
            e=w/len(f[grp]); c=np.sqrt(ca*cb); tot+=e
            if c and grp in('knee','hand'): num+=e*c*min(1,max(0,np.linalg.norm(np.atleast_1d(a-b))-.12)/.7); den+=e*c
            elif c: gap=abs((a-b+180)%360-180); num+=e*c*min(1,max(0,gap-DEAD)/(CAP-DEAD)); den+=e*c
    if den==0: return 1.
    return num/den+.25*max(0,.6-den/tot)+.12*(1-den/tot)
def mirror(k,): k=np.asarray(k,float)[MIR].copy(); k[:,0]*=-1; return k
def distance(a,b,W=W0,flip=True):
    f,g=feat(a),feat(b)
    if f is None or g is None: return 1.,False
    d=_d(f,g,W)
    if flip:
        m=_d(f,feat(mirror(b)),W)+.02
        if m<d: return m,True
    return d,False
def paper2022(a,b):
    """Chen & Zwicker 2022: joint-to-joint distances / longest box side (adapted: averaged over joint pairs both figures show)."""
    def D(k): k=np.asarray(k,float); p=k[:,:2]; q=p[~np.isnan(p[:,0])]; s=np.ptp(q,0).max(); return np.linalg.norm(p[:,None]-p[None],axis=-1)/s
    x=(D(a)-D(b))[np.triu_indices(13,1)]; x=x[~np.isnan(x)]; return np.sqrt((x**2).mean()) if len(x)>2 else 9.
