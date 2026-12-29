"""Draws the hand-read joints over the art (orange = character's right, blue = left)."""
import sqlite3,json; from models import *
d=sqlite3.connect('file:'+ROOT+'/mangaposer.db?mode=ro',uri=True); T=[]
for f,x0,y0,x1,y1,j,n,yaw in d.execute("select p.file,f.x0,f.y0,f.x1,f.y1,q.joints,f.note,q.facing from figure f join page p on p.id=f.page_id join pose q on q.figure_id=f.id where (f.note like 'truth A%' or f.note like 'truth B%') and q.source='ai by eye'"):
    im=imread(f); j=json.loads(j); c=im[int(y0):int(y1),int(x0):int(x1)]; k=min(225/c.shape[0],190/c.shape[1]); c=cv2.resize(c,None,fx=k,fy=k); P=lambda q:(int((q[0]-x0)*k),int((q[1]-y0)*k))
    for a,b in[('shoulder','elbow'),('elbow','wrist'),('hip','knee'),('knee','ankle')]:
        for s,col in(('r_',(0,90,255)),('l_',(230,140,0))):
            if j[s+a] and j[s+b]: cv2.line(c,P(j[s+a]),P(j[s+b]),col,3)
    for a,b in[('r_shoulder','l_shoulder'),('r_hip','l_hip'),('r_shoulder','r_hip'),('l_shoulder','l_hip')]:
        if j[a] and j[b]: cv2.line(c,P(j[a]),P(j[b]),(0,0,220),2)
    for q,v in j.items():
        if v: cv2.circle(c,P(v),4,(0,90,255) if q[0:2]=='r_' else (230,140,0) if q[0:2]=='l_' else (0,160,0),-1)
    u=np.full((246,192,3),255,np.uint8); u[20:20+c.shape[0],:c.shape[1]]=c[:226,:192]; cv2.putText(u,f'{n[6:]} {yaw}',(2,15),0,.45,(0,0,200),1); T.append(u)
while len(T)%60: T.append(np.full((246,192,3),255,np.uint8))
for a in range(0,len(T),60): cv2.imwrite(ROOT+f'/cache/check/truth_r{a//60}.jpg',np.vstack([np.hstack(T[i:i+10]) for i in range(a,a+60,10)]),[1,84])
print(len(T))
