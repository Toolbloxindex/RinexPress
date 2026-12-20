// Independent receipt reconciliation. Node.js >=22, synchronous built-ins only.
// Run from this directory. No original data, executable from the project, or network needed.
'use strict';
const fs = require('node:fs'), assert = require('node:assert/strict');
const hash = data => require('node:crypto').createHash('sha256').update(data).digest('hex');
const digest = value => assert.match(value, /^[a-f0-9]{64}$/);
const base = require('node:path').resolve(__dirname, '..') + '/';
const read = file => fs.readFileSync(base + file, 'utf8');
const json = file => JSON.parse(read(file + '.json'));
const lines = file => read(file + '.jsonl').trim().split(/\r?\n/).map(x=>JSON.parse(x));
const sum = (rs,fn) => rs.reduce((s,r)=>s+fn(r),0);
function median(nums) {
  let a = nums.toSorted((a,b)=>a-b);
  return (a[(a.length-1)>>1] + a[a.length>>1])/2;
}
const med = (rs,fn) => median(rs.map(fn));
const by = (rs,f) => Object.groupBy(rs,f);
const cnt = (rs,f) => Object.fromEntries(Object.entries(by(rs,f)).map(([k,a])=>[k,a.length]));
const count = (rs,f) => rs.filter(f).length;
const print = (title,data) => console.log(title, JSON.stringify(data,(k,x)=>typeof x==='number'?+x.toFixed(7):x));
const near = (x,y) => assert.ok(Math.abs(x-y)<1e-8, x+' != '+y);
function unique(xs,n=xs.length) {assert.equal(xs.length,n);assert.equal(new Set(xs).size,n)}
const versions = ['development','transfer','replication','edges','west'];
for(const name of versions) {
  const lock=json(name+'/plan.lock');
  assert.equal(lock.sha256,hash(read(name+'/plan.json')));
  assert.deepEqual(lock.snapshot,json(name+'/plan'));
}
const places=[],dates=new Set();
function excludePrior(rows) {
  for(const r of rows) {
    assert.ok(!dates.has(r.group.slice(0,7)),r.group+' date previously used');
    places.push(r.site);
  }
  unique(places);
  for(const r of rows)dates.add(r.group.slice(0,7));
}
const dev=json('development/scores'), devInputs=json('development/inputs'),devRef=json('development/srnx');
const devSummary=json('development/summary');
excludePrior(dev.map(r=>({site:r.station.slice(0,4),group:'2025100'})));
for (const x of dev){
  let d=devInputs.find(r=>r.url.includes('/'+x.station+'_'));
  assert.ok(d.url.includes('2025100'));assert.equal(d.delivered_gzip,x.published);assert.equal(d.crx,x.crx);
  digest(d.source_sha256);digest(d.crx_sha256);
  const ts=devRef.find(r=>r.station===x.station).trials;
  assert.equal(ts.length,2);assert(ts.every(t=>t.verified_rnx&&t.verified_data));
  assert.equal(Math.min(...ts.map(t=>t.size)),x.best);
  assert(x.variants.full.lossless);
}
const initial={n:dev.length,archive:sum(dev,r=>r.variants.full.size),published:sum(dev,r=>r.published),ref:sum(dev,r=>r.best),medianSaving:med(dev,r=>1-r.variants.full.size/r.best),decodeMBs:med(dev,r=>r.crx/r.variants.full.decode_s/1e6)};
near(initial.decodeMBs,devSummary.speed);near(initial.medianSaving,devSummary.median_reduction);
assert.equal(initial.archive,devSummary.summary_bytes.full);assert.equal(initial.ref,devSummary.baseline_bytes);
print('development',initial);
function manifest(s,n){
  const inputs=json(s+'/inputs'), choice=json(s+'/selection');
  for(const set of [inputs,choice]){
    for(const field of ['id','site','url']) unique(set.map(x=>x[field]),n);
  }
  for(const x of inputs) {
    const chosen=choice.find(t=>t.id===x.id);
    for(const k in chosen) assert.equal(chosen[k],x[k]);
    assert(x.url.includes('/'+x.station+'_')&&x.station.startsWith(x.site)&&x.url.includes('_'+x.group.replace('-','')));
    assert(x.crx_bytes>0&&x.published_bytes>0);digest(x.source_sha256); digest(x.crx_sha256);
  }
  unique(inputs.map(x=>x.source_sha256));unique(inputs.map(x=>x.crx_sha256));
  return inputs;
}
const general=['gzip9','xz6','zstd9','zstd19','brotli9'], direct=['srnx','scan'];
const stacks=direct.flatMap(k=>general.slice(1).map(l=>k+'_'+l));
function checked(r,field){
  const m=r.methods[field];
  assert.equal(m.verified,true);assert(Number.isSafeInteger(m.size)&&m.size>0);
  for(const stage of [m.encode,m.decode]) assert(stage.cpu_s>0&&stage.wall_s>0);
  if(direct.includes(field))for(const t of ['encoder','decoder','compare','compare_restored'])assert.equal(m[t].status,0);
  return m.size;
}
function enrich(inputs,r,host,study){
  const i=inputs.find(x=>x.id===r.id), m=r.methods;
  assert.equal(i.source_sha256,r.input_sha256);assert.equal(i.site,r.site);
  assert.equal(host.fingerprint,r.fingerprint);
  const source=i.published_bytes,text=checked(r,'rxp'),delivery=checked(r,'delivery');
  digest(m.delivery.rxp_sha256);digest(m.rxp.rxp_sha256);
  if(m.delivery.recipe==='stored')assert.equal(delivery,source+88);
  else {assert([10,49].includes(delivery-text)); assert(delivery<=source+88);}
  const paired=direct.every(k=>m[k].verified);
  assert.equal(paired,r.paired);
  const generic=Math.min(source,...general.map(k=>checked(r,k)));
  let odds=null,best=null,unstacked=null;
  if(paired){
    unstacked=Math.min(...direct.map(k=>checked(r,k)));
    const extras=study==='transfer'?stacks.filter(k=>k.startsWith('scan_')):stacks;
    best=Math.min(generic,unstacked,...extras.map(k=>checked(r,k)));
    odds=extras.find(k=>m[k].size===best)||'other';
  }
  return {...i,r,m,paired,text,delivery,generic,source,unstacked,best,odds,
    t:paired?1-text/best:null,d:paired?1-delivery/best:null,
    provider:i.cohort.split('-')[0], brand:i.receiver.split(' ')[0]};
}
const speed = (rs,m,d) => med(rs,x=>x.crx_bytes/x.m[m][d].wall_s/1e6);
function totals(rows) {
  const pairs=rows.filter(x=>x.paired);
  const ds=Object.values(by(pairs,x=>x.group.slice(0,7)));
  const source=sum(rows,x=>x.source),text=sum(rows,x=>x.text),delivery=sum(rows,x=>x.delivery);
  const best=sum(pairs,x=>x.best),textPairs=sum(pairs,x=>x.text),exactPairs=sum(pairs,x=>x.delivery);
  const rec=cnt(rows,x=>x.m.delivery.recipe);
  const out={sites:rows.length,paired:pairs.length,days:ds.length,matched:rows.length-(rec.stored||0),
    published:source,crx:sum(rows,x=>x.crx_bytes),delivery,payload:text,aggregate_delivery_gain:1-delivery/source,
    exact_wins:count(pairs,x=>x.d>0),payload_wins:count(pairs,x=>x.t>0),
    median_exact_vs_best:med(pairs,x=>x.d),median_gain:med(pairs,x=>x.t),median_direct_gain:med(pairs,x=>1-x.text/x.unstacked),
    median_generic_gain:med(pairs,x=>1-x.text/x.generic),aggregate_exact_vs_best:1-exactPairs/best,aggregate_payload_vs_best:1-textPairs/best,
    median_cpu_ratio:med(pairs,x=>x.m.delivery.encode.cpu_s/x.m.scan.encode.cpu_s),
    positive_delivery_days:count(ds,y=>med(y,x=>x.d)>0),positive_payload_days:count(ds,y=>med(y,x=>x.t)>0),
    cpu_s:rows[0].r.total_cpu_s?sum(rows,x=>x.r.total_cpu_s):undefined,
    best,textPairs,exactPairs,recipes:rec,choices:cnt(pairs,x=>x.odds)};
  for(const method of ['rxp','delivery','srnx','scan']) for(const stage of ['encode','decode']){
    const key='median_'+method+'_'+stage;
    out[key+'_cpu_s']=med(pairs,x=>x.m[method][stage].cpu_s);
    if(method==='rxp'||method==='delivery') out[key+'_MBps']=speed(pairs,method,stage);
  }
  return out;
}
function study(s,n) {
  const inp=manifest(s,n), data=lines(s+'/measurements'), h=json(s+'/host');
  unique(data.map(r=>r.id),n);excludePrior(inp);
  const rows=data.map(x=>enrich(inp,x,h,s));
  const summ=json(s+'/summary');
  const groups=s==='west'?{all:rows,'NSGI+IGN':rows.filter(r=>r.provider!=='ERGNSS'),...by(rows,r=>r.provider)}:by(rows,r=>r.cohort);
  for(const [k,v] of Object.entries(groups)){
    const o=totals(v);
    if(s==='transfer'){
      const orig=summ.cohorts[k];
      for(const [key,value] of Object.entries({selected_with_data:o.sites,paired:o.paired,gross_archived:o.delivery,gross_published:o.published,gross_crx:o.crx,gross_payload_archived:o.payload,wins:o.payload_wins,median_gain:o.median_gain}))near(orig[key],value);
    }else{
      const orig=summ.groups[k];
      for(const [key,value] of Object.entries(o))if(typeof orig[key]==='number')near(orig[key],value);
    }
    print(s+'/'+k,o);
  }
  if(s!=='transfer'){
    let a=json(s+'/cross/generate').records,b=json(s+'/cross/restore').records,c=json(s+'/cross/web').cases;
    assert.deepEqual(a,b);unique(c.map(x=>x.id),a.length);
    unique(a.map(x=>x.id),s==='west'?6:48);
    if(s==='west')assert.deepEqual(a.map(x=>x.id),[0,24,36,48,72,143]);
    for(const r of a){
      const x=rows.find(y=>y.id===r.id),web=c.find(y=>y.id===r.id);
      for(const k of ['source_sha256','crx_sha256','site'])assert.equal(r[k],x[k]);
      for(const k of ['rxp','delivery']){
        assert.equal(r[k+'_sha256'],x.m[k].rxp_sha256);assert.equal(web[k],x.m[k].rxp_sha256);assert.equal(r[k+'_bytes'],x.m[k].size);
      }
    }
    print(s+'/checks',{cross:a.length,attempt:cnt(rows,x=>x.r.attempt),directInput:cnt(rows,x=>x.r.reference_input),corrected:count(rows,x=>x.r.corrected_reference),sensor:cnt(rows,x=>x.brand)});
  }
  return rows;
}
const tr=study('transfer',156),rep=study('replication',192);
// Negative controls run solely on independent copies of one parsed receipt.
const one=tr.find(x=>x.paired);
for(const [kind,disturb] of Object.entries({
  incorrect_source:r=>{r.input_sha256='0'.repeat(64)},
  altered_reference_status:r=>{r.methods.srnx.compare.status=1},
  incorrect_pair_flag:r=>{r.paired=false},
  unverified_stack:r=>{r.methods.scan_zstd19.verified=false},
  missing_header:r=>{r.methods.delivery.size=r.methods.rxp.size},
  impossible_timing:r=>{r.methods.rxp.encode.wall_s=0}
})){
 const r=structuredClone(one.r);disturb(r);
 assert.throws(()=>enrich([one],r,json('transfer/host'),'transfer'),assert.AssertionError);
 console.log('rejected test mutation',kind);
}
assert.throws(()=>unique([one.id,one.id]),assert.AssertionError);
console.log('rejected test mutation duplicate_id');
const repeat=lines('transfer/timing/measurements');
unique(repeat.map(x=>x.id),24);
const pairedRepeat=[];
for(const r of repeat) {
  assert(r.id<96&&[0,5].includes(r.id%8));
  let orig=tr.find(x=>x.id===r.id);
  assert.equal(orig.source_sha256,r.input_sha256);assert.equal(orig.paired,r.paired);
  for(const k of ['delivery','rxp','srnx','scan']){
    assert.equal(orig.m[k].verified,r.methods[k].verified);
    assert.equal(orig.m[k].size,r.methods[k].size);
    assert.equal(orig.m[k].rxp_sha256,r.methods[k].rxp_sha256);
  }
  if(r.paired)pairedRepeat.push({...orig,m:r.methods});
}
for(const m of ['rxp','scan'])for(const stage of ['encode','decode'])
  print('transfer/repeat '+m+' '+stage,{n:pairedRepeat.length,cpu:med(pairedRepeat,x=>x.m[m][stage].cpu_s),mbps:speed(pairedRepeat,m,stage)});
