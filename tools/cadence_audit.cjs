/* Rebuild whole-inventory capacity and finite site intervals independently. */
"use strict";

const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const crypto=require("node:crypto");
const base=path.join(__dirname,"..","studies");
const raw=(file,folder="cadence")=>fs.readFileSync(path.join(base,folder,file));
const json=(name,folder)=>JSON.parse(raw(name+".json",folder));
const sha=bytes=>crypto.createHash("sha256").update(bytes).digest("hex");
const near=(a,b)=>assert(Math.abs(Number(a)-Number(b))<1e-8,a+" differs from "+b);
const billion=1e9, limit=900*billion;
const sum=(list,f)=>list.reduce((x,r)=>x+f(r),0);

function csv(name) {
  const [first,...lines]=raw(name+".csv").toString("utf8").trimEnd().split(/\r?\n/);
  const columns=first.split(",");
  return lines.map(line=>{
    assert(!line.includes('"'));
    const fields=line.split(",");
    assert.equal(fields.length,columns.length);
    return Object.fromEntries(columns.map((k,i)=>[k,fields[i]]));
  });
}

function scaled(k,size,total) {
  const product=k*size;
  if(Number.isSafeInteger(product)) {
    const rest=product%total;
    return (product-rest)/total+Number(rest!==0);
  }
  return Number((BigInt(k)*BigInt(size)+BigInt(total)-1n)/BigInt(total));
}

function template(rows) {
  const fixed=rows.filter(x=>x.sample);
  assert.equal(fixed.length,8);
  return fixed.map(x=>[x.bytes,x.sample.bytes,x.sample.encode_ns+x.sample.verify_ns,x.sample.decode_ns]);
}

function parameters(samples,weights) {
  return [0,1,2,3].map(key=>sum(samples.map((s,i)=>s[key]*weights[i]),v=>v));
}

function usage(r,values) {
  if(r.sample) return [r.sample.bytes,r.sample.encode_ns+r.sample.verify_ns,r.sample.decode_ns];
  const [o,a,s,d]=values;
  return [scaled(a,r.bytes,o),scaled(s,r.bytes,o),scaled(d,r.bytes,o)];
}

function workloads(rows,kind,delay,anchor=0) {
  const sample=template(rows),p=parameters(sample,Array(8).fill(1));
  const sources=new Set(rows.filter(r=>r.sample).map(r=>r.letter));
  return rows.map(r=>{
    const released=anchor+(delay==="nominal"?120e9:delay==="modified"?Math.max(0,r.lag):0);
    if(kind==="direct" || kind==="pass_unknown"&&!r.sample || kind==="supported"&&!sources.has(r.letter))
      return [r.bytes,0,0,released];
    let [a,s,d]=usage(r,p);
    if(kind==="stress") [a,s,d]=[a,s,d].map(x=>Math.ceil(x*1.25));
    return [a+256,s,d,released];
  }).sort((a,b)=>a[3]-b[3]);
}

function timeline(resources,speed) {
  let producer=0,transmitter=0,last=0,older=0,serial=0;
  let prepare=0,decode=0,bytes=0;
  for(const [n,p,d,r] of resources) {
    prepare+=p; decode+=d; bytes+=n;
    const wire=8000000*n/speed;
    serial=Math.max(serial,r)+p+d+wire;
    const ready=Math.max(producer,r)+p;
    const start=Math.max(transmitter,ready,older);
    producer=start;
    transmitter=start+wire;
    older=last;
    last=Math.max(last,transmitter)+d;
  }
  return {finish:last,serial,bytes,ideal:Math.max(prepare,decode,bytes*8000000/speed)};
}

function* counts(left=8,depth=8,prefix=[]) {
  if(depth===1) {yield [...prefix,left];return;}
  for(let n=0;n<=left;n++) yield* counts(left-n,depth-1,[...prefix,n]);
}

function weight(v) {
  const factorial=[1,1,2,6,24,120,720,5040,40320];
  return 40320/v.reduce((z,n)=>z*factorial[n],1);
}

