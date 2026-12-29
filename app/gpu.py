"""Does this computer's own graphics chip help? Every model is run on the processor and on the graphics chip, each in a process of its own,
with the same figure. The chip is only used for a model when it is clearly faster and gives the same answer. The result is kept in cache/gpu.json"""
import os,sys,json,time,subprocess; HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.environ.get('MANGA_ROOT') or os.path.dirname(HERE); sys.path[:0]=[HERE,ROOT+'/code']
OUT=ROOT+'/cache/gpu.json'; NOW=ROOT+'/cache/gpu_now.json'; M=[('manga_detector_m.onnx','Finding figures'),('anime_person.onnx','Finding figures on covers'),('dwpose_l_384.onnx','Marking joints'),('ccip_model_feat.onnx','Telling characters apart'),('sam3d_body.onnx','Fitting 3D bodies')]
def ways():
    import onnxruntime as o; A=o.get_available_providers()
    if 'CUDAExecutionProvider' in A: return [['CUDAExecutionProvider',{}]]
    if 'CoreMLExecutionProvider' in A: c=ROOT+'/cache/coreml'; os.makedirs(c,exist_ok=True); return [['CoreMLExecutionProvider',dict(ModelFormat='MLProgram',MLComputeUnits=u,ModelCacheDirectory=c)] for u in('CPUAndGPU','ALL')]
    return []
def sample():
    from core import main; c=main(); r=c.execute("select p.file,f.x0,f.y0,f.x1,f.y1 from figure f join page p on p.id=f.page_id join pose s on s.figure_id=f.id and s.source='sam3d_body' where f.y1-f.y0>300 order by f.pose_chance desc limit 1").fetchone(); c.close(); return r and [r[0],[float(v) for v in r[1:]]]
def child(f,way,ref,box):
    """one model, one way: how long it takes once warm, how much memory, and what it answers"""
    os.environ['MANGA_WAY']=way; import numpy as np,models as K,resource; im=K.imread(ref)
    if f=='manga_detector_m.onnx': s=K.MangaDetector(); run=lambda:[[b[0],*b[2]] for b in s(im)]
    elif f=='anime_person.onnx': s=K.FigureFinder(); run=lambda:[[b[0],*b[2]] for b in s.people(im)]
    elif f=='dwpose_l_384.onnx': s=K.DWPose(); run=lambda:s(im,box)[:,:2].tolist()
    elif f=='ccip_model_feat.onnx':
        import cv2; x0,y0,x1,y1=[max(0,int(v)) for v in box]; c=(cv2.resize(im[y0:y1,x0:x1,::-1],(384,384)).astype(np.float32)/255-.45)/.27; s=K.session(f); run=lambda:s.run(None,{'input':c.transpose(2,0,1)[None].astype(np.float32)})[0][0].tolist()
    else: s=K.SAM3D(); run=lambda:s(im,box)[1].tolist()
    a=run(); T=[]
    for _ in range(4): t=time.time(); a=run(); T.append(time.time()-t)
    m=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1e9 if sys.platform=='darwin' else 1e6); print('@'+json.dumps(dict(t=sorted(T)[1],mem=round(m,1),a=a)),flush=True)
def same(f,a,b,box):
    import numpy as np
    if f in('manga_detector_m.onnx','anime_person.onnx'):
        from models import iou; return len(a)==len(b) and all(max([iou(x[1:],[y[1:]])[0] for y in b if y[0]==x[0]] or [0])>.85 for x in a)
    a,b=np.array(a),np.array(b)
    if not np.isfinite(b).all() or a.shape!=b.shape: return False
    if f=='dwpose_l_384.onnx': return bool(np.median(np.linalg.norm(a-b,axis=1))/(box[3]-box[1])<.01)
    if f=='ccip_model_feat.onnx': return bool(a@b/np.linalg.norm(a)/np.linalg.norm(b)>.995)
    return bool(np.degrees(np.arccos(np.clip((a*b).sum(1),-1,1))).mean()<2)
def one(f,way,s,limit):
    try: r=subprocess.run([sys.executable,os.path.abspath(__file__),'one',f,json.dumps(way),*map(json.dumps,s)],capture_output=True,text=True,timeout=limit); l=next((x for x in r.stdout.splitlines() if x.startswith('@')),None); return json.loads(l[1:]) if l else None
    except subprocess.TimeoutExpired: return None
def test():
    say=lambda **k:json.dump(k,open(NOW,'w')); W=ways(); s=sample(); R={}
    if not W or not s: json.dump(dict(at=time.strftime('%Y-%m-%d'),models={},none=not W),open(OUT,'w')); return
    try: ram=os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')/1e9
    except (ValueError,OSError): ram=8
    L=[m for m in M if os.path.exists(f'{ROOT}/models/{m[0]}')]
    for i,(f,n) in enumerate(L):
        say(n=i,total=len(L),what=n); c=one(f,['CPUExecutionProvider',{}],s,600); b=None; why='could not run on the graphics chip'
        for w in W:
            g=one(f,w,s,900)
            if not g or not c: continue
            if not same(f,c['a'],g['a'],s[1]): why='gave a different answer'; continue
            if g['mem']>ram*.6: why='needs too much memory'; continue
            if not b or g['t']<b[0]: b=(g['t'],w)
        use=bool(b and b[0]<c['t']/1.2); R[f]=dict(name=n,cpu=c and round(c['t'],3),gpu=b and round(b[0],3),use=use,way=b[1] if use else None,why='' if use else 'was not faster' if b else why)
    json.dump(dict(at=time.strftime('%Y-%m-%d'),models=R),open(OUT+'.part','w')); os.replace(OUT+'.part',OUT)
if __name__=='__main__':
    if sys.argv[1:2]==['one']: child(sys.argv[2],sys.argv[3],json.loads(sys.argv[4]),json.loads(sys.argv[5]))
    else:
        try: test()
        finally:
            if os.path.exists(NOW): os.remove(NOW)
