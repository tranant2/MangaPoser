"""Try a bigger joint reader (SDPose) on a rented Modal graphics card, and score it against DWPose, which the app uses now.

One time:   uv run --no-sync --with modal modal setup
The test:   uv run --no-sync --with modal modal run code/gpu_test.py::main
The cards:  uv run --no-sync --with modal modal run code/gpu_test.py::speed      compares three cards and six settings

It sends the 232 hand-read test figures (small crops, no whole pages) to your own Modal account, gets joints back, and scores them here.
Nothing is stored on Modal except the model. It stops by itself after 20 minutes at the latest, which is about $0.50 on an A10."""
import modal
REPO,REV='teemosliang/SDPose-Body','5a34e0c7df4c8ea5fc8774c5f2ae4229e962238c'; W,H=768,1024
def fetch(): from huggingface_hub import snapshot_download; snapshot_download(REPO,revision=REV,allow_patterns=['*.json','*.txt','*.safetensors'])
image=modal.Image.debian_slim(python_version='3.11').pip_install('torch==2.7.1','diffusers==0.35.1','transformers==4.56.2','accelerate==1.10.1','huggingface_hub==0.35.3','numpy<2.3','pillow').run_function(fetch)
app=modal.App('manga-pose-gpu-test',image=image)
def load(device='cuda'):
    import torch; from torch import nn; from huggingface_hub import snapshot_download; from diffusers import UNet2DConditionModel,AutoencoderKL; from transformers import CLIPTokenizer,CLIPTextModel; from safetensors.torch import load_file
    d=snapshot_download(REPO,revision=REV,allow_patterns=['*.json','*.txt','*.safetensors']); ty=torch.float16 if device=='cuda' else torch.bfloat16
    with torch.no_grad():
        k=CLIPTokenizer.from_pretrained(d,subfolder='tokenizer')('',padding='do_not_pad',return_tensors='pt').input_ids; te=CLIPTextModel.from_pretrained(d,subfolder='text_encoder'); txt=te(k)[0].to(device,ty); del te
        vae=AutoencoderKL.from_pretrained(d,subfolder='vae',torch_dtype=torch.float32).to(device); vae.decoder=None
        un=UNet2DConditionModel.from_pretrained(d,subfolder='unet',torch_dtype=ty,class_embed_type='projection',projection_class_embeddings_input_dim=4).to(device).eval(); keep=[]; un.up_blocks[-1].register_forward_hook(lambda m,i,o:keep.append(o)); un.conv_out=nn.Identity(); un.conv_norm_out=None
        up=nn.ConvTranspose2d(320,320,4,2,1,bias=False); c1=nn.Conv2d(320,320,1); c2=nn.Conv2d(320,17,1); head=nn.ModuleDict(dict(deconv_layers=nn.ModuleList([up]),conv_layers=nn.ModuleList([c1]),final_layer=c2)); head.load_state_dict(load_file(d+'/decoder/decoder.safetensors')); head.to(device); nm=lambda x:nn.functional.silu(nn.functional.instance_norm(x))
        e=torch.tensor([[1.,0.]],device=device); e=torch.cat([e.sin(),e.cos()],-1).to(ty)
    def heat(x,small):
        keep.clear(); half=small and device=='cuda'
        with torch.autocast('cuda',torch.float16,enabled=half): z=vae.encode(x).latent_dist.mean*.18215
        un(z.to(ty),torch.tensor(999,device=device),txt.expand(len(x),-1,-1),class_labels=e.expand(len(x),-1)); return c2(nm(c1(nm(up(keep[0].float())))))
    return heat,device
