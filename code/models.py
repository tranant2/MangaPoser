"""Manga-aware models, all ONNX, all on the processor (no graphics card). Used by test_models.py."""
import os,json,numpy as np,cv2,onnxruntime as ort,zipfile
ROOT=os.environ.get('MANGA_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__))); MD=os.environ.get('MANGA_MODELS') or os.path.join(ROOT,'models'); PROV=([('CUDAExecutionProvider',{'arena_extend_strategy':'kSameAsRequested','cudnn_conv_use_max_workspace':'0'}) if os.environ.get('MANGA_GPU_SMALL') else 'CUDAExecutionProvider'] if os.environ.get('MANGA_GPU') else [])+['CPUExecutionProvider']      # the cloud scan turns the graphics card on
def provs(f):
    """where a model runs: the processor, unless the test in app/gpu.py found that this computer's graphics chip is faster and just as right"""
    if os.environ.get('MANGA_GPU'): return PROV
    try:
        w=json.loads(os.environ['MANGA_WAY']) if os.environ.get('MANGA_WAY') else json.load(open(ROOT+'/cache/gpu.json'))['models'].get(f,{}).get('way')
        if w and w[0]!='CPUExecutionProvider' and w[0] in ort.get_available_providers(): return [(w[0],w[1]),'CPUExecutionProvider']
    except Exception: pass
    return ['CPUExecutionProvider']
def open_(f,o,**k):
    try: return ort.InferenceSession(os.path.join(MD,f),o,providers=provs(f),**k)
    except Exception:
        if os.environ.get('MANGA_GPU') or os.environ.get('MANGA_WAY'): raise
        return ort.InferenceSession(os.path.join(MD,f),o,providers=['CPUExecutionProvider'],**k)
def calm(o):
    """MANGA_THREADS is set for quiet scanning: fewer cores, and they sleep instead of spinning while they wait"""
    n=int(os.environ.get('MANGA_THREADS') or 0); o.log_severity_level=3; o.intra_op_num_threads=n or os.cpu_count() or 4
    if n: o.add_session_config_entry('session.intra_op.allow_spinning','0'); o.add_session_config_entry('session.inter_op.allow_spinning','0')
def session(f):
    o=ort.SessionOptions(); calm(o); return open_(f,o)
def imread(ref):
    """path, or 'chapter.cbz::page.webp' (read straight from the zip). Paths are relative to the project folder."""
    p,_,m=ref.partition('::'); p=os.path.join(ROOT,p); b=zipfile.ZipFile(p).read(m) if m else open(p,'rb').read(); return cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_COLOR)
def iou(a,B):
    a,B=np.asarray(a,float),np.asarray(B,float).reshape(-1,4); w=np.clip(np.minimum(a[2],B[:,2])-np.maximum(a[0],B[:,0]),0,None)*np.clip(np.minimum(a[3],B[:,3])-np.maximum(a[1],B[:,1]),0,None)
    return w/((a[2]-a[0])*(a[3]-a[1])+(B[:,2]-B[:,0])*(B[:,3]-B[:,1])-w+1e-9)
class MangaDetector:
    NAMES=['body','face','frame','text']
    def __init__(s,f='manga_detector_m.onnx',size=640): s.s=session(f); s.size=size
    def __call__(s,im,thr=.35):
        h,w=im.shape[:2]; r=s.size/max(h,w); H,W=[int(np.ceil(x*r/32)*32) for x in(h,w)]; c=np.full((H,W,3),114,np.uint8); q=cv2.resize(im,(round(w*r),round(h*r)),interpolation=cv2.INTER_AREA if r<1 else cv2.INTER_LINEAR); c[:q.shape[0],:q.shape[1]]=q
        o=s.s.run(None,{'images':(c[:,:,::-1].transpose(2,0,1)[None]/255.).astype(np.float32)})[0][0].T; k=o[:,4:].argmax(1); p=o[:,4:].max(1); m=p>thr; o,k,p=o[m],k[m],p[m]; b=np.c_[o[:,:2]-o[:,2:4]/2,o[:,:2]+o[:,2:4]/2]/r; b[:,0::2]=b[:,0::2].clip(0,w); b[:,1::2]=b[:,1::2].clip(0,h); out=[]
        for c_ in range(4):
            i=[j for j in np.argsort(-p) if k[j]==c_]; keep=[]
            while i: j=i.pop(0); keep.append(j); i=[x for x,v in zip(i,iou(b[j],b[i])) if v<.7] if i else []
            out+=[(s.NAMES[c_],float(p[j]),[round(float(v),1) for v in b[j]]) for j in keep]
        return out
