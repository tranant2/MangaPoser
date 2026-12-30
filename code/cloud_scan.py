"""Scan chapters on a rented Modal graphics card and bring the results back. The app's Cloud page runs this for you; by hand:
    uv run --no-sync --with modal modal run --detach --env manga-gpu code/cloud_scan.py::main --only "Cardcaptor" --chapters 3 --cap 1
It sends the chosen chapters (once), scans them, and saves one small file for each in cache/cloud/. The app then imports those.
The scan runs on Modal's side (see batch below). If this Mac stops, code/cloud_follow.py reconnects to it.
--cap is dollars: when the card time used reaches it, no more chapters are started. Finished chapters are never paid for twice."""
import os,sys,json,modal; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import scan_core as S; from scan_core import key,Body
VOL='manga-library'; RATE=dict(L40S=.000553,A10=.000275,L4=.000206); CARD=os.environ.get('MANGA_CARD') or 'L40S';      # the app may choose another card. Inside the container that name comes with the call
EXTRA=4*.0000131+24*.00000222
image=modal.Image.debian_slim(python_version='3.11').pip_install('torch==2.7.1','diffusers==0.35.1','transformers==4.56.2','accelerate==1.10.1','huggingface_hub==0.35.3','numpy<2.3','pillow','opencv-python-headless>=4.10,<5','onnxruntime-gpu==1.22.0','onnx==1.18.0').add_local_python_source('scan_core',copy=True).run_function(S.fetch)
vol=modal.Volume.from_name(VOL,create_if_missing=True)
app=modal.App('manga-scan',image=image)
@app.function(gpu=CARD,cpu=4,memory=24576,volumes={'/v':vol},timeout=86400,max_containers=1,retries=0,scaledown_window=20,restrict_modal_access=True)
def batch(job,files,cap,redo,sent=0,bodies=True,joints='sdpose',card='L40S'):
    """a whole scan on Modal's side, see run in scan_core.py. If Modal moves it to another machine, it starts again after the last finished chapter"""
    S.setup(card=card,rate=RATE[card]+EXTRA,small=card!='L40S',commit=vol.commit); return S.run(job,files,cap,redo,sent,bodies,joints)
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
    if os.path.exists(F.JOB) and json.load(open(F.JOB)).get('volume'): say(error='Storage of the last Runpod scan is still there. Delete it first: code/runpod_scan.py clean'); return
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
    say(step='start'); job=dict(id=time.strftime('%Y%m%d-%H%M%S')+F.SLOT,model=model,files=left,pre=n,total=len(L),cap=cap,got=[],card=CARD,rate=RATE[CARD]+EXTRA,at=time.time()); call=batch.spawn(job['id'],left,cap,left if again else [x for x in left if x in new],time.time(),not joints,model,CARD); job['call']=call.object_id; F.save(job)
    F.follow(vol,call,job,say)
