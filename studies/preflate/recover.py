"""Recovery check for the RXP1 snapshot. Use only on trusted, independently hashed test archives."""
from pathlib import Path
import argparse
import hashlib
import re
import struct
import subprocess
import zlib
from engine import archive

def digest(value):
    return hashlib.sha256(value).hexdigest()

def verified(data, expected):
    if digest(data) != expected.lower():
        raise ValueError('Digest did not match the independent manifest')
    return data

def standard(record, payload, program):
    if not record.header:
        raise ValueError('No gzip header in this record')
    if program=='gnu':
        out=subprocess.run(['/usr/bin/gzip','-n','-6','-c'],input=payload,capture_output=True,timeout=120,
                           check=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'}).stdout
        if not out.startswith(bytes.fromhex('1f8b080000000000')) or len(out)<18:
            raise ValueError('Unexpected gzip -n header')
        return record.header+out[10:]
    if program=='zlib':
        z=zlib.compressobj(6,zlib.DEFLATED,-15)
        return record.header+z.compress(payload)+z.flush()+struct.pack('<II',zlib.crc32(payload),len(payload))
    raise ValueError('Unsupported reconstruction method')

def recover(blob, archive_sha256, target_sha256, operation):
    verified(blob,archive_sha256)
    if operation=='crx':
        return verified(archive.decode(blob,payload_only=True),target_sha256)
    if operation=='native':
        return verified(archive.decode(blob),target_sha256)
    record=archive._parse(blob)
    if record.digest.hex()!=target_sha256.lower():
        raise ValueError('Requested target is not the archived source digest')
    payload=archive.decode(blob,payload_only=True)
    candidate=standard(record,payload,operation)
    if len(candidate)!=record.size:
        raise ValueError('Recompressed length differs from archived source')
    return verified(candidate,target_sha256)

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Verify both stored and recovered bytes. Never overwrite an existing file.')
    p.add_argument('method',choices=('crx','native','gnu','zlib'))
    p.add_argument('archive',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--archive-sha256',required=True)
    p.add_argument('--target-sha256',required=True)
    a=p.parse_args()
    for value in (a.archive_sha256,a.target_sha256):
        if not re.fullmatch('[a-fA-F0-9]{64}',value):
            p.error('Provide independent SHA-256 digests in hexadecimal')
    if a.archive.stat().st_size>archive.MAX_ARCHIVE:
        p.error('Input exceeds RXP file limit')
    try:
        data=recover(a.archive.read_bytes(),a.archive_sha256,a.target_sha256,a.method)
        with a.output.open('xb') as f:
            f.write(data)
        print(digest(data),a.output)
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        p.exit(2,str(exc)+'\n')

