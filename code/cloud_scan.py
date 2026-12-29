"""Scan chapters on a rented Modal graphics card and bring the results back. The app's Cloud page runs this for you; by hand:
    uv run --no-sync --with modal modal run --detach --env manga-gpu code/cloud_scan.py::main --only "Cardcaptor" --chapters 3 --cap 1
It sends the chosen chapters (once), scans them, and saves one small file for each in cache/cloud/. The app then imports those.
The scan runs on Modal's side (see batch below). If this Mac stops, code/cloud_follow.py reconnects to it.
--cap is dollars: when the card time used reaches it, no more chapters are started. Finished chapters are never paid for twice."""
import os,sys,json,modal
MODELS={'manga_detector_m.onnx':('deepghs/manga109_yolo','v2023.12.07_m_yv11/model.onnx'),'dwpose_l_384.onnx':('yzd-v/DWPose','dw-ll_ucoco_384.onnx'),'ccip_model_feat.onnx':('deepghs/ccip_onnx','ccip-caformer-24-randaug-pruned/model_feat.onnx'),'anime_person.onnx':('deepghs/anime_person_detection','person_detect_v1.3_s/model.onnx'),'sam3d_body.onnx':('gok11/sam-3d-body-onnx','sam-3d-body-vith-body.onnx')}
SD,REV='teemosliang/SDPose-Body','5a34e0c7df4c8ea5fc8774c5f2ae4229e962238c'; VOL='manga-library'; RATE=dict(L40S=.000553,A10=.000275); CARD='L40S'; EXTRA=4*.0000131+24*.00000222; FORMAT=1
def split(src,out):
    """SAM 3D Body in two files with the same weights: 'eyes' (most of the work, in half precision, twice as fast) and 'body' (thousands of small steps).
    Two figures can then be under way at once. Bodies come out within 1 to 2 mm of the single file"""
    import onnx,numpy as np; from onnx import numpy_helper as H,helper as h
    m=onnx.load(src); g=m.graph; I={i.name:i for i in g.initializer}; P={o:n for n in g.node for o in n.output}; F='view_37'
    def back(outs,stop):
        need=set(); todo=list(outs)
        while todo:
            x=todo.pop(); n=P.get(x)
            if x in stop or n is None or id(n) in need: continue
            need.add(id(n)); todo+=[i for i in n.input if i]
        return [n for n in g.node if id(n) in need]
    def save(N,inp,outp,f): use={i for n in N for i in n.input}; M=h.make_model(h.make_graph(N,'g',inp,outp,[I[k] for k in I if k in use]),opset_imports=m.opset_import); M.ir_version=m.ir_version; onnx.save(M,out+'/'+f,save_as_external_data=True,location=f+'.data')
    shape=lambda t:h.make_tensor_value_info(F,t,[1,1280,32,24]); N=back([o.name for o in g.output],{F}); use={x for n in N for x in n.input}; save(N,[shape(1)]+[i for i in g.input if i.name in use],list(g.output),'sam3d_part2.onnx')
    N=back([F],set()); half=lambda t:H.from_array(np.clip(H.to_array(t),-65504,65504).astype(np.float16),t.name)
    for k in {i for n in N for i in n.input if i in I and I[i].data_type==1}: I[k]=half(I[k])
    for n in N:
        for a in n.attribute:
            if n.op_type=='Cast' and a.name=='to' and a.i==1: a.i=10
            if a.name=='value' and a.t.data_type==1: a.t.CopyFrom(half(a.t))
    save(N,[h.make_tensor_value_info('image',10,[1,3,512,512])],[shape(10)],'sam3d_part1.onnx'); os.remove(src)
def fetch():
    import os,shutil; from huggingface_hub import hf_hub_download as g,snapshot_download as s; os.makedirs('/m',exist_ok=True)
    for n,(r,f) in MODELS.items(): shutil.copy(g(r,f),'/m/'+n)
    split('/m/sam3d_body.onnx','/m')
    s(SD,revision=REV,allow_patterns=['*.json','*.txt','*.safetensors'])
