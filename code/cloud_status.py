"""What your Modal account holds and has used this month, as one JSON line. Reads only, costs nothing. The app runs this about once a minute while you look at it. By hand:
    uv run --no-sync --with modal python code/cloud_status.py"""
import json,os,sys; from concurrent.futures import ThreadPoolExecutor
VOL,ENV='manga-library',os.environ.get('MODAL_ENVIRONMENT') or 'manga-gpu'
def money():
    import modal; b=modal.Workspace.from_context().billing.summary(); a={k:float(v) for k,v in b.adjustments.items()}; return dict(used=round(float(b.metered_cost),4),credit=round(-a.get('Credits',0),4),pay=round(float(b.billed_cost),4),until=b.end.strftime('%Y-%m-%d'))
def spend(days):
    """what was used in each hour, in UTC. Modal answers for a week at a time, and a month back"""
    import modal,datetime as d; b=modal.Workspace.from_context().billing; e=d.datetime.now(d.timezone.utc).replace(minute=0,second=0,microsecond=0)+d.timedelta(hours=1); H={}
    while days>0:
        n=min(7,days); s=e-d.timedelta(days=n)
        try: R=list(b.report(start=s,end=e,resolution='h'))
        except Exception:
            if not H: raise
            break
        for x in R: k=x.interval_start.strftime('%Y-%m-%dT%H'); H[k]=H.get(k,0)+float(x.cost)
        e=s; days-=n
    return sorted((k,round(v,5)) for k,v in H.items())
def storage():
    import modal; D={}
    try:
        for e in modal.Volume.from_name(VOL,environment_name=ENV).listdir('/',recursive=True):
            if e.type.name!='FILE': continue
            x=D.setdefault(e.path.strip('/').split('/')[0],[0,0]); x[0]+=1; x[1]+=e.size
    except modal.exception.NotFoundError: pass
    return dict(manga=D.get('library',[0,0]),results=D.get('results',[0,0]),bytes=sum(x[1] for x in D.values()))
def running():
    import subprocess; r=subprocess.run([sys.executable,'-m','modal','app','list','--json','--env',ENV],capture_output=True,text=True,timeout=60); return sum(int(x.get('tasks') or 0) for x in json.loads(r.stdout))
if __name__=='__main__':
    o={}; days=int(os.environ.get('MANGA_SPEND') or 0)
    with ThreadPoolExecutor(4) as ex:
        for k,f in [(k,ex.submit(f)) for k,f in(('money',money),('storage',storage),('running',running),*([('spend',lambda:spend(days))] if days else []))]:
            try: o[k]=f.result()
            except Exception as e: o[k]=None; print(k,type(e).__name__,str(e)[:200],file=sys.stderr)
    print('@'+json.dumps(o))