const prefixes=json('edges/prefixes'); assert.equal(prefixes.length,824);excludePrior(prefixes);
for(const p of prefixes){
  assert.equal(p.read_bytes,32768);digest(p.prefix_sha256);
  let z=p.zeros>=10&&p.resets>=60&&p.zeros*10>=p.resets;
  const cat=p.padded>0?'padded':z?'zeros':p.zeros===0&&p.resets>=60?'ordinary':'other';
  assert.equal(cat,p.category);
}
print('edges/prefixes',cnt(prefixes,x=>x.category));
const affected=manifest('edges',87),modeData=lines('edges/measurements'), exchange=json('edges/cross').observations;
unique(modeData.map(x=>x.id),87);unique(exchange.map(x=>x.site),87);
for(const x of modeData) {
  const input=affected.find(i=>i.id===x.id), prefix=prefixes.find(y=>y.site===input.site),ex=exchange.find(y=>y.site===input.site);
  assert.equal(input.category,prefix.category);assert.equal(input.url,prefix.url);
  assert.equal(x.source_sha256,input.source_sha256); assert.equal(x.exact,3);
  assert.equal(x.archive_sha256_129,ex.native);assert.equal(ex.native,ex.wasm);assert(ex.roundtrip);
  x.category=input.category;x.group=input.group;
}
function modeGain(arr,m1,m2){
 const first=sum(arr,x=>x['bytes'+m1]), second=sum(arr,x=>x['bytes'+m2]),cpu=m=>sum(arr,x=>x['encode_cpu_'+m]+x['decode_cpu_'+m]);
 const gains=arr.map(x=>1-x['bytes'+m2]/x['bytes'+m1]);
 return {n:arr.length,days:new Set(arr.map(x=>x.group)).size,first,second,smaller:count(gains,x=>x>0),larger:count(gains,x=>x<0),gain:1-second/first,median:median(gains),minimum:Math.min(...gains),cpuRatio:cpu(m2)/cpu(m1)};
}
for(const [k,a] of Object.entries(by(modeData,x=>x.category)))print('edges/'+k,modeGain(a,k==='padded'?128:127,k==='zeros'?128:129));
const secondary=lines('edges/secondary_measurements');
unique(secondary.map(x=>x.id),192);
for(const x of secondary){
  const r=rep.find(y=>y.id===x.id);assert.equal(r.source_sha256,x.source_sha256);assert.equal(r.text,x.bytes127);
  assert.equal(r.m.rxp.rxp_sha256,x.archive_sha256_127);assert.equal(x.exact,2);
  x.group=r.group;x.cohort=r.cohort;x.best=r.best;
}
for(const [k,a] of Object.entries(by(secondary,x=>x.cohort)))print('edges/repeat/'+k,{...modeGain(a,127,129),wins:count(a,x=>x.bytes129<x.best)});
const west=study('west',144);
assert(west.every(x=>!x.r.corrected_reference));
const native=json('west/west-literals').records, wasm=json('west/west-literals-web').cases;
unique(native.map(r=>r.id),5);unique(wasm.map(r=>r.id),5);
for(const x of west.filter(x=>x.m.delivery.recipe==='stored')){
  const z=native.find(y=>x.id===y.id),w=wasm.find(y=>x.id===y.id);
  assert.equal(z.text_sha256,x.m.rxp.rxp_sha256);assert.equal(z.archive_sha256,x.m.delivery.rxp_sha256);
  assert.equal(w.rxp,z.text_sha256);assert.equal(w.delivery,z.archive_sha256);
}
print('all/locations',{screened_or_used:places.length,dates:dates.size,west_literals:native.length});

