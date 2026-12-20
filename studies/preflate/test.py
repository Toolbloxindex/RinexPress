"""One serial in-memory trial against immutable inputs. Run only on known valid station data."""
from pathlib import Path
import ctypes as C
from compression import zstd
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
import platform
import resource
import signal
import struct
import sys
import time
from engine import core

LIMIT = 1320 * 1024**2
resource.setrlimit(resource.RLIMIT_AS,(LIMIT,LIMIT))
assert not sys.flags.optimize and os.nice(0)>=10 and len(os.sched_getaffinity(0))==1
def h(b):
    return hashlib.sha256(b).digest()
def when():
    return datetime.now(timezone.utc).isoformat()
def read(p):
    return json.loads(Path(p).read_text())
for item in read('lock.json'):
    x=Path(item['Path'].split(chr(92))[-1])
    assert h(x.read_bytes()).hex()==item['Hash'].lower()
panel=read('panel.json')
assert h(Path('panel.json').read_bytes()).hex()=='824a88f1971ff7be7424140aaf52d65324c1a7aa31fefa93060e4ecb63db40fc'
roots={'west':'RinexEurope','transfer':'RinexPress','replication':'RinexNext'}
data={}
for s in roots:
    base=Path('../snap/studies')/s
    manifest=read(base/'inputs.json')
    prior={x['id']:x for x in map(json.loads,(base/'measurements.jsonl').read_text().splitlines())}
    for x in manifest:
        assert x['source_sha256']==prior[x['id']]['input_sha256']
        data[s,x['id']]=(x,prior[x['id']]['methods'])

lib=C.CDLL(str(Path('engine/bridge.so').resolve()))
P,N=C.c_void_p,C.c_size_t
lib.split_stream.argtypes=[P,N,P,N,P,N,C.POINTER(N)]
lib.join_stream.argtypes=[P,N,P,N,P,N]
lib.split_stream.restype=lib.join_stream.restype=C.c_int
OUTER=struct.Struct('<4sB3xIIII32s32s')
assert OUTER.size==88
def header_length(source):
    assert source[:3]==bytes([31,139,8])
    flags=source[3]
    assert flags&224==0
    k=10
    if flags&4:
        k+=2+int.from_bytes(source[k:k+2],'little')
    for f in (8,16):
        if flags&f:
            k=source.index(0,k)+1
    if flags&2:
        k+=2
    assert 10<=k<len(source)-8
    return k

def split(source):
    k=header_length(source)
    raw_n=int.from_bytes(source[-4:],'little')
    assert raw_n<64*1024**2
    buf=C.create_string_buffer(raw_n)
    corr=C.create_string_buffer(len(source)*3+65536)
    actual=N()
    stream=source[k:-8]
    code=lib.split_stream(stream,len(stream),buf,raw_n,corr,len(corr),C.byref(actual))
    if code:
        raise ValueError(f'preflate split failed {code}')
    return buf.raw,corr[:actual.value],source[:k],source[-8:]

def frame(source,pieces,tag,mode):
    plain,delta,header,footer=pieces
    enc=core.pack(plain,mode=mode) if tag==1 else zstd.compress(plain,level=tag)
    body=header+footer+delta+enc
    prefix=OUTER.pack(b'PF01',tag,len(source),len(plain),len(header),len(delta),h(source),b'')[:-32]
    return prefix+h(prefix+body)+body

def unpack(record):
    magic,tag,orig_n,raw_n,k,nc,orig_sha,data_sha=OUTER.unpack_from(record)
    assert magic==b'PF01' and tag in (1,9,19)
    body=record[OUTER.size:]
    assert h(record[:OUTER.size-32]+body)==data_sha
    header=body[:k]
    footer=body[k:k+8]
    delta=body[k+8:k+8+nc]
    payload=body[k+8+nc:]
    plain=core.unpack(payload) if tag==1 else zstd.decompress(payload)
    assert len(plain)==raw_n
    buf=C.create_string_buffer(orig_n-k-8)
    rc=lib.join_stream(plain,raw_n,delta,nc,buf,len(buf))
    if rc:
        raise ValueError(f'preflate join failed {rc}')
    restored=header+buf.raw+footer
    assert h(restored)==orig_sha
    return restored,plain

