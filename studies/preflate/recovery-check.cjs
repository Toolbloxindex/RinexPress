'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
const entries=f=>fs.readFileSync(f+'.jsonl','utf8').trim().split(/\r?\n/).map(x=>JSON.parse(x));
const rows=entries('recovery');
const read=f=>JSON.parse(fs.readFileSync(f+'.json','utf8'));
const observations={};
for(const study of ['west','replication']){
  const base='../snap/studies/'+study+'/', m=entries(base+'measurements');
  for(const obs of read(base+'inputs')){
    const d=m.find(r=>r.id===obs.id).methods.delivery;
    observations[obs.site]={obs,d,study};
  }
}
const expected=[...read('../snap/studies/west/inputs').map(r=>r.site),...read('panel').filter(r=>r.study==='replication'&&r.label.startsWith('gzip-')).map(r=>r.site)];
assert.equal(expected.length,162);assert.equal(new Set(expected).size,162);
assert.deepEqual(rows.map(x=>x.site).sort(),expected.sort());
for(const x of rows){
 assert(!x.error,JSON.stringify(x));
 const {obs,d,study}=observations[x.site];
 assert.equal(x.study,study);assert.equal(x.id,obs.id);assert.equal(x.source,obs.published_bytes);assert.equal(x.crx,obs.crx_bytes);
 assert.equal(x.source_sha256,obs.source_sha256);assert.equal(x.crx_sha256,obs.crx_sha256);
 assert.equal(x.archive_sha256,d.rxp_sha256);assert.equal(x.writer,d.recipe);
 assert.equal(x.text,'exact');
 assert(['exact','rejected'].includes(x.native));
 if(x.native==='rejected')assert(x.reason);
 if(x.writer!=='stored')for(const k of ['gnu','zlib']){
  assert.match(x[k+'_sha256'],/^[0-9a-f]{64}$/);
  assert.equal(x[k],x[k+'_sha256']===obs.source_sha256?'exact':'mismatch');
 }
}
const sum=(a,f)=>a.reduce((s,x)=>s+f(x),0);
for(const [k,a] of Object.entries({all:rows,west:rows.filter(r=>r.study==='west'),...Object.groupBy(rows,x=>x.writer)})){
  const s={n:a.length,source:sum(a,x=>x.source),text:sum(a,x=>x.crx)};
  for(const key of ['native','text','gnu','zlib']){
    s[key+'Count']=sum(a,x=>+(x[key]==='exact'));
    s[key+'Bytes']=sum(a,x=>x[key]==='exact'?(key==='text'?x.crx:x.source):0);
    s[key+'CPU']=+sum(a,x=>x[key+'_cpu']||0).toFixed(4);
  }
  s.directOrGnu=sum(a,x=>+(x.native==='exact'||x.gnu==='exact'));
  s.directOrGnuBytes=sum(a,x=>(x.native==='exact'||x.gnu==='exact')?x.source:0);
  console.log(k,JSON.stringify(s));
}
console.log('PASS 162 released archive digests and recovered CRX payloads. Every substitute matched the independent .gz hash or counted as a mismatch.');

