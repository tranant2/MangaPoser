"""Talks to Runpod from this computer: cards and stock, the temporary storage, and jobs. Used by runpod_scan.py, runpod_bench.py and the app.
The keys stay in Runpod's own file (~/.runpod/config.toml), see runpod_setup.py. They are never printed."""
import os,json,time,urllib.request as R,urllib.error as E,urllib.parse as U
API='https://api.runpod.io/v2'; RUN='https://api.runpod.ai/v2'; APP='manga-scan'
S3=('EU-CZ-1','EU-RO-1','EUR-IS-1','EUR-NO-1','US-KS-2','US-MO-1','US-MO-2','US-NE-1','US-WA-1')      # data centers with storage that can be reached from outside, December 2026
CARDS={'L40S':('ADA_48_PRO',('NVIDIA L40S','NVIDIA RTX 6000 Ada Generation','NVIDIA L40')),'RTX 5090':('ADA_32_PRO',('NVIDIA GeForce RTX 5090',)),'RTX 4090':('ADA_24',('NVIDIA GeForce RTX 4090',)),'L4':('AMPERE_24',('NVIDIA L4',)),'RTX A4500':('AMPERE_16',('NVIDIA RTX A4500',))}
class AuthError(Exception): pass
class Gone(FileNotFoundError): pass
def keys():
    """(api key, S3 access key, S3 secret), None where there is none"""
    import tomllib
    try: c=tomllib.load(open(os.path.expanduser('~/.runpod/config.toml'),'rb')).get(os.environ.get('RUNPOD_PROFILE') or 'default',{})
    except (OSError,ValueError): c={}
    return os.environ.get('RUNPOD_API_KEY') or c.get('api_key'),c.get('s3_access_key'),c.get('s3_secret_key')
def ask(method,url,body=None,t=60):
    k=keys()[0]
    if not k: raise AuthError('Runpod is not connected on this computer yet.')
    q=R.Request(url,None if body is None else json.dumps(body).encode(),{'Authorization':'Bearer '+k,'Content-Type':'application/json','User-Agent':'python-client/1.0'},method=method)
    try:
        with R.urlopen(q,timeout=t) as r: b=r.read(); return json.loads(b) if b.strip() else None
    except E.HTTPError as e:
        m=e.read().decode('utf8','replace')[:400]
        if e.code in(401,403): raise AuthError(f'Runpod refused the key ({e.code}).') from None
        if e.code==404: raise Gone(url.split('?')[0]) from None
        raise OSError(f'Runpod answered {e.code}: {m}') from None
def stock():
    """card -> dict(hour, memory, ids, pool, where={data center: how much stock}). Only places where our storage works"""
    G={g['id']:g for g in ask('GET',API+'/catalog/gpus?include=AVAILABILITY&product=SERVERLESS')['gpus']}; O={}
    for n,(pool,ids) in CARDS.items():
        w={}
        for i in ids:
            for d in G.get(i,{}).get('dataCenters') or []:
                if d['id'] in S3 and d['availability']!='NONE': w[d['id']]=max(w.get(d['id'],''),d['availability'],key=('','LOW','MEDIUM','HIGH').index)
        g=next((G[i] for i in ids if i in G),None)
        if g: O[n]=dict(hour=g['price'].get('serverless'),memory=g['memory'],pool=pool,ids=ids,other=sorted(i for i,x in G.items() if x.get('pool')==pool and i not in ids),where=w)
    return O
def endpoint():
    """the id of the worker that rp flash deploy made"""
    L=[e for e in ask('GET',API+'/serverless?limit=100')['endpoints'] if APP in e['name'] and 'bench' not in e['name'] and not e['name'].startswith('dev-')]
    if not L: raise Gone('The scanner is not on Runpod yet.')
    return L[0]['id']
