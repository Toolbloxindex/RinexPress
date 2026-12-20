// Independent aggregation of the Preflate challenge. Node 22, no external packages.
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const h=b=>crypto.createHash('sha256').update(b).digest('hex');
const read=f=>fs.readFileSync(f,'utf8');
const json=f=>JSON.parse(read(f+'.json'));
const lines=f=>fs.existsSync(f+'.jsonl')?read(f+'.jsonl').split('\n').filter(Boolean).map(x=>JSON.parse(x)):[];
const print=(name,x)=>console.log(name,JSON.stringify(x,(k,n)=>typeof n==='number'?+n.toFixed(7):n));
const sum=(a,f)=>a.reduce((s,x)=>s+f(x),0);
const med=(a,f)=>{const b=a.map(f).sort((a,b)=>a-b);return (b[(b.length-1)>>1]+b[b.length>>1])/2};
const count=(a,f)=>a.filter(f).length;
const by=(a,f)=>Object.groupBy(a,f);
function verify(sha,file) {assert.equal(h(fs.readFileSync(file)),sha.toLowerCase(),file)}
for(const x of json('lock'))verify(x.Hash,x.Path.split('\\').at(-1));
for(const [f,digest] of Object.entries(json('host').files))verify(digest,f);
const panel=json('panel');
assert.equal(panel.length,109);
assert.equal(new Set(panel.map(x=>x.site)).size,109);
let fullPrimary=[];
const prior={};
for(const study of ['replication','west','transfer']){
  const base='../snap/studies/'+study+'/';
  const scores=lines(base+'measurements');
  for(const x of json(base+'inputs')){
    const r=scores.find(m=>m.id===x.id);
    assert.equal(r.input_sha256,x.source_sha256);
    prior[x.site]={...x,m:r.methods};
    if(study==='replication'&&x.cohort==='BKG')fullPrimary.push(prior[x.site]);
  }
}
assert.equal(fullPrimary.length,144);
const original=sum(fullPrimary,x=>x.published_bytes),delivery=sum(fullPrimary,x=>x.m.delivery.size);
assert.equal(original,545041700);assert.equal(delivery,392433998);
const fast=lines('fast'),high=lines('high');
for(const [a,backends] of [[fast,['hybrid','zstd9']],[high,['zstd19']]]){
 assert.equal(a.length,new Set(a.map(x=>x.site)).size);
 for(const x of a){
   const rec=panel.find(p=>p.site===x.site);
   for(const [k,v] of Object.entries(rec))assert.equal(x[k],v);
   if(x.error)continue;
   const p=prior[x.site],d=p.m.delivery;
   assert.equal(x.sha256,p.source_sha256);assert.equal(x.prior,d.size);assert.equal(x.source,p.published_bytes);assert.equal(x.raw,p.crx_bytes);
   assert.equal(x.prior_encode,d.encode.cpu_s);assert.equal(x.prior_decode,d.decode.cpu_s);
   assert.equal(x.writer,d.recipe);assert.equal(x.writer==='stored',!x.label.startsWith('gzip-'));
   if(x.writer==='stored')assert.equal(x.prior,x.source+88);
   assert.equal(x.best_generic,Math.min(...['gzip9','xz6','zstd9','zstd19','brotli9'].map(k=>p.m[k].size)));
   assert.match(x.corr_sha,/^[a-f0-9]{64}$/);assert(x.correction>=0&&x.header>=10);
   for(const b of backends){
     const y=x[b];
     assert(y.exact&&y.encode_cpu>x.split_cpu&&y.decode_cpu>0);
     assert.equal(y.bytes,88+x.header+8+x.correction+y.payload);
     assert.match(y.archive_digest,/^[a-f0-9]{64}$/);
     assert.equal(y.historical_payload,b==='hybrid'?p.m.rxp.size-88:p.m[b].size);
   }
 }
}
for(const x of high.filter(x=>!x.error)){
 const y=fast.find(v=>v.site===x.site);
 if(y&&!y.error)for(const k of ['source','raw','header','correction','corr_sha','mode','writer'])assert.equal(x[k],y[k]);
}
const norm=rows=>rows.map(x=>({...x,source:prior[x.site].published_bytes,prior:prior[x.site].m.delivery.size}));
function stats(rows,method){
 const valid=rows.filter(x=>!x.error),n=rows.length;
 const raw=sum(valid,x=>x.raw),pub=sum(rows,x=>x.source),old=sum(rows,x=>x.prior);
 const size=x=>x.error?x.source+88:method==='optimistic'?88+x.header+8+x.correction+x.best_generic:x[method].bytes;
 const uncapped=sum(rows,size),cap=x=>Math.min(x.source+88,size(x)),capped=sum(rows,cap);
 const avoid=pub-capped,avoidPrior=old-capped;
 const corr=sum(valid,x=>x.correction);
 const o={rows:n,verified:valid.length,pub,old,raw,corr,corrPerGz:corr/pub,corrPerRaw:corr/raw,
   uncapped,capped,saving:avoid/pub,againstOld:1-capped/old,againstOldRaw:1-uncapped/old,
   directWins:count(rows,x=>size(x)<x.source),literal:count(rows,x=>size(x)>=x.source+88),
   substantial:count(rows,x=>100*size(x)<=95*x.source),medianDirect:med(rows,x=>1-size(x)/x.source),
   worst:rows.toSorted((a,b)=>size(b)/b.source-size(a)/a.source)[0].site};
 if(method!=='optimistic'){
   const E=sum(valid,x=>x[method].encode_cpu),D=sum(valid,x=>x[method].decode_cpu);
   const pE=sum(valid,x=>x.prior_encode),pD=sum(valid,x=>x.prior_decode);
   const hoursPerTb=(sec,bytes)=>sec/3600*1e12/bytes;
   Object.assign(o,{E,D,pE,pD,cpuRatio:(E+D)/(pE+pD),encodeHoursPerInputTB:hoursPerTb(E,pub),
     restoreHoursPerInputTB:hoursPerTb(D,pub),
     cpuHoursPerSavedTB:avoid>0?hoursPerTb(E+D,avoid):null,
     extraHoursPerSavedTB:avoidPrior>0?hoursPerTb(E+D-pE-pD,avoidPrior):null,
     changedPayloadBytes:count(valid,x=>x[method].payload!==x[method].historical_payload)});
 }
 return o;
}
print('counts',{fast:fast.length,high:high.length,fastErr:count(fast,x=>x.error),highErr:count(high,x=>x.error),peakKiB:Math.max(...[...fast,...high].map(x=>x.peak_kib||0))});
for(const [method,rows] of [['hybrid',fast],['zstd9',fast],['optimistic',fast],['zstd19',high]]){
 const rs=norm(rows),p=rs.filter(x=>x.label==='primary'),c=rs.filter(x=>x.label.startsWith('gzip-'));
 const groups={primary:p,control:c,secondary:rs.filter(x=>x.label!=='primary'&&!x.label.startsWith('gzip-')),
   ...by(rs.filter(x=>x.label!=='primary'),x=>x.label),...by(p,x=>'Y'+x.date.slice(0,4))};
 for(const [k,a] of Object.entries(groups))if(a.length)print(method+'/'+k,stats(a,method));
 if(p.length===68){
   const o=stats(p,method),total=delivery-o.old+o.capped,gross=1-total/original;
   const rescue=o.verified===68&&o.substantial>=35&&o.saving>=.05;
   const decision={rescue,total,gross,effectiveMatched:144-o.literal,passesHistoricalVolume:gross>=.45,marginAgainstTarget:original*.55-total};
   if(c.length===24&&method!=='optimistic'){
     const costs=stats(c,method);
     decision.replacesWriters=rescue&&costs.verified===24&&costs.againstOldRaw>=-.02&&costs.cpuRatio<=2&&
       Object.values(by(c,x=>x.label)).every(a=>stats(a,method).againstOldRaw>=-.05);
   }
   print(method+'/decision',decision);
 }
}
for(const x of fast.filter(r=>r.label==='west-stored'&&!r.error)){
 const y=high.find(v=>v.site===x.site);
 print('literal/'+x.site,{original:x.source,correction:x.correction,hybrid:x.hybrid.bytes,zstd9:x.zstd9.bytes,zstd19:y?.zstd19?.bytes,optimistic:x.best_generic+x.correction+x.header+8+88});
}
if(fast.length===109&&high.length===109){
 const data=fast.map(x=>({...x,zstd19:high.find(y=>y.site===x.site).zstd19}));
 if(data.every(x=>x.hybrid?.exact&&x.zstd9?.exact&&x.zstd19?.exact)){
   const cols=['study','id','site','label','date','source','prior','raw','header','correction','corr_sha','prior_encode','prior_decode'];
   const methods=['zstd9','zstd19','hybrid'],fields=['bytes','encode_cpu','decode_cpu'];
   const head=[...cols,...methods.flatMap(k=>fields.map(f=>k+'_'+f))];
   const csv=data.map(x=>[...cols.map(c=>x[c]),...methods.flatMap(k=>fields.map(f=>x[k][f]))].join(','));
   fs.writeFileSync('by_site.csv',[head.join(','),...csv].join('\n')+'\n');
   console.log('PASS 109 originals, 327 complete standalone round trips, 109 repeat correction digests');
 }
}