def run(m,jobs,batch,flip=True,small=False):
    """jobs: [jpeg bytes, already cut to 768 x 1024]. Returns 17 joints each: x, y on that picture, and how sure"""
    import io,torch,numpy as np; from PIL import Image; from concurrent.futures import ThreadPoolExecutor; heat,device=m; SW=[0,2,1,4,3,6,5,8,7,10,9,12,11,14,13,16,15]; out=[]; op=lambda b:torch.from_numpy(np.array(Image.open(io.BytesIO(b)).convert('RGB'))).permute(2,0,1)
    with torch.no_grad(),ThreadPoolExecutor(4) as ex:
        nxt=lambda i:[ex.submit(op,b) for b in jobs[i:i+batch]]; q_=nxt(0)
        for i in range(0,len(jobs),batch):
            now,q_=q_,nxt(i+batch); x=torch.stack([f.result() for f in now]).to(device).float()/127.5-1; h=heat(x,small)      # the next pictures are opened while the card works
            if flip: h=(h+heat(x.flip(3),small)[:,SW].flip(3))/2
            q=h.flatten(2); s,j=q.max(2); hw,hh=h.shape[3],h.shape[2]; X,Y=j%hw,j//hw; h=h.cpu().numpy(); X,Y,s=X.cpu().numpy(),Y.cpu().numpy(),s.cpu().numpy()
            for a in range(len(x)):
                P=[]
                for n in range(17):      # centre of the bright spot, a little finer than one dot
                    u,v=int(X[a,n]),int(Y[a,n]); y0,x0=max(0,v-6),max(0,u-6); w=np.clip(h[a,n,y0:v+7,x0:u+7],0,None)**2; yy,xx=np.mgrid[y0:y0+w.shape[0],x0:x0+w.shape[1]]; t=w.sum()+1e-9; P.append([float((w*xx).sum()/t)*(W-1)/(hw-1),float((w*yy).sum()/t)*(H-1)/(hh-1),float(s[a,n])])
                out.append(P)
    return out
def read(jobs,device='cuda',flip=True):
    import time; t=time.time(); m=load(device); a=time.time(); o=run(m,jobs,4 if device=='cuda' else 1,flip); return dict(joints=o,load=a-t,read=time.time()-a)
@app.function(gpu='A10',cpu=2,memory=16384,timeout=1200,max_containers=1,retries=0,scaledown_window=5)
def gpu(jobs): return read(jobs)
def cut(im,b):
    """the figure with a little room around it, on white; and how to get back to the page"""
    import cv2,numpy as np; cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; w,h=(b[2]-b[0])*1.25,(b[3]-b[1])*1.25; w,h=max(w,h*.75),max(h,w/.75); s=W/w; c=cv2.warpAffine(im,np.float32([[s,0,W/2-cx*s],[0,s,H/2-cy*s]]),(W,H),flags=cv2.INTER_LINEAR if s>1 else cv2.INTER_AREA,borderValue=(255,255,255)); return cv2.imencode('.jpg',c,[1,94])[1].tobytes(),lambda P:np.c_[(P[:,0]-W/2)/s+cx,(P[:,1]-H/2)/s+cy,P[:,2]]
def figures(limit=None):
    import sys,os,json,sqlite3,numpy as np; r=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,r+'/code'); from models import imread,DWPose,COCO13
    N='head r_shoulder r_elbow r_wrist l_shoulder l_elbow l_wrist r_hip r_knee r_ankle l_hip l_knee l_ankle'.split(); d=sqlite3.connect(f'file:{os.environ.get("MANGA_DB",r+"/mangaposer.db")}?mode=ro',uri=True)
    R=d.execute("select f.id,p.file,f.x0,f.y0,f.x1,f.y1,q.joints,q.facing,q.stance,coalesce(f.note,'') from figure f join page p on p.id=f.page_id join pose q on q.figure_id=f.id and q.source='ai by eye' order by p.file,f.id").fetchall()[:limit]; G=np.array([[json.loads(x[6])[n] or [np.nan]*2 for n in N] for x in R],float); return r,R,G,imread,DWPose(),COCO13