def aim(ep,card,s,dc=None,volume=None,secs=3600):
    """which card, where, with which storage, and never more than one worker"""
    b=dict(gpu=dict(pools=[s['pool']],excludedTypes=s['other'],count=1),dataCenterIds=[dc] if dc else [],mounts=dict(network=[dict(volumeId=volume)] if volume else []),workers=dict(min=0,max=1,idleTimeout=5),timeout=int(secs*1000)); ask('PATCH',f'{API}/serverless/{ep}',b); e=ask('GET',f'{API}/serverless/{ep}')
    if e['workers']['max']!=1 or e['workers']['min']!=0 or [m['volumeId'] for m in (e['mounts'].get('network') or [])]!=([volume] if volume else []): raise OSError('Runpod did not take the settings of the scanner.')
def submit(ep,mode,args,secs,ttl=3*86400): return ask('POST',f'{RUN}/{ep}/run',dict(input=dict(mode=mode,args=args),policy=dict(executionTimeout=int(secs*1000),ttl=int(min(ttl+secs,7*86400)*1000))),t=300)['id']
def state(ep,j):
    """the job as Runpod tells it, or None when Runpod has forgotten it"""
    try: return ask('GET',f'{RUN}/{ep}/status/{j}')
    except Gone: return None
OVER=('COMPLETED','FAILED','CANCELLED','TIMED_OUT')
def cancel(ep,j):
    try: ask('POST',f'{RUN}/{ep}/cancel/{j}')
    except Gone: pass
def make(name,dc,gb=10): return ask('POST',API+'/network-volumes',dict(name=name,size=gb,dataCenter=dc,type='STANDARD'))['id']
def find(name): return next((v['id'] for v in ask('GET',API+'/network-volumes?limit=100')['networkVolumes'] if v['name']==name),None)
def drop(v):
    """deletes one storage volume, and looks whether it is really gone"""
    try: ask('DELETE',f'{API}/network-volumes/{v}')
    except Gone: return True
    try: ask('GET',f'{API}/network-volumes/{v}'); return False
    except Gone: return True
class Entry:
    def __init__(s,path,size,mtime): s.path,s.size,s.mtime=path,size,mtime
class Vol:
    """the storage, with the few calls that cloud_send.py and cloud_follow.py use on a Modal volume"""
    def __init__(s,v,dc):
        import boto3; from botocore.config import Config; _,a,b=keys()
        if not(a and b): raise AuthError('The S3 key for Runpod storage is missing.')
        s.v=v; s.c=boto3.client('s3',region_name=dc,endpoint_url=f'https://s3api-{dc.lower()}.runpod.io/',aws_access_key_id=a,aws_secret_access_key=b,config=Config(s3=dict(addressing_style='path'),request_checksum_calculation='when_required',response_checksum_validation='when_required',retries=dict(mode='standard',total_max_attempts=5),connect_timeout=30,read_timeout=300,max_pool_connections=16))
    def listdir(s,d):
        p=d.strip('/')+'/'; O=[]; k={}
        while True:
            r=s.c.list_objects_v2(Bucket=s.v,Prefix=p,**k); O+=[Entry(x['Key'],x['Size'],x['LastModified'].timestamp()) for x in r.get('Contents',[]) if '/' not in x['Key'][len(p):] and x['Key']!=p]
            if not r.get('IsTruncated'): return O
            k=dict(ContinuationToken=r['NextContinuationToken'])
    def read_file(s,p):
        try: yield s.c.get_object(Bucket=s.v,Key=p.lstrip('/'))['Body'].read()
        except s.c.exceptions.ClientError as e:
            if e.response['ResponseMetadata'].get('HTTPStatusCode')==404: raise Gone(p) from None
            raise
    def remove(s,p): s.c.delete_object(Bucket=s.v,Key=p.lstrip('/'))
    def batch_upload(s,force=True): return _Up(s)
class _Up:
    def __init__(s,v): s.v=v; s.L=[]
    def __enter__(s): return s
    def put_file(s,a,b): s.L.append((a,b.lstrip('/')))
    def __exit__(s,t,*_):
        if t: return
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(6) as ex: list(ex.map(lambda x:s.v.c.upload_file(x[0],s.v.v,x[1]),s.L))