def timed(fn,*args):
    c,w=time.process_time(),time.perf_counter()
    out=fn(*args)
    return out,time.process_time()-c,time.perf_counter()-w

def evaluate(r,tags):
    s=r['study']
    x,prev=data[s,r['id']]
    leaf=x['url'].rsplit('/',1)[1]
    assert leaf.endswith('.crx.gz') and x['site']==r['site'] and x['source_sha256']==r['sha256']
    file=Path('../..')/roots[s]/'cache'/s/leaf
    src=file.read_bytes()
    assert h(src).hex()==x['source_sha256'] and len(src)==x['published_bytes']
    ref=gzip.decompress(src)
    assert h(ref).hex()==x['crx_sha256'] and len(ref)==x['crx_bytes']
    pieces,c,w=timed(split,src)
    plain,delta,hdr,footer=pieces
    assert plain==ref
    mode=129 if s=='west' else 127
    delivery=prev['delivery']
    rec=dict(r,source=len(src),raw=len(plain),header=len(hdr),correction=len(delta),
             corr_sha=h(delta).hex(),split_cpu=c,split_wall=w,mode=mode,
             prior=delivery['size'],prior_encode=delivery['encode']['cpu_s'],prior_decode=delivery['decode']['cpu_s'],
             writer=delivery['recipe'],best_generic=min(prev[k]['size'] for k in ['gzip9','xz6','zstd9','zstd19','brotli9']))
    for t in tags:
        recbuf,e,ew=timed(frame,src,pieces,t,mode)
        (recovered,txt),d,dw=timed(unpack,recbuf)
        assert recovered==src and txt==ref
        key='hybrid' if t==1 else f'zstd{t}'
        payload_bytes=len(recbuf)-OUTER.size-len(hdr)-8-len(delta)
        expected=prev['rxp']['size']-88 if t==1 else prev[key]['size']
        rec[key]=dict(bytes=len(recbuf),payload=payload_bytes,exact=True,
                      archive_digest=h(recbuf).hex(),historical_payload=expected,
                      encode_cpu=e+c,encode_wall=ew+w,decode_cpu=d,decode_wall=dw)
    assert len(os.listdir('/proc/self/task'))==1
    rec['peak_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rec

now=time.monotonic()
meta=dict(time=when(),lib=platform.libc_ver(),python=platform.python_version(),zstd=zstd.zstd_version,
          platform=platform.platform(),cpu=list(os.sched_getaffinity(0)),nice=os.nice(0),
          files={f:h(Path(f).read_bytes()).hex() for f in ['engine/bridge.so','engine/core.py','engine/_native.so','test.py','panel.json']})
print(json.dumps(meta),flush=True)
saved=Path('host.json')
if saved.exists():
    previous=read(saved)
    assert previous['files']==meta['files']
    since=datetime.fromisoformat(previous['time'])
else:
    saved.write_text(json.dumps(meta,indent=2))
    since=datetime.fromisoformat(meta['time'])
for run in ('fast','high'):
    file=Path(run+'.jsonl')
    done={x['site']:x for x in map(json.loads,file.read_text().splitlines())} if file.exists() else {}
    order=panel if run=='fast' else sorted(panel,key=lambda r:0 if r['label']=='primary' else 2 if r['label'].startswith('gzip-') else 1)
    for idx,r in enumerate(order):
        if r['site'] in done:
            continue
        if (datetime.now(timezone.utc)-since).total_seconds()>=5100:
            print('Measurement budget exhausted',flush=True)
            sys.exit(0)
        tags=([1,9] if idx%2 else [9,1]) if run=='fast' else [19]
        try:
            row=evaluate(r,tags)
        except Exception as exc:
            row=dict(r,error=type(exc).__name__+' '+str(exc))
            print('ERROR',r['site'],row['error'],flush=True)
        row['time']=when()
        with file.open('a') as log:
            log.write(json.dumps(row,separators=(',',':'))+'\n')
        print(run,idx+1,r['site'],round(time.monotonic()-now,2),row.get('peak_kib'),flush=True)
print('COMPLETE',when(),time.process_time(),resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