class FigureFinder(MangaDetector):
    """looks at the page twice, the second time sharper, then asks a finder made for illustrations, which sees covers and full-page pictures.
    Each later look only adds figures the earlier ones missed"""
    def __init__(s,**k): super().__init__(**k); s.p=session('anime_person.onnx') if os.path.exists(os.path.join(MD,'anime_person.onnx')) and os.environ.get('MANGA_COVERS')!='0' else None
    def people(s,im,thr=.35,size=640):
        """deepghs/anime_person_detection v1.3_s, MIT"""
        h,w=im.shape[:2]; r=size/max(h,w); H,W=[int(np.ceil(x*r/32)*32) for x in(h,w)]; c=np.full((H,W,3),255,np.uint8); q=cv2.resize(im,(round(w*r),round(h*r)),interpolation=cv2.INTER_AREA if r<1 else cv2.INTER_LINEAR); c[:q.shape[0],:q.shape[1]]=q[:H,:W]; o=s.p.run(None,{'images':(c[:,:,::-1].transpose(2,0,1)[None]/255.).astype(np.float32)})[0][0].T; m=o[:,4]>thr; o=o[m]; b=np.c_[o[:,:2]-o[:,2:4]/2,o[:,:2]+o[:,2:4]/2]/r; b[:,0::2]=b[:,0::2].clip(0,w); b[:,1::2]=b[:,1::2].clip(0,h); K=[]
        for j in np.argsort(-o[:,4]):
            if not K or iou(b[j],[k[2] for k in K]).max()<.6: K.append(('body',float(o[j,4]),[round(float(v),1) for v in b[j]]))
        return K
    def __call__(s,im,thr=.35):
        A=super().__call__(im,thr); z=s.size; s.size=960
        try: B=super().__call__(im,.45)
        finally: s.size=z
        if s.p is not None: B=B+s.people(im)
        K=np.array([b for k,_,b in A if k=='body']).reshape(-1,4); add=[]
        for k,c,b in B:
            if k!='body': continue
            if len(K):
                b_=np.array(b); w=np.clip(np.minimum(b_[2],K[:,2])-np.maximum(b_[0],K[:,0]),0,None)*np.clip(np.minimum(b_[3],K[:,3])-np.maximum(b_[1],K[:,1]),0,None); a=(b[2]-b[0])*(b[3]-b[1]); e=(K[:,2]-K[:,0])*(K[:,3]-K[:,1])
                if iou(b,K).max()>=.4 or (w/e).max()>.8 or ((w/a).max()>.85 and c<.6): continue      # the same figure again, or only a part of one
            add.append((k,c,b)); K=np.vstack([K,b])
        return A+add
class DWPose:
    """RTMPose-large trained with whole-body distillation; first 17 of 133 points are the body"""
    def __init__(s): s.s=session('dwpose_l_384.onnx')
    def __call__(s,im,b):
        cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; w,h=(b[2]-b[0])*1.25,(b[3]-b[1])*1.25; w,h=max(w,h*.75),max(h,w/.75); M=np.float32([[288/w,0,144-cx*288/w],[0,384/h,192-cy*384/h]])
        c=cv2.warpAffine(im,M,(288,384),flags=cv2.INTER_LINEAR,borderValue=(255,255,255))[:,:,::-1].astype(np.float32); c=(c-[123.675,116.28,103.53])/[58.395,57.12,57.375]
        x,y=s.s.run(None,{'input':c.transpose(2,0,1)[None].astype(np.float32)}); x,y=x[0,:17],y[0,:17]; return np.c_[(x.argmax(1)/2)*w/288+cx-w/2,(y.argmax(1)/2)*h/384+cy-h/2,np.minimum(x.max(1),y.max(1))]