def score(z,G,H_,I):
    import numpy as np; e=np.linalg.norm(z[I][...,:2]-G[I],axis=2)/H_[I][:,None]; ok=np.where(np.isnan(e),np.nan,e<.1); return 100*np.nanmean(ok),100*((z[I][:,4,0]>z[I][:,1,0])==(G[I][:,4,0]>G[I][:,1,0])).mean()
PRICE=dict(L4=.000206,A10=.000275,L40S=.000553)      # dollars a second, from modal.com/pricing in December 2026; processor and memory add about .00006
def trial(jobs):
    """the same figures at several settings on one card: how fast, and the joints, so accuracy can be compared too"""
    import torch,time; out=[]
    m=load('cuda')
    for name,batch,flip,small in(('one at a time',1,True,False),('4 at once',4,True,False),('16 at once',16,True,False),('16, no mirror check',16,False,False),('16, no mirror check, lighter',16,False,True),('32, no mirror check, lighter',32,False,True)):
        n=len(jobs) if not flip or batch==16 else 32
        try:
            run(m,jobs[:batch],batch,flip,small); torch.cuda.synchronize(); t=time.time(); j=run(m,jobs[:n],batch,flip,small); torch.cuda.synchronize(); out.append(dict(setting=name,n=n,per=(time.time()-t)/n,joints=j,mem=torch.cuda.max_memory_allocated()/1e9))
        except torch.cuda.OutOfMemoryError: torch.cuda.empty_cache(); out.append(dict(setting=name,error='did not fit in memory'))
    return out
K_=dict(cpu=2,memory=16384,timeout=480,max_containers=1,retries=0,scaledown_window=5)
@app.function(gpu='L4',**K_)
def on_l4(jobs): return trial(jobs)
@app.function(gpu='A10',**K_)
def on_a10(jobs): return trial(jobs)
@app.function(gpu='L40S',**K_)
def on_l40s(jobs): return trial(jobs)
@app.local_entrypoint()
def speed():
    """which card and which settings give the most for the money. Three cards, at most 8 minutes each: about $0.25, never more than $0.55"""
    import json,numpy as np; r,R,G,imread,dw,C13=figures(); J=[];back=[]
    for x in R: j,f=cut(imread(x[1]),x[2:6]); J.append(j); back.append(f)
    H_=np.array([x[5]-x[3] for x in R]); C=[(n,f.spawn(J)) for n,f in(('L4',on_l4),('A10',on_a10),('L40S',on_l40s))]; out=[]; print(f"\n{'':6}{'':32}{'figures a second':>17}{'$ per 10,000':>14}{'joints in place':>17}{'memory':>9}")
    for n,c in C:
        try: O=c.get()
        except Exception as e: print(n,'did not finish:',str(e)[:80]); continue
        for o in O:
            if 'error' in o: print(f"{n:6}{o['setting']:32}{o['error']}"); continue
            k=o['n']; z=np.array([C13(f(np.array(p))) for f,p in zip(back[:k],o['joints'])]); I=np.arange(k); a=score(z,G[:k],H_[:k],I)[0]; d=o['per']*1e4*(PRICE[n]+.00006); out.append(dict(card=n,setting=o['setting'],per_figure=o['per'],dollars_10k=d,joints=a,figures=k,memory=o['mem'])); print(f"{n:6}{o['setting']:32}{1/o['per']:17.1f}{d:14.2f}{a:16.1f}%{o['mem']:7.1f} GB{'' if k==len(R) else '   (32 figures only)'}")
    json.dump(out,open(r+'/results/gpu_speed.json','w'),indent=1); full=[o for o in out if o['figures']==len(R)]
    if full: top=max(o['joints'] for o in full); b=min([o for o in full if o['joints']>=top-1],key=lambda o:o['dollars_10k']); print(f"\nBest value within 1 point of the most accurate: {b['card']}, {b['setting']}. Saved results/gpu_speed.json")