// Costs here describe reported stages. Stacked pipelines must pay for both stages.
const time = (x,k,dir,clock='cpu_s')=>x.m[k][dir][clock]+(k.includes('_')?x.m[k.split('_')[0]][dir][clock]:0);
const amount=(a,k)=>sum(a,x=>x.m[k].size);
const cpu=(a,k,dir)=>sum(a,x=>time(x,k,dir));
for(const [k,a] of Object.entries({west,...by(west,x=>x.cohort)})){
 const o=totals(a);
 print('mix/'+k,{n:o.sites,source:o.published,archive:o.delivery,best:o.best,exactSaving:o.aggregate_delivery_gain,vsBest:o.aggregate_exact_vs_best,
  encCPU:cpu(a,'delivery','encode'),decCPU:cpu(a,'delivery','decode'),scanMedianRatio:o.median_cpu_ratio,
  bytesPerSecondMB:o.published/sum(a,x=>time(x,'delivery','decode','wall_s'))/1e6});
}
for(const k of ['rxp','delivery',...direct,...stacks]){
 const e=cpu(west,k,'encode'),d=cpu(west,k,'decode');
 print('fixed/'+k,{bytes:amount(west,k),e,d,gain:1-amount(west,'delivery')/amount(west,k),payloadGain:1-amount(west,'rxp')/amount(west,k),
  encRatio:cpu(west,'delivery','encode')/e,decRatio:cpu(west,'delivery','decode')/d,
  encMedianRatio:med(west,x=>time(x,'delivery','encode')/time(x,k,'encode')),decMedianRatio:med(west,x=>time(x,'delivery','decode')/time(x,k,'decode'))});
}
const w=totals(west), avoided=w.published-w.delivery;
assert.equal(w.sites,144);assert.equal(w.paired,144);assert.equal(w.matched,139);
assert.equal(w.exact_wins,120);assert.equal(w.best,151072926);
assert.equal(w.published,322407057);assert.equal(w.delivery,149371897);assert.equal(w.payload,152876544);
assert.equal(w.positive_delivery_days,31);assert.equal(w.days,32);
const cHours=sec=>sec*1e12/w.published/3600;
const eHours=cHours(cpu(west,'delivery','encode')),dHours=cHours(cpu(west,'delivery','decode'));
const cRate=3600*(0.000018+0.000002),sRate=0.000001644*24*365;
const savedGiB=avoided/w.published*1e12/2**30, saving=sRate*savedGiB;
const capture=cRate*eHours, readBack=cRate*dHours;
const requests=1e12*w.sites/w.published*0.05/1000;
const catchUp=1e12/w.published*sum(west,x=>time(x,'delivery','decode','wall_s'))/3600;
print('economics/USD_per_input_decimal_TB',{savedGiB,saving,capture,readBack,requests,eHours,dHours,catchUp,workers24h:Math.ceil(catchUp/24),
 breakEvenYearsEncodeOnly:capture/saving,breakEvenYearsValidated:(capture+readBack)/saving,
 net1:saving-capture-readBack,net3:3*saving-capture-readBack,net3Slow:3*saving-2*(capture+readBack),net5:5*saving-capture-readBack,
 net3Standard:0.000027397*24*365*3*savedGiB-capture-readBack,perFullRemoteRestoreBenefit:savedGiB*0.05-readBack,
 specialistStorageDeltaPerYear:sRate*(w.best-w.delivery)/w.published*1e12/2**30});
