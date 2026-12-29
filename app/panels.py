"""The true outline of a panel. The finder gives a square box; this looks for the straight drawn border on each side, at any slant, with an empty gutter outside it."""
import numpy as np,cv2
def outline(gray,b,reach=.42,size=420):
    """gray: whole page. b: x0 y0 x1 y1. Returns 4 corners (top left, top right, bottom right, bottom left) and how many sides were found"""
    x0,y0,x1,y1=[float(v) for v in b]; w,h=x1-x0,y1-y0; m=.06*max(w,h)+4; X0,Y0=int(max(0,x0-m)),int(max(0,y0-m)); c=gray[Y0:int(y1+m)+1,X0:int(x1+m)+1]
    if min(c.shape)<30: return np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]]),0
    s=min(1.,size/max(c.shape)); q=cv2.resize(c,None,fx=s,fy=s,interpolation=cv2.INTER_AREA) if s<1 else c; bx=[(x0-X0)*s,(y0-Y0)*s,(x1-X0)*s,(y1-Y0)*s]; lines=[]; found=0
    for side in range(4):      # top, right, bottom, left; each turned so that its border is the top edge
        g=np.rot90(q,side); H,W=g.shape; B=[(bx[0],bx[1],bx[2],bx[3]),(bx[1],q.shape[1]-bx[2],bx[3],q.shape[1]-bx[0]),(q.shape[1]-bx[2],q.shape[0]-bx[3],q.shape[1]-bx[0],q.shape[0]-bx[1]),(q.shape[0]-bx[3],bx[0],q.shape[0]-bx[1],bx[2])][side]; l,t,r,bt=B
        ink=(g<140); d=cv2.dilate(ink.astype(np.uint8),np.ones((3,1),np.uint8)).astype(np.float32); white=(g>225).astype(np.float32); n=90; u=np.linspace(l+.04*(r-l),r-.04*(r-l),n); top=np.arange(max(1,t-6),min(H-2,t+reach*(bt-t)),2.); L,K=np.meshgrid(top,top,indexing='ij'); f=(u-l)/max(1,r-l); Y=(L[...,None]*(1-f)+K[...,None]*f); ui=np.clip(u.astype(int),0,W-1)
        yi=np.clip(Y.round().astype(int),0,H-1); on=d[yi,ui]; out=np.maximum(white[np.clip(yi-4,0,H-1),ui],(yi-4<0)); out2=np.maximum(white[np.clip(yi-7,0,H-1),ui],(yi-7<0)); sc=(on*out*out2).mean(-1); run=on.mean(-1); steep=np.abs(L-K)/max(1,r-l); v=sc-.10*steep-.15*(np.minimum(L,K)-t).clip(0)/max(1,bt-t)*1.
        v[(steep>.75)|(run<.6)]=-1; i,j=np.unravel_index(v.argmax(),v.shape); a,z=(top[i],top[j]) if sc[i,j]>=.55 and v[i,j]>0 else (t,t); found+=sc[i,j]>=.55
        P=np.array([[l,a],[r,z]])
        T={0:lambda p:p,1:lambda p:np.c_[q.shape[1]-p[:,1],p[:,0]],2:lambda p:np.c_[q.shape[1]-p[:,0],q.shape[0]-p[:,1]],3:lambda p:np.c_[p[:,1],q.shape[0]-p[:,0]]}[side]; lines.append(T(P))
    def cross(A,B):
        d1=A[1]-A[0]; d2=B[1]-B[0]; k=d1[0]*d2[1]-d1[1]*d2[0]
        return A[1] if abs(k)<1e-6 else A[0]+d1*((B[0]-A[0])[0]*d2[1]-(B[0]-A[0])[1]*d2[0])/k
    C=np.array([cross(lines[3],lines[0]),cross(lines[0],lines[1]),cross(lines[1],lines[2]),cross(lines[2],lines[3])]); C=C/s+[X0,Y0]; ar=cv2.contourArea(C.astype(np.float32))
    if not np.isfinite(C).all() or ar<.4*w*h or ar>1.15*w*h: return np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]]),0
    return C,int(found)
def clip(P,a,b,inside):
    """keep the part of polygon P on the same side of line a-b as the point inside"""
    f=lambda p:(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]); s=np.sign(f(inside)); O=[]
    for i in range(len(P)):
        p,q=P[i],P[(i+1)%len(P)]; u,v=f(p)*s,f(q)*s
        if u>=0: O.append(p)
        if u*v<0: O.append(p+(q-p)*u/(u-v))
    return np.array(O)
cr=lambda u,v:u[0]*v[1]-u[1]*v[0]
def outlines(im,B):
    """every panel on a page. Where one panel's slanted edge is clear and its neighbor's isn't, the neighbor is cut along it too"""
    g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY) if im.ndim==3 else im; B=[b[:4] for b in B]; P=[outline(g,b) for b in B]; Z=[p for p,_ in P]; C=[p.mean(0) for p in Z]; out=[z.copy() for z in Z]
    for i,(z,n) in enumerate(P):
        if n<2: continue
        for k in range(4):
            a,b=z[k],z[(k+1)%4]; d=np.abs(b-a); L=np.hypot(*d)
            if min(d)<.05*L: continue      # a level or upright edge: the box is already right
            for j in range(len(Z)):
                if j==i or (cr(b-a,C[j]-a)>0)==(cr(b-a,C[i]-a)>0): continue
                bx=B[j]; t=np.array([a+(b-a)*u for u in np.linspace(.05,.95,10)]); hit=((t[:,0]>bx[0]+3)&(t[:,0]<bx[2]-3)&(t[:,1]>bx[1]+3)&(t[:,1]<bx[3]-3)).mean()
                if hit<.3: continue
                q=clip(out[j],a,b,C[j])
                if len(q)>=3 and cv2.contourArea(q.astype(np.float32))>.5*cv2.contourArea(out[j].astype(np.float32)): out[j]=q
    return out