image=modal.Image.debian_slim(python_version='3.11').pip_install('torch==2.7.1','diffusers==0.35.1','transformers==4.56.2','accelerate==1.10.1','huggingface_hub==0.35.3','numpy<2.3','pillow','opencv-python-headless>=4.10,<5','onnxruntime-gpu==1.22.0','onnx==1.18.0').run_function(fetch)
vol=modal.Volume.from_name(VOL,create_if_missing=True)
class SDPose:
    """T. S. Liang and others, 2025, MIT. A crop goes in at 576 x 768, 17 joints come out, read once as it is and once mirrored.
    768 x 1024 is what it was made for, but on 310 test figures the smaller size was as good (84% and 90% of joints right, before 85% and 89%) in half the time"""
    def __init__(s):
        import torch; from torch import nn; from huggingface_hub import snapshot_download; from diffusers import UNet2DConditionModel,AutoencoderKL; from transformers import CLIPTokenizer,CLIPTextModel; from safetensors.torch import load_file
        d=snapshot_download(SD,revision=REV,allow_patterns=['*.json','*.txt','*.safetensors'],local_files_only=True); ty=torch.float16; dev='cuda'
        with torch.no_grad():
            k=CLIPTokenizer.from_pretrained(d,subfolder='tokenizer')('',padding='do_not_pad',return_tensors='pt').input_ids; te=CLIPTextModel.from_pretrained(d,subfolder='text_encoder'); s.txt=te(k)[0].to(dev,ty); del te
            s.vae=AutoencoderKL.from_pretrained(d,subfolder='vae',torch_dtype=torch.float32).to(dev); s.vae.decoder=None; s.keep=[]
            s.un=UNet2DConditionModel.from_pretrained(d,subfolder='unet',torch_dtype=ty,class_embed_type='projection',projection_class_embeddings_input_dim=4).to(dev).eval(); s.un.up_blocks[-1].register_forward_hook(lambda m,i,o:s.keep.append(o)); s.un.conv_out=nn.Identity(); s.un.conv_norm_out=None
            s.up=nn.ConvTranspose2d(320,320,4,2,1,bias=False); s.c1=nn.Conv2d(320,320,1); s.c2=nn.Conv2d(320,17,1); h=nn.ModuleDict(dict(deconv_layers=nn.ModuleList([s.up]),conv_layers=nn.ModuleList([s.c1]),final_layer=s.c2)); h.load_state_dict(load_file(d+'/decoder/decoder.safetensors')); h.to(dev); e=torch.tensor([[1.,0.]],device=dev); s.e=torch.cat([e.sin(),e.cos()],-1).to(ty)
    def heat(s,x):
        import torch; from torch.nn import functional as F; s.keep.clear(); nm=lambda v:F.silu(F.instance_norm(v))
        with torch.autocast('cuda',torch.float16): z=s.vae.encode(x).latent_dist.mean*.18215
        s.un(z.to(torch.float16),torch.tensor(999,device='cuda'),s.txt.expand(len(x),-1,-1),class_labels=s.e.expand(len(x),-1)); return s.c2(nm(s.c1(nm(s.up(s.keep[0].float())))))
    def __call__(s,items,batch=4,W=576,H=768):
        """items: [(picture, box)] -> 17 x (x, y, how sure) on the page"""
        import torch,cv2,numpy as np; SW=[0,2,1,4,3,6,5,8,7,10,9,12,11,14,13,16,15]; out=[]
        def cut(im,b): cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; w,h=(b[2]-b[0])*1.25,(b[3]-b[1])*1.25; w,h=max(w,h*.75),max(h,w/.75); k=W/w; return cv2.warpAffine(im,np.float32([[k,0,W/2-cx*k],[0,k,H/2-cy*k]]),(W,H),flags=cv2.INTER_LINEAR if k>1 else cv2.INTER_AREA,borderValue=(255,255,255))[:,:,::-1],k,cx,cy
        with torch.no_grad():
            for i in range(0,len(items),batch):
                C=[cut(*q) for q in items[i:i+batch]]; x=torch.from_numpy(np.stack([c[0] for c in C]).copy()).cuda().permute(0,3,1,2).float()/127.5-1; h=(s.heat(x)+s.heat(x.flip(3))[:,SW].flip(3))/2; q=h.flatten(2); p,j=q.max(2); hh,hw=h.shape[2:]; X,Y=(j%hw).tolist(),(j//hw).tolist(); p=p.tolist(); h=h.cpu().numpy()
                for a,(_,k,cx,cy) in enumerate(C):
                    P=[]
                    for n in range(17): u,v=X[a][n],Y[a][n]; y0,x0=max(0,v-6),max(0,u-6); w=np.clip(h[a,n,y0:v+7,x0:u+7],0,None)**2; yy,xx=np.mgrid[y0:y0+w.shape[0],x0:x0+w.shape[1]]; t=w.sum()+1e-9; P.append([((w*xx).sum()/t*(W-1)/(hw-1)-W/2)/k+cx,((w*yy).sum()/t*(H-1)/(hh-1)-H/2)/k+cy,p[a][n]])
                    out.append(np.array(P))
        return out
class Body:
    """the two halves of SAM 3D Body on the card. eyes() and body() are called from different threads"""
    def __init__(s,M,n=2): s.M=M.SAM3D; s.e=M.session('sam3d_part1.onnx'); s.b=[M.session('sam3d_part2.onnx') for _ in range(n)]; s.need={i.name for i in s.b[0].get_inputs()}
    def eyes(s,im,b): import numpy as np; q=s.M.frame(im,b); f=s.e.run(None,{'image':q['image'].astype(np.float16)})[0]; return {'view_37':f.astype(np.float32),**{k:v for k,v in q.items() if k in s.need}}
    def body(s,i,q): k2,k3=s.b[i].run(['keypoints_2d','keypoints_3d'],q); return s.M.joints(k2[0]),s.M.dirs(k3[0])
def key(f): import hashlib; return hashlib.sha1(f.encode()).hexdigest()[:16]
S_={}
class Meter:
    """watches the card twice a second, so you can see what you are paying for"""
    def __init__(s): import subprocess,threading; s.R=[]; s.p=subprocess.Popen(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total,power.draw','--format=csv,noheader,nounits','-lms','500'],stdout=subprocess.PIPE,text=True); threading.Thread(target=s.go,daemon=True).start()
    def go(s):
        import time
        for l in s.p.stdout:
            try: s.R.append((time.time(),*[float(v) for v in l.split(',')]))
            except ValueError: pass
    def between(s,a,b): R=[r for r in s.R if a<=r[0]<=b] or [(0,0,0,1,0)]; n=len(R); return dict(busy=round(sum(r[1] for r in R)/n),idle=round(100*sum(r[1]<10 for r in R)/n),memory=round(max(r[2] for r in R)/1024,1),of=round(R[0][3]/1024),watts=round(sum(r[4] for r in R)/n))
def scan(files,again=False,sent=0,batch=8,bodies=True,joints='sdpose'):
    """one container, any number of chapters. files: paths like 'library/Series/Ch. 1.cbz' on the volume.
    Three things happen at once: finding figures on the next pages, reading joints, and fitting 3D bodies, so the card rarely waits.
    bodies=False leaves out the last one: your own computer fits the 3D bodies then.
    joints: sdpose, sdpose_l (larger pictures, twice the time) or dwpose (only the quick model that every scan starts with)"""
    import time,gzip,zipfile,hashlib,base64,threading,queue,numpy as np; from concurrent.futures import ThreadPoolExecutor
    t0=time.time(); os.environ.update(MANGA_GPU='1',MANGA_MODELS='/m',MANGA_ROOT='/v',HF_HUB_OFFLINE='1'); sys.path.insert(0,'/v/code'); import torch,cv2,onnxruntime as ort; ort.set_default_logger_severity(3); cold=not S_
    try: ort.preload_dlls()
    except Exception: pass
    if cold:
        import models as M; S_.update(meter=Meter(),M=M,det=M.FigureFinder(),dw=M.DWPose(),cc=ort.InferenceSession('/m/ccip_model_feat.onnx',providers=M.PROV),cfg=json.load(open('/v/code/final_model.json'))['has_pose'])
    if joints!='dwpose' and 'sd' not in S_: S_['sd']=SDPose()
    if bodies and 'sam' not in S_: S_['sam']=Body(S_['M'])
    M=S_['M']; g=S_['cfg']; load=time.time()-t0; done=[]
    def pose_chance(q,b,faces):      # the same check as code/final_model.py
        f=[x for x in faces if x[0]>=b[0]-10 and x[2]<=b[2]+10 and x[1]>=b[1]-10 and x[3]<=b[3]+10]; fh=max([(x[3]-x[1])/(b[3]-b[1]) for x in f],default=0); ins=[float((q[i,0]>b[0]-5)&(q[i,0]<b[2]+5)&(q[i,1]>b[1]-5)&(q[i,1]<b[3]+5)) for i in(1,4)]; v=np.array([*q[:,2],fh,*ins]); return float(1/(1+np.exp(-(((v-np.array(g['mean']))/np.array(g['sd']))@np.array(g['w'])+g['b']))))
    def look(im,b):
        x0,y0,x1,y1=max(0,int(b[0])),max(0,int(b[1])),int(b[2]),int(b[3]); c=im[y0:y1,x0:x1,::-1]; q=max(c.shape[:2]); s=np.full((q,q,3),255,np.uint8); s[(q-c.shape[0])//2:(q-c.shape[0])//2+c.shape[0],(q-c.shape[1])//2:(q-c.shape[1])//2+c.shape[1]]=c; x=(cv2.resize(s,(384,384),interpolation=cv2.INTER_AREA if q>384 else cv2.INTER_CUBIC).astype(np.float32)/255-np.array([.48145466,.4578275,.40821073],np.float32))/np.array([.26862954,.26130258,.27577711],np.float32); v=S_['cc'].run(None,{'input':x.transpose(2,0,1)[None]})[0][0]; return base64.b64encode((v/np.linalg.norm(v)).astype(np.float16).tobytes()).decode()
    os.makedirs('/v/results',exist_ok=True)
    for f in files:
        out=f'/v/results/{key(f)}.json.gz'
        if os.path.exists(out) and not again: done.append(dict(file=f,had=True)); continue
        t=time.time(); T=dict(find=0.,joints=0.,eyes=0.,body=0.); bad=[]; z=zipfile.ZipFile('/v/'+f); N=[m for m in sorted(z.namelist()) if m.lower().endswith(('.webp','.jpg','.jpeg','.png'))]; raw=[z.read(m) for m in N]; P=[None]*len(N); Q1,Q2,Q3=queue.Queue(48),queue.Queue(),queue.Queue(8)
        def finder():
            try:
                with ThreadPoolExecutor(3) as ex:
                    pics=[]; dec=lambda b:cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_COLOR); pics=[ex.submit(dec,b) for b in raw]
                    for i,(m,b) in enumerate(zip(N,raw)):
                        im=pics[i].result(); pics[i]=None
                        if im is None: P[i]=dict(name=m,bad=True); continue
                        a=time.time(); B=S_['det'](im); fc=[x for k,_,x in B if k=='face']; F=[]
                        for k,c,x in B:
                            if k=='body' and x[3]-x[1]>=80 and x[2]-x[0]>=40: q=M.COCO13(S_['dw'](im,x)); F.append(dict(b=x,c=round(c,3),dw=np.round(q,2).tolist(),p=round(pose_chance(q,x,fc),4)))
                        P[i]=dict(name=m,sha=hashlib.sha256(b).hexdigest(),w=im.shape[1],h=im.shape[0],panels=[x for k,_,x in B if k=='frame'],figs=F); W=[q for q in F if q['p']>=g['cutoff']]
                        for q in W: q['v']=look(im,q['b'])
                        T['find']+=time.time()-a
                        for q in W: bodies and Q2.put((im,q)); Q1.put((im,q))
            except BaseException as e: bad.append(e)
            finally: Q1.put(None); Q2.put(None)
        def eyes():
            try:
                while (x:=Q2.get()): a=time.time(); Q3.put((x[1],S_['sam'].eyes(x[0],x[1]['b']))); T['eyes']+=time.time()-a
            except BaseException as e: bad.append(e)
            finally: [Q3.put(None) for _ in S_['sam'].b]
        def body(i):
            try:
                while (x:=Q3.get()): a=time.time(); j,D=S_['sam'].body(i,x[1]); x[0]['k']=np.round(j,1).tolist(); x[0]['d']=np.round(D,3).tolist(); T['body']+=(time.time()-a)/len(S_['sam'].b)
            except BaseException as e:
                bad.append(e)
                while Q3.get(): pass
        H=[threading.Thread(target=finder)]+([threading.Thread(target=eyes)]+[threading.Thread(target=body,args=(i,)) for i in range(len(S_['sam'].b))] if bodies else []); [h.start() for h in H]; more=True
        while more:
            W=[]
            while len(W)<batch:
                x=Q1.get()
                if x is None: more=False; break
                W.append(x)
            if W and not bad and joints!='dwpose':
                a=time.time()
                for (_,q),s in zip(W,S_['sd']([(im,q['b']) for im,q in W],batch,*((768,1024) if joints=='sdpose_l' else (576,768)))): q['sd']=np.round(M.COCO13(s),2).tolist()
                T['joints']+=time.time()-a
        [h.join() for h in H]
        if bad: raise bad[0]
        nf=sum('v' in q for p in P for q in p.get('figs',[])); s=time.time()-t; o=dict(format=FORMAT,file=f,models='final 2026-12'+dict(sdpose=' + SDPose 576',sdpose_l=' + SDPose 768',dwpose='')[joints],joints=joints,fit=2,bodies=bodies,provider='Modal',card=CARD,steps={k:round(T[k]+(T['eyes'] if k=='body' else 0),1) for k in('find','joints','body')},pages=P,seconds=round(s,1)); gzip.open(out+'.part','wt').write(json.dumps(o,separators=(',',':'))); os.replace(out+'.part',out); vol.commit(); done.append(dict(file=f,pages=len(P),poses=nf,seconds=round(s,1),**{k:round(v,1) for k,v in T.items()},**S_['meter'].between(t,t+s))); print(json.dumps(done[-1]),flush=True)
    return dict(load=round(load,1) if cold else 0,wait=round(t0-sent,1) if sent else 0,at=t0,total=round(time.time()-t0,1),chapters=done)
app=modal.App('manga-scan',image=image)
@app.function(gpu=CARD,cpu=4,memory=24576,volumes={'/v':vol},timeout=86400,max_containers=1,retries=0,scaledown_window=20,restrict_modal_access=True)
def batch(job,files,cap,redo,sent=0,bodies=True,joints='sdpose'):
    """a whole scan, run on Modal's side: it goes on when your Mac sleeps, crashes or loses its connection, and stops by itself at the limit.
    How far it is goes into /jobs/<job>.json. If Modal moves it to another machine, it starts again after the last finished chapter"""
    import time,traceback; p=f'/v/jobs/{job}.json'; os.makedirs('/v/jobs',exist_ok=True); rate=RATE[CARD]+EXTRA; t0=time.time(); redo=set(redo)
    try: J=json.load(open(p))
    except (OSError,ValueError): J=dict(done=[],bad=[],spent=20*rate,starts=0,card=CARD,wait=round(t0-sent,1) if sent else 0)
    if J.get('end'): return J['end']
    if J['starts']: J['spent']+=min(1800,max(0,t0-J['t']))*rate      # the part that was lost still cost money
    base=J['spent']; J['starts']+=1
    def keep(**k):
        J.update(k,t=time.time(),spent=base+(time.time()-t0)*rate); open(p+'.part','w').write(json.dumps(J)); os.replace(p+'.part',p); vol.commit()
    keep(now=''); had={c['file'] for c in J['done']}|set(J['bad']); row=0
    if J['starts']>6: keep(end='failed'); return 'failed'
    for f in files:
        if f in had: continue
        if J['spent']>=cap: keep(end='cap'); return 'cap'
        try: o=scan([f],f in redo,bodies=bodies,joints=joints); J['done'].append(o['chapters'][0]); J['load']=J.get('load',0)+o['load']; row=0
        except Exception: traceback.print_exc(); J['bad'].append(f); row+=1
        keep(now=f)
        if row>=3: keep(end='failed'); return 'failed'      # not one bad chapter, but something broken: stop paying
    keep(end='done'); return 'done'
@app.function(gpu=CARD,cpu=4,memory=24576,volumes={'/v':vol},timeout=3600,max_containers=1,retries=0,scaledown_window=2,restrict_modal_access=True)
def bodies(cap):
    """fits the 3D bodies of already scanned chapters again, with the newer camera. Everything else in the results stays as it was. Safe to stop and repeat"""
    import time,glob,gzip,io,queue,threading,zipfile,numpy as np; from concurrent.futures import ThreadPoolExecutor
    t0=time.time(); os.environ.update(MANGA_GPU='1',MANGA_MODELS='/m',MANGA_ROOT='/v'); sys.path.insert(0,'/v/code'); import torch,cv2,onnxruntime as ort; ort.set_default_logger_severity(3)
    try: ort.preload_dlls()
    except Exception: pass
    import models as M; sam=Body(M); n=c=0; rate=RATE[CARD]+EXTRA; end='done'; pool=ThreadPoolExecutor(4)
    for p in sorted(glob.glob('/v/results/*.json.gz')):
        o=json.load(gzip.open(p,'rt'))
        if o.get('fit',1)>=2: continue
        if (time.time()-t0+20)*rate>=cap: end='cap'; break
        z=zipfile.ZipFile(io.BytesIO(open('/v/'+o['file'],'rb').read())); B=queue.Queue(8); bad=[]; W=[(q,[f for f in q.get('figs',[]) if f.get('d')]) for q in o['pages']]
        W=[(f,pool.submit(lambda b:cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_COLOR),z.read(q['name']))) for q,f in W if f]
        def eyes():
            try:
                for f,im in W:
                    im=im.result()
                    for q in f: B.put((q,sam.eyes(im,q['b'])))
            except BaseException as e: bad.append(e)
            finally: [B.put(None) for _ in sam.b]
        def body(i):
            try:
                while (x:=B.get()): j,D=sam.body(i,x[1]); x[0]['k']=np.round(j,1).tolist(); x[0]['d']=np.round(D,3).tolist()
            except BaseException as e:
                bad.append(e)
                while B.get(): pass
        H=[threading.Thread(target=eyes)]+[threading.Thread(target=body,args=(i,)) for i in range(len(sam.b))]; [h.start() for h in H]; [h.join() for h in H]
        if bad: print('skipped',o['file'],repr(bad[0]),flush=True); continue
        o.update(fit=2,refit=True); gzip.open(p+'.part','wt').write(json.dumps(o,separators=(',',':'))); os.replace(p+'.part',p); vol.commit(); c+=1; n+=sum(len(f) for f,_ in W); print(json.dumps(dict(file=o['file'],n=n,spent=round((time.time()-t0)*rate,3))),flush=True)
    return dict(end=end,chapters=c,poses=n,seconds=round(time.time()-t0),spent=round((time.time()-t0+20)*rate,3))
@app.local_entrypoint()
def refit(cap:float=.5):
    """modal run code/cloud_scan.py::refit      then start MangaPoser: it brings the new bodies in"""
    r=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,r+'/code'); import cloud_follow as F,glob
    with vol.batch_upload(force=True) as b: [b.put_file(f'{r}/code/{x}','/code/'+x) for x in('models.py','final_model.json')]
    print(bodies.remote(cap)); L=[json.load(__import__('gzip').open(p,'rt'))['file'] for p in glob.glob(F.DIR+'/*.json.gz')]; [F.bring(vol,f) for f in L]; print('brought back',len(L))
