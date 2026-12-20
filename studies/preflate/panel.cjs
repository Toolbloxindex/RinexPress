'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const h=b=>crypto.createHash('sha256').update(b).digest('hex');
const rows=[];
for(const s of ['replication','west','transfer']){
  const dir='../snap/studies/'+s+'/';
  const m=fs.readFileSync(dir+'measurements.jsonl','utf8').trim().split(/\r?\n/).map(x=>JSON.parse(x));
  for (const x of JSON.parse(fs.readFileSync(dir+'inputs.json'))){
    const y=m.find(z=>z.id===x.id);assert.equal(x.source_sha256,y.input_sha256);
    const d=y.methods.delivery;
    const label=d.recipe!=='stored'?d.recipe:s==='replication'?'primary':s==='west'?'west-stored':s+'-'+x.cohort;
    let r={study:s,id:x.id,site:x.site,cohort:x.cohort,date:x.group,sha256:x.source_sha256,label};
    r.rank=h('preflate-v1/'+r.sha256);
    rows.push(r);
  }
}
let target={'primary':68,'west-stored':5,'transfer-BKG-daily':4,'transfer-BKG-1Hz':2,'transfer-NSGI-daily':4,'transfer-IGN-hourly':2,'gzip-go-1.26.12':6,'gzip-go-1.27.5':6,'gzip-classic-32k':6,'gzip-zlib':6};
let panel=[];
for(const [k,n] of Object.entries(target)){
  const a=rows.filter(r=>r.label===k&&(k!=='gzip-go-1.26.12'||r.study==='replication')).sort((a,b)=>a.rank.localeCompare(b.rank)).slice(0,n);
  assert.equal(a.length,n);panel.push(...a);
}
panel.sort((a,b)=>a.rank.localeCompare(b.rank));
assert.equal(new Set(panel.map(x=>x.site)).size,panel.length);
const payload=JSON.stringify(panel,null,2)+'\n';
console.log(panel.length,h(payload));
if (fs.existsSync('panel.json'))assert.equal(fs.readFileSync('panel.json','utf8'),payload);
else fs.writeFileSync('panel.json',payload);