@app.local_entrypoint()
def main():
    import json,time,numpy as np,cv2; r,R,G,imread,dw,C13=figures(); print(len(R),'test figures. Reading them with DWPose here first.'); A=[];J=[];back=[];crop=[]
    for x in R: im=imread(x[1]); b=x[2:6]; A.append(C13(dw(im,b))); j,f=cut(im,b); J.append(j); back.append(f)
    print(f'Sending {sum(map(len,J))/1e6:.0f} MB to Modal. The first time it also builds the container, a few minutes.'); t=time.time(); o=gpu.remote(J); B=[C13(f(np.array(p))) for f,p in zip(back,o['joints'])]; sec=o['load']+o['read']; A,B=np.array(A),np.array(B); H_=np.array([x[5]-x[3] for x in R])
    hard=np.array([min(x[7]%360,360-x[7]%360)>60 or 'stand' not in (x[8] or '') for x in R]) if all(x[7] is not None for x in R) else np.zeros(len(R),bool); mine=np.array([x[9].startswith('truth') for x in R]); al=np.ones(len(R),bool)
    print(f"\n{'':34}joints in place      left and right correct\n{'':34}DWPose  SDPose       DWPose  SDPose")
    out={}
    for n,I in(('All',al),('Your two series',mine),('Hard: from the side or back, or not standing',hard)):
        if I.sum(): a,b=score(A,G,H_,I),score(B,G,H_,I); out[n]=dict(n=int(I.sum()),dwpose=a,sdpose=b); print(f'{n[:27]:27}{I.sum():5}  {a[0]:5.0f}% {b[0]:6.0f}%       {a[1]:5.0f}% {b[1]:6.0f}%')
    each=o['read']/len(R); print(f"\nGraphics card time {sec:.0f} s, about ${sec*.00036:.2f}. {each:.2f} s a figure, so 10,000 figures would cost about ${each*1e4*.00036:.2f}.")
    json.dump(dict(scores=out,seconds=sec,per_figure=each,ids=[x[0] for x in R],sdpose=B.round(1).tolist(),dwpose=A.round(1).tolist()),open(r+'/results/gpu_test.json','w'))
    # side by side, the figures where the two differ most
    L=[(1,2),(2,3),(4,5),(5,6),(1,4),(7,10),(1,7),(4,10),(7,8),(8,9),(10,11),(11,12)]; o_=np.argsort(-np.linalg.norm(A[...,:2]-B[...,:2],axis=2).mean(1)/H_)[:24]; rows=[]
    for i in o_:
        im=imread(R[i][1]); b=R[i][2:6]; m=.08*max(b[2]-b[0],b[3]-b[1]); x0,y0=int(max(0,b[0]-m)),int(max(0,b[1]-m)); c=im[y0:int(b[3]+m),x0:int(b[2]+m)]; s=min(230/c.shape[1],300/c.shape[0]); T=[]
        for nm,z in(('DWPose',A[i]),('SDPose',B[i])):
            q=np.full((330,240,3),255,np.uint8); k=cv2.resize(c,None,fx=s,fy=s,interpolation=cv2.INTER_AREA); q[25:25+k.shape[0],5:5+k.shape[1]]=(k*.6+102).astype(np.uint8); P=(z[:,:2]-[x0,y0])*s+[5,25]
            for u,v in L:
                if min(z[u,2],z[v,2])>.3: cv2.line(q,P[u].astype(int).tolist(),P[v].astype(int).tolist(),(12,90,234) if max(u,v) in(2,3,8,9) else (214,143,10) if max(u,v) in(5,6,11,12) else (30,30,30),4,cv2.LINE_AA)
            cv2.putText(q,nm,(6,17),0,.5,(0,0,0),1,cv2.LINE_AA); T.append(q)
        rows.append(np.hstack(T))
    cv2.imwrite(r+'/results/gpu_test.png',np.vstack([np.hstack(rows[k:k+4]) for k in range(0,len(rows)//4*4,4)])); print('Saved results/gpu_test.png (side by side) and results/gpu_test.json')