const daily=west.filter(x=>x.url.includes('_01D_'));
for(const [tag,rs] of Object.entries({daily,original:west.filter(x=>x.r.reference_input==='original'),NET2026:west.filter(x=>x.group.startsWith('2026')),NETpre2026:west.filter(x=>!x.group.startsWith('2026'))})){
 const t=totals(rs);print('sensitivity/'+tag,{n:t.sites,gross:t.aggregate_delivery_gain,vsBest:t.aggregate_exact_vs_best,wins:t.exact_wins,median:t.median_exact_vs_best});
}
// A deployable file-type choice for applications that require CRX, not .gz bytes.
// Assumes one extra tag byte per object. Entire gzip remains an allowed CRX store.
const crxCap=sum(west,x=>1+Math.min(x.text,x.source));
let loss=west.filter(x=>x.text>x.source);
const literalSavings=west.filter(x=>x.m.delivery.recipe==='stored'&&x.text<x.source);
const baseline=sum(west,x=>x.generic);
const es=totals(west.filter(x=>x.provider==='ERGNSS')),rest=totals(west.filter(x=>x.provider!=='ERGNSS'));
const k=rest.aggregate_exact_vs_best/(rest.aggregate_exact_vs_best-es.aggregate_exact_vs_best);
const model={capSize:crxCap,capSaving:1-crxCap/w.best,capped:loss.map(x=>x.site),totalAvoided:sum(loss,x=>x.text-x.source),
 genericLowerBound:baseline,exactVsOptimisticGeneric:1-w.delivery/baseline,
 unsupportedBudget:sum(literalSavings,x=>x.source-x.text),asFractionOfCrx:sum(literalSavings,x=>x.source-x.text)/sum(literalSavings,x=>x.crx_bytes),
 esShareNow:es.best/w.best,esShareTie:k,esShare70Gain:0.7*es.aggregate_exact_vs_best+0.3*rest.aggregate_exact_vs_best,
 extraLossFraction:(w.best-w.delivery)/sum(west.filter(x=>x.m.delivery.recipe!=='stored'),x=>x.source+88-x.delivery)};
