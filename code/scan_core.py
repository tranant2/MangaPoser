"""The scan itself: finding figures, joints and 3D bodies on a rented card. It knows nothing about who rents the card out.
code/cloud_scan.py runs it on Modal, code/runpod_app.py on Runpod. Each calls setup() first."""
import os,sys,json
C=dict(root='/v',code='/v/code',models='/m',provider='Modal',card='L40S',rate=0.,commit=lambda:None,small=False,cores=0,ahead=0.)
def setup(**k):
    """root: where library/, results/ and jobs/ are. rate: dollars a second. commit: makes what was written last. small: a card with less than 30 GB.
    cores: how many processor cores to use, 0 for all. ahead: seconds already paid for before run() starts, such as fetching the models"""
    C.update(k)
def cores():
    """processor cores this container may really use. It can often see many more"""
    n=os.cpu_count() or 4; r=lambda f:open('/sys/fs/cgroup/'+f).read().split()
    for f in(lambda:r('cpu.max'),lambda:r('cpu/cpu.cfs_quota_us')+r('cpu/cpu.cfs_period_us')):
        try:
            q,p=f()
            if q not in('max','-1'): return max(1,min(n,int(q)//int(p)))
        except (OSError,ValueError): pass
    return n
def calm():
    """settings for a model on the card. With a core limit: few threads, and they sleep while they wait. Threads for every core that can be seen fight over the few we have"""
    import onnxruntime as ort; o=ort.SessionOptions(); o.log_severity_level=3
    if C['cores']: o.intra_op_num_threads=C['cores']; o.add_session_config_entry('session.intra_op.allow_spinning','0')
    return o
MODELS={'manga_detector_m.onnx':('deepghs/manga109_yolo','v2023.12.07_m_yv11/model.onnx'),'dwpose_l_384.onnx':('yzd-v/DWPose','dw-ll_ucoco_384.onnx'),'ccip_model_feat.onnx':('deepghs/ccip_onnx','ccip-caformer-24-randaug-pruned/model_feat.onnx'),'anime_person.onnx':('deepghs/anime_person_detection','person_detect_v1.3_s/model.onnx'),'sam3d_body.onnx':('gok11/sam-3d-body-onnx','sam-3d-body-vith-body.onnx')}
SD,REV='teemosliang/SDPose-Body','5a34e0c7df4c8ea5fc8774c5f2ae4229e962238c'; FORMAT=1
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
    import os,shutil; from huggingface_hub import hf_hub_download as g,snapshot_download as s; m=C['models']; os.makedirs(m,exist_ok=True)
    for n,(r,f) in MODELS.items(): shutil.copy(g(r,f),m+'/'+n)
    split(m+'/sam3d_body.onnx',m)
    s(SD,revision=REV,allow_patterns=['*.json','*.txt','*.safetensors'])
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
    t0=time.time(); os.environ.update(MANGA_GPU='1',MANGA_MODELS=C['models'],MANGA_ROOT=C['root'],HF_HUB_OFFLINE='1',**(dict(MANGA_GPU_SMALL='1') if C['small'] else {}),**(dict(MANGA_THREADS=str(C['cores'])) if C['cores'] else {})); V=C['root']; sys.path.insert(0,C['code']); import torch,cv2,onnxruntime as ort; ort.set_default_logger_severity(3); cold=not S_
    try: ort.preload_dlls()
    except Exception: pass
    if cold:
        if C['cores']: cv2.setNumThreads(C['cores']); torch.set_num_threads(C['cores'])
        import models as M; S_.update(meter=Meter(),M=M,det=M.FigureFinder(),dw=M.DWPose(),cc=ort.InferenceSession(C['models']+'/ccip_model_feat.onnx',calm(),providers=M.PROV),cfg=json.load(open(C['code']+'/final_model.json'))['has_pose'])
    if joints!='dwpose' and 'sd' not in S_: S_['sd']=SDPose()
    if bodies and 'sam' not in S_: S_['sam']=Body(S_['M'],1 if C['small'] else 2)
    M=S_['M']; g=S_['cfg']; load=time.time()-t0; done=[]; batch=min(batch,4) if C['small'] else batch
    def pose_chance(q,b,faces):      # the same check as code/final_model.py
        f=[x for x in faces if x[0]>=b[0]-10 and x[2]<=b[2]+10 and x[1]>=b[1]-10 and x[3]<=b[3]+10]; fh=max([(x[3]-x[1])/(b[3]-b[1]) for x in f],default=0); ins=[float((q[i,0]>b[0]-5)&(q[i,0]<b[2]+5)&(q[i,1]>b[1]-5)&(q[i,1]<b[3]+5)) for i in(1,4)]; v=np.array([*q[:,2],fh,*ins]); return float(1/(1+np.exp(-(((v-np.array(g['mean']))/np.array(g['sd']))@np.array(g['w'])+g['b']))))
    def look(im,b):
        x0,y0,x1,y1=max(0,int(b[0])),max(0,int(b[1])),int(b[2]),int(b[3]); c=im[y0:y1,x0:x1,::-1]; q=max(c.shape[:2]); s=np.full((q,q,3),255,np.uint8); s[(q-c.shape[0])//2:(q-c.shape[0])//2+c.shape[0],(q-c.shape[1])//2:(q-c.shape[1])//2+c.shape[1]]=c; x=(cv2.resize(s,(384,384),interpolation=cv2.INTER_AREA if q>384 else cv2.INTER_CUBIC).astype(np.float32)/255-np.array([.48145466,.4578275,.40821073],np.float32))/np.array([.26862954,.26130258,.27577711],np.float32); v=S_['cc'].run(None,{'input':x.transpose(2,0,1)[None]})[0][0]; return base64.b64encode((v/np.linalg.norm(v)).astype(np.float16).tobytes()).decode()
    os.makedirs(V+'/results',exist_ok=True)
    for f in files:
        out=f'{V}/results/{key(f)}.json.gz'
        if os.path.exists(out) and not again: done.append(dict(file=f,had=True)); continue
        t=time.time(); T=dict(find=0.,joints=0.,eyes=0.,body=0.); bad=[]; z=zipfile.ZipFile(V+'/'+f); N=[m for m in sorted(z.namelist()) if m.lower().endswith(('.webp','.jpg','.jpeg','.png'))]; raw=[z.read(m) for m in N]; P=[None]*len(N); Q1,Q2,Q3=queue.Queue(48),queue.Queue(),queue.Queue(8)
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
        nf=sum('v' in q for p in P for q in p.get('figs',[])); s=time.time()-t; o=dict(format=FORMAT,file=f,models='final 2026-12'+dict(sdpose=' + SDPose 576',sdpose_l=' + SDPose 768',dwpose='')[joints],joints=joints,fit=2,bodies=bodies,provider=C['provider'],card=C['card'],steps={k:round(T[k]+(T['eyes'] if k=='body' else 0),1) for k in('find','joints','body')},pages=P,seconds=round(s,1)); gzip.open(out+'.part','wt').write(json.dumps(o,separators=(',',':'))); os.replace(out+'.part',out); C['commit'](); done.append(dict(file=f,pages=len(P),poses=nf,seconds=round(s,1),**{k:round(v,1) for k,v in T.items()},**S_['meter'].between(t,t+s))); print(json.dumps(done[-1]),flush=True)
    return dict(load=round(load,1) if cold else 0,wait=round(t0-sent,1) if sent else 0,at=t0,total=round(time.time()-t0,1),chapters=done)
def run(job,files,cap,redo,sent=0,bodies=True,joints='sdpose',part=0,last=True):
    """a whole scan, run on the provider's side: it goes on when your Mac sleeps, crashes or loses its connection, and stops by itself at the limit.
    How far it is goes into /jobs/<job>.json. If the provider moves it to another machine, it starts again after the last finished chapter.
    A very large scan comes in parts, one after another: they share this file and the limit, and only the last one ends the scan"""
    import time,traceback; V=C['root']; p=f'{V}/jobs/{job}.json'; os.makedirs(V+'/jobs',exist_ok=True); rate=C['rate']; t0=time.time(); redo=set(redo)
    try: J=json.load(open(p))
    except (OSError,ValueError): J=dict(done=[],bad=[],spent=20*rate,starts=0,card=C['card'],wait=round(t0-sent,1) if sent else 0)
    if J.get('end'): return J['end']
    if J.get('part',0)!=part: J.update(part=part,starts=0)
    J['spent']+=C['ahead']*rate; C['ahead']=0.
    if J['starts']: J['spent']+=min(1800,max(0,t0-J['t']))*rate      # the part that was lost still cost money
    base=J['spent']; J['starts']+=1
    def keep(**k):
        J.update(k,t=time.time(),spent=base+(time.time()-t0)*rate); open(p+'.part','w').write(json.dumps(J)); os.replace(p+'.part',p); C['commit']()
    keep(now=''); had={c['file'] for c in J['done']}|set(J['bad']); row=0
    if J['starts']>6: keep(end='failed'); return 'failed'
    for f in files:
        if f in had: continue
        if J['spent']>=cap: keep(end='cap'); return 'cap'
        try: o=scan([f],f in redo,bodies=bodies,joints=joints); J['done'].append(o['chapters'][0]); J['load']=J.get('load',0)+o['load']; row=0
        except Exception: traceback.print_exc(); J['bad'].append(f); row+=1
        keep(now=f)
        if row>=3: keep(end='failed'); return 'failed'      # not one bad chapter, but something broken: stop paying
    if last: keep(end='done')
    return 'done'