class CCIP:
    """turns a character crop into 768 numbers; small difference = probably the same character"""
    def __init__(s): s.f=session('ccip_model_feat.onnx'); s.m=session('ccip_model_metrics.onnx'); s.thr=json.load(open(MD+'/ccip_metrics.json'))['threshold']
    def feat(s,im,b):
        c=im[int(b[1]):int(b[3]),int(b[0]):int(b[2])][:,:,::-1]; c=cv2.resize(c,(384,384),interpolation=cv2.INTER_LINEAR)/255.; c=(c-[.48145466,.4578275,.40821073])/[.26862954,.26130258,.27577711]; return s.f.run(None,{'input':c.transpose(2,0,1)[None].astype(np.float32)})[0][0]
    def diff(s,F): return s.m.run(None,{'input':np.asarray(F,np.float32)})[0]
COCO13=lambda q:np.vstack([q[:5].mean(0),q[[6,8,10,5,7,9,12,14,16,11,13,15]]])   # -> head, right arm, left arm, right leg, left leg
class SAM3D:
    """SAM 3D Body (Meta, CVPR 2026; ViT-H, ONNX by gok11, SAM License): one crop -> full 3D body. Returns 13 joints on the page and 11 part directions in 3D (x right, y down, z toward the reader)."""
    def __init__(s):
        o=ort.SessionOptions(); calm(o); o.enable_cpu_mem_arena=False; o.enable_mem_pattern=False; s.s=open_('sam3d_body.onnx',o,disabled_optimizers=['ConstantFolding'])   # keeps the weights half-size: 4 GB of memory is enough
    @staticmethod
    def frame(im,b):
        """what the model gets: the figure in a 512 square (it looks at the middle 3:4 of it), and a camera that points at the figure.
        Meta points it at the middle of the page, which is right for photos. Every manga panel has a camera of its own: tested on 310 figures from 48 series"""
        H,W=im.shape[:2]; cx,cy=(b[0]+b[2])/2,(b[1]+b[3])/2; z=max((b[2]-b[0])/.75,b[3]-b[1])*1.1; k=512/z; A=np.float32([[k,0,256-k*cx],[0,k,256-k*cy]]); f=float(np.hypot(W,H)); F=lambda a:np.asarray(a,np.float32)
        c=cv2.warpAffine(im,A,(512,512),flags=cv2.INTER_AREA if k<1 else cv2.INTER_LINEAR)[:,:,::-1].astype(np.float32)/255.
        return dict(image=c.transpose(2,0,1)[None],bbox_center=F([[cx,cy]]),bbox_scale=F([[z,z]]),affine=A[None],image_size=F([[W,H]]),camera=F([[f,0,cx],[0,f,cy],[0,0,1]]))
    def run(s,im,b): k2,k3=s.s.run(['keypoints_2d','keypoints_3d'],s.frame(im,b)); return k2[0],k3[0]
    @staticmethod
    def joints(k): return np.vstack([k[:5].mean(0),k[[6,8,41,5,7,62,10,12,14,9,11,13]]])
    @staticmethod
    def dirs(k3):
        p=SAM3D.joints(k3)*[1,-1,-1]; u=lambda v:v/max(np.linalg.norm(v),1e-9); n=(p[1]+p[4])/2; T=u(n-(p[7]+p[10])/2); L=u(p[4]-p[1]); C=u(np.cross(L,T)); d=[T,C,u(p[0]-n)]+[u(p[b]-p[a]) for a,b in((1,2),(4,5),(2,3),(5,6),(7,8),(10,11),(8,9),(11,12))]; return np.array(d)*[1,-1,1]
    def __call__(s,im,b): k2,k3=s.run(im,b); return s.joints(k2),s.dirs(k3)