print('sensitivity/alternate',model);
// Registered style of resampling with a distinct PRNG. Retain group sizes in stratified variant.
let state=0x5EED2605;
function pick(arr){state=(Math.imul(state,1664525)+1013904223)>>>0;return arr[Math.floor(state/4294967296*arr.length)]}
function bootstrap(rs,stratify=false,draws=10000){
 const blocks=Object.values(by(rs,x=>stratify?x.cohort:'all')).map(a=>Object.values(by(a,x=>x.group.slice(0,7))));
 const volume=[],against=[],middle=[];
 for(let i=0;i<draws;i++){
   let b=0,z=0,m=0,ratios=[];
   for(const set of blocks)for(let t=0;t<set.length;t++){
     const a=pick(set);
     for(let j=0;j<a.length;j++){
       const x=pick(a);z+=x.source;b+=x.delivery;m+=x.best;ratios.push(x.d);
     }
   }
   volume.push(1-b/z);against.push(1-b/m);middle.push(median(ratios));
 }
 const interval=arr=>{const a=arr.toSorted((a,b)=>a-b);return [a[Math.floor(draws*.025)],a[Math.ceil(draws*.975)-1]]};
 return {draws,volume:interval(volume),deliveryVsMin:interval(against),medianVsMin:interval(middle),nonpositiveVolumeVsMin:count(against,x=>x<=0)/draws};
}
print('bootstrap/Europe',bootstrap(west));
print('bootstrap/pooled_fixed_by_source_and_period',bootstrap(west,true));
print('bootstrap/NSGI_IGN',bootstrap(west.filter(x=>x.provider!=='ERGNSS')));
print('bootstrap/ERGNSS',bootstrap(west.filter(x=>x.provider==='ERGNSS')));

