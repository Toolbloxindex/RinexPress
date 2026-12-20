"""Rebuild historical RXP by metadata and verify by released archive hash before the simulated outage."""
from pathlib import Path
import gzip
import json
import os
import resource
import subprocess
import sys
import time
import zlib
from engine import core, archive
from recover import digest, recover, standard

assert not sys.flags.optimize and os.nice(0)>=10 and len(os.sched_getaffinity(0))==1
resource.setrlimit(resource.RLIMIT_AS,(1320*1024**2,1320*1024**2))
assert digest(Path('DR-PLAN.md').read_bytes())=='7b452c2f196eafe61a56e5b167091130036abd290de8754ab9bf34d24b6fbbce'
for name in ['core.py','archive.py','codec.c']:
    assert Path('engine',name).read_bytes()==Path('../snap/src/rinexpress',name).read_bytes()
for p in (archive.HELPER, archive.HELPER27, archive.CLASSIC, archive.PARALLEL, archive.KP20):
    assert not p.exists()
print('GNU:',subprocess.check_output(['/usr/bin/gzip','--version']).decode().splitlines()[0],
      'zlib:',zlib.ZLIB_RUNTIME_VERSION, 'gzip_sha256:',digest(Path('/usr/bin/gzip').read_bytes()),flush=True)
rows=json.loads(Path('panel.json').read_text())
controls={x['site'] for x in rows if x['study']=='replication' and x['label'].startswith('gzip-')}
assert len(controls)==18
dirs={'west':'RinexEurope','replication':'RinexNext'}
def reconstruct(obs,m,source,text,mode):
    d=m['delivery']
    recipe=d['recipe']
    if recipe=='stored':
        blob=archive._frame(archive.STORED,0,b'',source,source)
    else:
        body=core.pack(text,mode)
        assert digest(archive._frame(archive.CRX,0,b'',body,text))==m['rxp']['rxp_sha256']
        kind=next(k for k,v in archive.NAMES.items() if v==recipe)
        levels={archive.CLASSIC_GZIP:[6],archive.GO_GZIP:[0],archive.GO_GZIP27:[5],archive.ZLIB_GZIP:[1,6,9]}
        for n in levels[kind]:
            blob=archive._frame(kind,n,archive._header(source),body,source)
            if digest(blob)==d['rxp_sha256']:
                break
    assert len(blob)==d['size'] and digest(blob)==d['rxp_sha256']
    return blob

def cpu():
    usage=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+usage.ru_stime+usage.ru_utime

def check(study,x,m):
    src=(Path('../..')/dirs[study]/'cache'/study/x['url'].rsplit('/',1)[1]).read_bytes()
    text=gzip.decompress(src)
    assert digest(src)==x['source_sha256'] and digest(text)==x['crx_sha256']
    blob=reconstruct(x,m,src,text,129 if study=='west' else 127)
    d=m['delivery']
    rb=archive._parse(blob)
    row={'site':x['site'],'study':study,'id':x['id'],'writer':d['recipe'],'source':len(src),'crx':len(text),
         'archive_sha256':digest(blob),'source_sha256':digest(src),'crx_sha256':digest(text),'level':rb.level}
    t=cpu()
    try:
        # Run the standard decoder by itself so the drill can detect a wrong return.
        b=archive.decode(blob)
    except archive.ArchiveError as ex:
        row.update(native='rejected',reason=str(ex))
    else:
        row.update(native='exact' if b==src and digest(b)==x['source_sha256'] else 'wrong')
    row['native_cpu']=cpu()-t
    t=cpu()
    raw=recover(blob,d['rxp_sha256'],x['crx_sha256'],'crx')
    assert raw==text
    row.update(text='exact',text_cpu=cpu()-t)
    if d['recipe']!='stored':
        for engine in ('gnu','zlib'):
            t=cpu()
            candidate=standard(rb,raw,engine)
            row[engine+'_cpu']=cpu()-t
            row[engine+'_sha256']=digest(candidate)
            row[engine]='exact' if candidate==src and digest(candidate)==x['source_sha256'] else 'mismatch'
    return row

dest=Path('recovery.jsonl')
done={r['site'] for r in map(json.loads,dest.read_text().splitlines())} if dest.exists() else set()
start=time.monotonic()
for study in dirs:
    base=Path('../snap/studies')/study
    m={r['id']:r['methods'] for r in map(json.loads,(base/'measurements.jsonl').read_text().splitlines())}
    for x in json.loads((base/'inputs.json').read_text()):
        if study=='replication' and x['site'] not in controls: continue
        if x['site'] in done: continue
        try:
            r=check(study,x,m[x['id']])
        except Exception as e:
            r=dict(site=x['site'],study=study,id=x['id'],error=type(e).__name__+' '+str(e))
            print('ERROR',r,flush=True)
        with dest.open('a') as f:
            f.write(json.dumps(r,separators=(',',':'))+'\n')
        done.add(r['site'])
        print(len(done),x['site'],r.get('native'),r.get('gnu'),r.get('zlib'),round(time.monotonic()-start,1),flush=True)
print('COMPLETE',len(done),resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

