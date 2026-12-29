"""Draws 200 random figures (100 per series, one per page, any chapter) and makes numbered picture sheets to label by eye."""
import random,glob,json,sqlite3; from models import *
rng=random.Random(2027); m=MangaDetector(); used={r[0] for r in sqlite3.connect('file:'+ROOT+'/mangaposer.db?mode=ro',uri=True).execute('select file from page')}; out=[]; seen=0
for tag,s in(('A','Toilet-Bound Hanako-kun'),('B',"Monthly Girls' Nozaki-kun")):
    P=[os.path.relpath(z,ROOT)+'::'+n for z in sorted(glob.glob(glob.escape(ROOT+'/library/'+s)+'/*.cbz')) for n in sorted(zipfile.ZipFile(z).namelist()) if n.lower().endswith(('.webp','.jpg','.png'))]; rng.shuffle(P); k=0
    for p in P:
        if k==100: break
        if p in used: continue
        im=imread(p); seen+=1
        if im is None: continue
        B=[(c,b) for n,c,b in m(im) if n=='body' and c>.5 and b[3]-b[1]>=150 and b[2]-b[0]>=60]
        if B: c,b=rng.choice(B); out.append(dict(id=f'{tag}{k}',ref=p,box=b,conf=round(c,3))); k+=1
json.dump(out,open(ROOT+'/cache/check/sample200.json','w'),indent=0); print(len(out),'from',seen,'pages')
os.makedirs(ROOT+'/cache/check/s200',exist_ok=True)
for a in range(0,200,10):
    row=[]
    for o in out[a:a+10]:
        im=imread(o['ref']); x0,y0,x1,y1=map(int,o['box']); c=im[y0:y1,x0:x1]; k=min(440/c.shape[0],340/c.shape[1]); c=cv2.resize(c,None,fx=k,fy=k,interpolation=cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC); h,w=c.shape[:2]; u=np.full((h+38,w+34,3),255,np.uint8); u[22:22+h,28:28+w]=c
        for q in range(0,101,10):
            X=28+int(q*(w-1)/100); Y=22+int(q*(h-1)/100); cv2.line(u,(X,22),(X,22+h),(255,190,120) if q%50 else (60,60,255),1); cv2.line(u,(28,Y),(28+w,Y),(255,190,120) if q%50 else (60,60,255),1)
            if q%20==0: cv2.putText(u,str(q),(X-6,h+35),0,.36,(0,0,160),1); cv2.putText(u,str(q),(1,Y+4),0,.36,(0,0,160),1)
        cv2.putText(u,o['id'],(28,15),0,.55,(0,0,200),2); v=np.full((480,376,3),255,np.uint8); v[:min(480,u.shape[0]),:min(376,u.shape[1])]=u[:480,:376]; row.append(v)
    cv2.imwrite(ROOT+f'/cache/check/s200/{a:03d}.jpg',np.vstack([np.hstack(row[:5]),np.hstack(row[5:])]),[1,86])