// Exposure audit of retained filenames. Dates are sparse frames, not a census.
const inv=json('west/inventory'),prior=new Set(places.slice(0,-144));
for(const x of west){
 const f=inv[x.group];assert(f.filenames.some(name=>f.url+name===x.url));
}
for(const [cohort,a] of Object.entries(by(west,x=>x.cohort))){
 let names=[...new Set(a.map(x=>x.group))].map(k=>inv[k].filenames);
 let frames=names.flat(),sites=[...new Set(frames.map(f=>f.slice(0,4)))];
 let active=new Set(a.map(x=>x.site));
 print('inventory/'+cohort,{frames:names.length,meanListed:frames.length/names.length,totalNames:frames.length,
  priorNames:count(frames,f=>prior.has(f.slice(0,4))),priorShare:count(frames,f=>prior.has(f.slice(0,4)))/frames.length,
  uniqueCodes:sites.length,priorCodes:count(sites,k=>prior.has(k)),measuredCodes:active.size,measuredShareOfNames:count(frames,f=>active.has(f.slice(0,4)))/frames.length});
 if(cohort==='ERGNSS'){
   const annualFiles=frames.length/names.length*365,coeff=annualFiles/a.length;
   const bytes=(sum(a,r=>r.source)-sum(a,r=>r.delivery))*coeff;
   const savedArchive=bytes/2**30*sRate, power=(cpu(a,'delivery','encode')+cpu(a,'delivery','decode'))*coeff*cRate/3600;
   print('economics/Spanish_daily_scenario',{annualFiles,beforeGB:sum(a,r=>r.source)*coeff/1e9,savedGB:bytes/1e9,
    annualSavedUSD:savedArchive,annualSavedStandardUSD:bytes/2**30*0.000027397*24*365,
    sameObjectCountWriteUSD:annualFiles/1000*.05,oneTimeEncodeAndVerifyUSD:power,
    threeYearNet:savedArchive*3-power,minimumExcessGB:coeff*(sum(a,r=>r.delivery)-sum(a,r=>r.best))/1e9});
 }
}
for(const [tag,rs] of Object.entries({ES2026:west.filter(x=>x.provider==='ERGNSS'&&x.group.startsWith('2026')),
 ESpre2026:west.filter(x=>x.provider==='ERGNSS'&&!x.group.startsWith('2026'))})){
 const t=totals(rs);print('sensitivity/'+tag,{n:t.sites,gross:t.aggregate_delivery_gain,vsBest:t.aggregate_exact_vs_best,wins:t.exact_wins,median:t.median_exact_vs_best,brands:cnt(rs,x=>x.brand)});
}
const bkg=tr.filter(x=>x.cohort==='BKG-daily'&&x.paired);
for(const k of ['no_common','no_linear','no_layout','basic'])print('transfer/ablation/'+k,{pairs:bkg.length,addedBytes:sum(bkg,x=>checked(x.r,k)-x.text)});
print('times/cpu',{transfer:sum(tr,r=>sum(Object.values(r.m),q=>q.encode.cpu_s+(q.decode?.cpu_s??0))),
 replication:sum(rep,x=>x.r.total_cpu_s),west:sum(west,x=>x.r.total_cpu_s)});
console.log('PASS independent receipt checks and scenario calculations');