// Retrospective economic scenario and failure concentration, separate from gates.
// Build a 144-file BKG volume by retaining original successes, replacing only the 68 originals
// with verified wrappers or falling back to the original stored frame.
const panelData=fast.filter(x=>x.label==='primary');
if(panelData.length===68&&panelData.every(x=>x.hybrid?.exact)){
 const base=stats(panelData,'hybrid');
 const all=fullPrimary.map(r=>{
   const newer=panelData.find(x=>x.site===r.site),m=r.m;
   const ref=Math.min(r.published_bytes,...Object.entries(m).filter(([k,v])=>v.verified&&!['delivery','rxp'].includes(k)).map(([k,v])=>v.size));
   const delivery=m.delivery.size,hybrid=newer?Math.min(delivery,newer.hybrid.bytes):delivery;
   return {site:r.site,date:r.group,stored:!!newer,ref,hybrid,gain:1-hybrid/ref,orig:delivery,source:r.published_bytes,
     enc:m.delivery.encode.cpu_s+(newer?.hybrid.encode_cpu||0),dec:newer?.hybrid.decode_cpu||m.delivery.decode.cpu_s};
 });
 const net=sum(all,x=>x.hybrid),bench=sum(all,x=>x.ref);
 const ds=Object.values(by(all,x=>x.date));
 print('postHoc/hybridSpecialist',{combined:net,reference:bench,wholeGain:1-net/bench,median:med(all,x=>x.gain),
   netWins:count(all,x=>x.gain>0),winsAmongRescued:count(all,x=>x.stored&&x.gain>0),positiveDates:count(ds,x=>med(x,y=>y.gain)>0),
   encIfAddedAfterExistingTry:sum(all,x=>x.enc),restoreIfRouted:sum(all,x=>x.dec)});
 const annual=base.saving*1e12/2**30*8760*0.000001644;
 const ingest=base.encodeHoursPerInputTB*.072;
 const check=base.restoreHoursPerInputTB*.072;
 print('postHoc/economics',{annual,ingest,check,breakevenYears:(ingest+check)/annual,storageNeeded3yrUSDPerGiBMonth:(ingest+check)/(36*base.saving*1e12/2**30),
   extraStorageUsingCorrectionVsIdeal:base.corr/base.capped});
 const sorted=panelData.toSorted((x,y)=>x.correction/x.source-y.correction/y.source);
 for(const x of [sorted[0],sorted.at(-1),panelData.find(x=>100*x.hybrid.bytes>95*x.source)].filter(Boolean))
   print('postHoc/edge/'+x.site,{source:x.source,corr:x.correction,fraction:x.correction/x.source,hybrid:x.hybrid.bytes,saving:1-x.hybrid.bytes/x.source});
}

