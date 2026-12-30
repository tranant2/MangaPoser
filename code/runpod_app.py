"""What runs on Runpod: one worker that scans chapters with scan_core.py. It costs nothing while there is no work.
Put it there once, and again after changing it, a models.py or scan_core.py:
    uv run --no-sync --with "runpod>=2.5" rp flash deploy code/runpod_app.py --python-version 3.12
code/runpod_scan.py starts scans, code/runpod_bench.py compares cards."""
import os,sys,runpod
app=runpod.App('manga-scan'); HERE=os.path.dirname(os.path.abspath(__file__)); M='/tmp/m'
def ready(rate,provider='Runpod'):
    """the card, and the models on this worker's own disk. Returns scan_core, set up"""
    import time,subprocess; t=time.time(); os.environ.setdefault('HF_HOME','/tmp/hf'); HERE in sys.path or sys.path.insert(0,HERE); import scan_core as S
    n,g=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout.strip().splitlines()[0].rsplit(',',1); gb=float(g)/1024
    S.setup(code=HERE,models=M,provider=provider,card=n.replace('NVIDIA','').replace('GeForce','').replace('Generation','').strip(),rate=rate,small=gb<30,cores=min(8,S.cores()))
    if not os.path.exists(M+'/ready'): S.fetch(); open(M+'/ready','w').close()
    S.setup(ahead=time.time()-t); return S,gb
def work(mode,args):
    """mode scan: chapters from the volume, see run in scan_core.py. mode bench: pages come along in args and the results go back, no volume needed"""
    import time,json,gzip,base64,shutil
    if mode=='hello':
        import torch,onnxruntime as o; o.preload_dlls(); return dict(card=torch.cuda.get_device_name(),torch=torch.__version__,ort=o.get_available_providers(),cpus=os.cpu_count(),volume=os.path.isdir('/runpod-volume'))
    t=time.time(); S,gb=ready(args['rate']); fetched=time.time()-t
    if mode=='scan':
        S.setup(root='/runpod-volume'); return S.run(args['job'],args['files'],args['cap'],args['redo'],args.get('sent',0),args.get('bodies',True),args.get('joints','sdpose'),args.get('part',0),args.get('last',True))
    r='/tmp/bench'; shutil.rmtree(r,ignore_errors=True); os.makedirs(r+'/library'); f='library/bench.cbz'; open(f'{r}/{f}','wb').write(base64.b64decode(args['cbz'])); S.setup(root=r); out={}
    for j in args['joints']:
        try: o=S.scan([f],True,joints=j); out[j]=dict(load=o['load'],**o['chapters'][0],result=base64.b64encode(open(f'{r}/results/{S.key(f)}.json.gz','rb').read()).decode())
        except Exception as e: out[j]=dict(error=f'{type(e).__name__}: {e}'[:600])
    return dict(card=S.C['card'],gb=round(gb,1),cores=S.C['cores'],host=os.cpu_count(),limit=S.cores(),fetched=round(fetched,1),total=round(time.time()-t,1),runs=out)
K=dict(workers=(0,1),idle_timeout=5,container_disk_gb=40,min_cuda_version='12.8',execution_timeout_ms=3600000,
    dependencies=['diffusers==0.35.1','transformers==4.56.2','accelerate==1.10.1','huggingface_hub==0.35.3','numpy<2.3','pillow','opencv-python-headless>=4.10,<5','onnxruntime-gpu==1.22.0','onnx==1.18.0'])
def worker(attr,name,gpu,**k):
    def f(mode:str,args:dict): return work(mode,args)
    f.__name__=f.__qualname__=attr; globals()[attr]=app.queue(name=name,gpu=gpu,**K,**k)(f)
G=runpod.GpuGroup
if os.environ.get('MANGA_BENCH'):      # one worker for each card, only for runpod_bench.py. It narrows each to the exact card
    for n,g in (('l40s',G.ADA_48_PRO),('rtx-5090',G.ADA_32_PRO),('rtx-4090',G.ADA_24),('l4',G.AMPERE_24),('rtx-a4500',G.AMPERE_16)): worker('bench_'+n.replace('-','_'),'bench-'+n,g,env=dict(MANGA_BENCH='1'))
else: worker('scan','manga-scan',G.ADA_48_PRO)
