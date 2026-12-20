"""Verify the recovery adapter with historical hashes without saving a source or archive."""
from pathlib import Path
import gzip
import json
import os
import resource
import sys
import zlib
from engine import archive, core
from recover import recover,digest

assert not sys.flags.optimize and os.nice(0)>=10 and len(os.sched_getaffinity(0))==1
resource.setrlimit(resource.RLIMIT_AS,(1320*1024**2,1320*1024**2))
def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('Expected rejection')

def example(row):
    name={'west':'RinexEurope','replication':'RinexNext'}[row['study']]
    base=Path('../snap/studies')/row['study']
    x=next(y for y in json.loads((base/'inputs.json').read_text()) if y['site']==row['site'])
    original=(Path('../..')/name/'cache'/row['study']/x['url'].rsplit('/',1)[1]).read_bytes()
    plain=gzip.decompress(original)
    kind=next(n for n,v in archive.NAMES.items() if v==row['writer'])
    if kind==0:
        blob=archive._frame(0,0,b'',original,original)
    else:
        body=core.pack(plain,129 if row['study']=='west' else 127)
        blob=archive._frame(kind,row['level'],archive._header(original),body,original)
    a=row['archive_sha256']
    target=row['source_sha256']
    wrong='0'*64
    assert recover(blob,a,row['crx_sha256'],'crx')==plain
    rejected(lambda:recover(blob,wrong,target,'native'))
    rejected(lambda:recover(blob,a,wrong,'gnu'))
    if row['native']=='exact':
        assert recover(blob,a,target,'native')==original
    else:
        rejected(lambda:recover(blob,a,target,'native'))
    for op in ('gnu','zlib'):
        if row.get(op)=='exact':
            assert recover(blob,a,target,op)==original
        else:
            rejected(lambda:recover(blob,a,target,op))
    print(row['site'],row['writer'],'PASS',flush=True)
rows=list(map(json.loads,Path('recovery.jsonl').read_text().splitlines()))
for recipe in sorted(set(r['writer'] for r in rows)):
    example(min((x for x in rows if x['writer']==recipe),key=lambda x:x['source']))
print('COMPLETE trusted digest and wrong target tests')

