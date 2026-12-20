"""Second implementation of PF01 envelope creation and verification. Reuses the same 3 codec libraries."""
from pathlib import Path
import ctypes
from compression import zstd
from hashlib import sha256
import gzip
import json
import os
import resource
import sys
import time
from engine import core
assert not sys.flags.optimize and os.nice(0)>=10 and len(os.sched_getaffinity(0))==1
resource.setrlimit(resource.RLIMIT_AS,(1320*1024**2,1320*1024**2))
def blob_hash(b):
    return sha256(b).digest()
def entries(path):
    return {row['site']:row for row in map(json.loads,Path(path+'.jsonl').read_text().splitlines())}
def valid_digest(archive):
    return blob_hash(archive[:56]+archive[88:])==archive[56:88]
def u32(b):
    return int.from_bytes(b,'little')
def encode_integer(n):
    return n.to_bytes(4,'little')
ffi=ctypes.CDLL('./engine/bridge.so')
ptr,ln=ctypes.c_void_p,ctypes.c_size_t
ffi.split_stream.argtypes=[ptr,ln,ptr,ln,ptr,ln,ctypes.POINTER(ln)]
ffi.join_stream.argtypes=[ptr,ln,ptr,ln,ptr,ln]
ffi.join_stream.restype=ffi.split_stream.restype=ctypes.c_int

def independent_decode(b):
    assert b[:4]==b'PF01' and b[5:8]==bytes(3) and valid_digest(b)
    size,n,head,corr=(u32(b[i:i+4]) for i in [8,12,16,20])
    assert size>head+8 and n<64000000 and 10<=head<=65535 and 96+head+corr<len(b)
    payload=b[96+head+corr:]
    raw=core.unpack(payload) if b[4]==1 else zstd.decompress(payload)
    assert len(raw)==n
    diff=b[96+head:96+head+corr]
    compressed=ctypes.create_string_buffer(size-head-8)
    assert ffi.join_stream(raw,n,diff,corr,compressed,len(compressed))==0
    original=b[88:88+head]+compressed.raw+b[88+head:96+head]
    assert blob_hash(original)==b[24:56]
    return original,raw

def check(rec,high):
    directory={'west':'RinexEurope','transfer':'RinexPress','replication':'RinexNext'}[rec['study']]
    base=Path('../snap/studies')/rec['study']
    item=next(y for y in json.loads((base/'inputs.json').read_text()) if y['site']==rec['site'])
    source=(Path('../..')/directory/'cache'/rec['study']/item['url'].rsplit('/',1)[1]).read_bytes()
    plain=gzip.decompress(source)
    assert sha256(source).hexdigest()==rec['sha256']==item['source_sha256']
    assert sha256(plain).hexdigest()==item['crx_sha256']
    # Trust no reported boundary without a successful split of that exact raw stream.
    head=rec['header']
    stream=source[head:-8]
    cap=ctypes.create_string_buffer(len(plain))
    side=ctypes.create_string_buffer(rec['correction']+1024)
    num=ln()
    assert ffi.split_stream(stream,len(stream),cap,len(cap),side,len(side),ctypes.byref(num))==0
    assert plain==cap.raw and num.value==rec['correction']
    corr=side[:num.value]
    assert sha256(corr).hexdigest()==rec['corr_sha']==high['corr_sha']
    for code,method in ((9,rec['zstd9']),(19,high['zstd19']),(1,rec['hybrid'])):
        data=zstd.compress(plain,level=code) if code!=1 else core.pack(plain,rec['mode'])
        assert len(data)==method['payload']
        prefix=b'PF01'+bytes([code,0,0,0])+b''.join(encode_integer(n) for n in (len(source),len(plain),head,len(corr)))+blob_hash(source)
        following=source[:head]+source[-8:]+corr+data
        envelope=prefix+blob_hash(prefix+following)+following
        assert len(envelope)==method['bytes']
        assert sha256(envelope).hexdigest()==method['archive_digest']
        assert independent_decode(envelope)==(source,plain)
        # Index a header byte, the saved footer, a correction byte and the last backend byte.
        for off in (88,88+head,96+head,len(envelope)-1):
            damaged=bytearray(envelope)
            damaged[off]^=1
            assert not valid_digest(damaged)
    return len(source)

p=json.loads(Path('panel.json').read_text())
assert len(p)==109
if '--all' not in sys.argv:
    p=[next(x for x in p if x['label']==k) for k in ('primary','transfer-BKG-daily','gzip-classic-32k',
                  'gzip-zlib','gzip-go-1.26.12','gzip-go-1.27.5')]+[x for x in p if x['site'] in ('JOUR','SPAB')]
    assert len(p)==8
f,g=entries('fast'),entries('high')
z=0
for x in p:
    z+=check(f[x['site']],g[x['site']])
    print('MATCH',x['site'],round(time.process_time(),2),flush=True)
print('COMPLETE',len(p),'inputs',z,'gzip bytes',len(p)*3,'archives',len(p)*12,'mutations rejected',
      resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'peak KiB')