@app.local_entrypoint()
def main(only='',chapters:int=0,cap:float=1.,files='',again:bool=False,joints:bool=False,model:str='sdpose'):
    """files: a text file with one path a line (the app writes it). Prints one JSON line for every step, which the app reads"""
    import glob,time; r=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); say=lambda **k:print('@'+json.dumps(k),flush=True)
    L=[x.strip() for x in open(files)] if files else sorted(os.path.relpath(p,r) for p in glob.glob(r+'/library/*/*.cbz') if only.lower() in p.lower()); L=[x for x in L if x and os.path.exists(f'{r}/{x}')]; L=L[:chapters] if chapters else L
    if not L: say(error='No chapters to scan.'); return
    sys.path.insert(0,r+'/code'); from cloud_send import send; import cloud_follow as F; os.makedirs(F.DIR,exist_ok=True)
    for x in(F.JOB,F.STOP): os.path.exists(x) and os.remove(x)
    new=send(vol,L,r,lambda **k:say(total=len(L),**k))
    with vol.batch_upload(force=True) as b: [b.put_file(f'{r}/code/{x}','/code/'+x) for x in('models.py','final_model.json')]
    say(step='start',card=CARD); n=0
    try: there=set() if again else {os.path.basename(e.path) for e in vol.listdir('/results')}
    except Exception: there=set()
    for f in [x for x in L if x not in new and key(x)+'.json.gz' in there]: F.bring(vol,f); n+=1; say(step='chapter',file=f,n=n,total=len(L),spent=0)      # scanned before: just bring it back, no card needed
    left=[x for x in L if x in new or key(x)+'.json.gz' not in there]
    if not left: say(step='done',n=n,spent=0); return
    if os.path.exists(F.STOP): os.remove(F.STOP); say(step='stopped',n=n,left=len(left),spent=0); return
    say(step='start'); job=dict(id=time.strftime('%Y%m%d-%H%M%S'),files=left,pre=n,total=len(L),cap=cap,got=[],rate=RATE[CARD]+EXTRA,at=time.time()); call=batch.spawn(job['id'],left,cap,left if again else [x for x in left if x in new],time.time(),not joints,model); job['call']=call.object_id; F.save(job)
    F.follow(vol,call,job,say)
