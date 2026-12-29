"""Sends chapters to your own Modal storage, a few at a time, and skips the ones already there. No graphics card is used.
The app's "Send library to the cloud" runs this; by hand:  uv run --no-sync --with modal python code/cloud_send.py files.txt
Stopping is safe: everything sent so far stays, and the next run carries on from there."""
import os,sys,json,time
VOL='manga-library'
def there(vol,dirs):
    """path -> size of what is already on Modal"""
    H={}
    for d in sorted(dirs):
        try: H.update({e.path.lstrip('/'):e.size for e in vol.listdir('/'+d)})
        except Exception: pass
    return H
def send(vol,L,root,say,lot=120e6):
    """uploads what is missing. Returns the set of chapters that were sent"""
    have=there(vol,{os.path.dirname(x) for x in L}); size={x:os.path.getsize(f'{root}/{x}') for x in L}; new=[x for x in L if have.get(x)!=size[x]]; tot=sum(size[x] for x in new); done=0; t0=time.time(); keep={x:size[x] for x in L if have.get(x)==size[x]}; say(step='send',sent=0,send=len(new),mb=0,mbs=round(tot/1e6),stored=keep)
    i=0
    while i<len(new):
        B=[]; b=0
        while i<len(new) and (not B or b+size[new[i]]<=lot): B.append(new[i]); b+=size[new[i]]; i+=1
        for k in range(4):
            try:
                with vol.batch_upload(force=True) as u: [u.put_file(f'{root}/{x}','/'+x) for x in B]
                break
            except Exception as e:
                if k==3: raise
                time.sleep(5*3**k)      # the connection dropped: wait a little and send this lot again
        done+=b; s=time.time()-t0; say(step='send',sent=i,send=len(new),mb=round(done/1e6),mbs=round(tot/1e6),speed=round(done/1e6/max(s,.1),2),stored={x:size[x] for x in B})
    return set(new)
if __name__=='__main__':
    import modal; r=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); L=[x.strip() for x in open(sys.argv[1]) if x.strip() and os.path.exists(f'{r}/{x.strip()}')]; say=lambda **k:print('@'+json.dumps(k),flush=True); say(step='send',total=len(L)); send(modal.Volume.from_name(VOL,create_if_missing=True,environment_name=os.environ.get('MODAL_ENVIRONMENT') or None),L,r,say); say(step='sent',n=len(L))