function projected(rows,params) {
  let prepare=0,sent=0,last=0,prior=0;
  for(const r of rows) {
    const [a,s,d]=usage(r,params);
    const start=Math.max(prepare+s,sent,prior);
    prepare=start;
    sent=start+(a+256)*4000;
    prior=last;
    last=Math.max(last,sent)+d;
  }
  return last;
}

function hourResample(slots) {
  const histogram={};
  const panels=slots.map(template);
  const all=slots.map(()=>[]);
  for(const v of counts()) {
    const n=weight(v);
    let pass=0;
    for(const [i,rows] of slots.entries()) {
      const t=projected(rows,parameters(panels[i],v));
      all[i].push([t,n]);
      pass+=Number(t<=limit);
    }
    histogram[pass]=(histogram[pass]||0)+n;
  }
  assert.equal(sum(Object.values(histogram),x=>x),8**8);
  const stats=all.map(draws=>{
    draws.sort((a,b)=>a[0]-b[0]);
    let low,high,success=0,total=0;
    for(const [x,n] of draws) {
      total+=n;
      if(low===undefined && total*40>=8**8) low=x;
      if(high===undefined && total*40>=39*8**8) high=x;
      if(x<=limit) success+=n;
    }
    return {success,low,high};
  });
  return {stats,histogram};
}

function convolution(earlier,next) {
  const result={};
  for(const [a,na] of Object.entries(earlier)) for(const [b,nb] of Object.entries(next)) {
    const k=Number(a)+Number(b);
    result[k]=(result[k]||0n)+na*BigInt(nb);
  }
  return result;
}

function test() {
  const vectors=Array.from(counts());
  assert.equal(vectors.length,6435);
  assert.equal(sum(vectors,weight),8**8);
  assert.equal(scaled(11,7,3),26);
  assert.equal(scaled(9000000001,2000000,8000000),2250000001);
  assert.equal(timeline([[225000000,0,0,0]],2000).finish,limit);
  assert.equal(timeline([[225000001,0,0,0]],2000).finish,limit+4000);
  assert.equal(timeline([[1,0,10000,0],[1,0,0,0],[1,0,0,0]],2000).finish,18000);
  const simulated=Array.from({length:8},(_,i)=>({bytes:1000,letter:"S",lag:0,
    sample:{bytes:i+10,encode_ns:1000,verify_ns:2000,decode_ns:3000}}));
  simulated.push({bytes:1000,letter:"S",lag:0});
  assert.deepEqual(hourResample(Array(4).fill(simulated)).histogram,{4:8**8});
}

function audit() {
  const report=json("summary"), evidence=json("basis"), metadata=csv("metadata");
  const table=csv("by_quarter"), rates=csv("by_rate"), continuous=csv("continuous");
  const plan=json("plan.lock");
  assert.deepEqual(plan.snapshot,json("plan"));
  assert.equal(sha(raw("plan.json")),plan.sha256);
  assert.equal(sha(raw("basis.json")),report.basis_sha256);
  assert.equal(sha(raw("metadata.csv")),report.metadata_sha256);
  assert.equal(metadata.length,9756);
  assert.equal(table.length,32);
  assert.equal(rates.length,320);
  assert.equal(continuous.length,240);
  const inventory=json("inventory","australia");
  const inputs=json("inputs","australia"), stamps=json("stamps","australia");
  assert.deepEqual(metadata.map(r=>r.filename),Object.keys(inventory).sort().flatMap(k=>inventory[k]));
  const known=new Map(inputs.map(r=>[r.url.split("/").at(-1),r]));
  const slots={};
  for(const x of metadata) {
    const match=/^([A-Z0-9]{4})\d\dAUS_([RS])_(2026(\d{3}))(\d\d)(00|15|30|45)_15M_01S_MO\.crx\.gz$/.exec(x.filename);
    assert(match);
    const [,site,letter,day,d,h,m]=match;
    const slot=h+m;
    const close=Date.UTC(2026,0,Number(d),Number(h),Number(m)+15);
    const lag=(Date.parse(x.last_modified)-close)*1e6;
    assert(Number.isFinite(lag));
    const input=known.get(x.filename);
    const sample=input && evidence.measurements[input.id];
    if(input) {
      assert.equal(sample.id,input.id);
      assert.equal(input.source_sha256,sample.source_sha256);
      assert.equal(input.published_bytes,Number(x.bytes));
      assert.equal(x.last_modified,stamps[input.id].last_modified);
    }
    slots[day]??={};
    slots[day][slot]??=[];
    slots[day][slot].push({day,slot,site,letter,bytes:Number(x.bytes),lag,sample});
  }
  let rawBytes=0,wireBytes=0,rawHits=0,packedHits=0,stressHits=0;
  let mass={0:1n};
  for(const day of Object.keys(slots).sort()) {
    const windows=Object.keys(slots[day]).sort().map(k=>slots[day][k]);
    assert.equal(windows.length,4);
    const {histogram,stats}=hourResample(windows);
    assert.deepEqual(histogram,report.by_date[day].multiplicity);
    mass=convolution(mass,histogram);
    let stressed=0;
    for(const [i,objects] of windows.entries()) {
      const slot=objects[0].slot;
      const item=table.find(x=>x.day===day && x.slot===slot);
      const direct=timeline(workloads(objects,"direct","ready"),2000);
      const archive=timeline(workloads(objects,"archive","ready"),2000);
      const stress=timeline(workloads(objects,"stress","ready"),2000);
      rawBytes+=direct.bytes;wireBytes+=archive.bytes;
      rawHits+=Number(direct.finish<=limit);packedHits+=Number(archive.finish<=limit);
      stressed+=stress.finish;
      assert.equal(Number(item.raw_bytes),direct.bytes);
      assert.equal(Number(item.archive_bytes),archive.bytes);
      near(archive.finish/billion,item.archive_s);
      near(direct.finish/billion,item.direct_s);
      near(stress.finish/billion,item.stress_s);
      near(stats[i].low/billion,item.resampled_low_s);
      near(stats[i].high/billion,item.resampled_high_s);
      assert.equal(stats[i].success,Number(item.resampled_on_time));
      for(const route of ["pass_unknown","supported"])
        near(timeline(workloads(objects,route,"ready"),2000).finish/billion,item[route+"_s"]);
      for(const route of ["direct","archive"]) for(const wait of ["nominal","modified"])
        near(timeline(workloads(objects,route,wait),2000).finish/billion,item[route+"_"+wait+"_s"]);
      const selected=rates.filter(x=>x.day===day && x.slot===slot);
      assert.equal(selected.length,10);
      for(const row of selected) {
        const rt=timeline(workloads(objects,row.route,"ready"),Number(row.kbps));
        for(const field of ["finish","serial","ideal"]) near(rt[field]/billion,row[field+"_s"]);
      }
    }
    for(const row of continuous.filter(x=>x.day===day)) {
      const jobs=windows.flatMap((w,i)=>workloads(w,row.route,row.timing,i*limit)).sort((a,b)=>a[3]-b[3]);
      const actual=timeline(jobs,Number(row.kbps));
      near(actual.finish/billion,row.finish_s);
      assert.equal(row.clear==="True",actual.finish<=4*limit);
    }
    stressHits+=Number(stressed<4*limit);
    near(stressed/billion,report.by_date[day].stressed_s);
  }
  const distribution=Object.fromEntries(Object.entries(mass).map(([k,v])=>[k,String(v)]));
  assert.deepEqual(distribution,report.uncertainty.counts);
  assert.equal(Object.values(mass).reduce((a,b)=>a+b,0n),8n**64n);
  assert.equal(rawBytes,report.primary.raw_bytes);
  assert.equal(wireBytes,report.primary.wire_bytes);
  assert.equal(rawHits,report.primary.direct);
  assert.equal(packedHits,report.primary.proposed);
  assert.equal(stressHits,report.primary.stressed_hours);
  const pass=rawHits<=16 && packedHits>=30 && stressHits===8 && 20*wireBytes<=13*rawBytes;
  assert.equal(pass?"PROMISING":"STOP",report.decision);
  console.log("Verified 9,756 names, 32 quarter clocks, 240 continuous cases and all 51,480 weighted resamples.",report.decision);
}

test();
if(process.argv[2]!=="--test") audit();
