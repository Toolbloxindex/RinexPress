/* Supplemental, independent forward simulation of every final-release clock. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const read=f=>fs.readFileSync(path.join(__dirname,'..','studies',f));
const jsonl=f=>read(f).toString().trimEnd().split('\n').map(s=>JSON.parse(s));
const hash=f=>createHash('sha256').update(read(f)).digest('hex');
const ns=1e9, close=900*ns, reserve=15*ns;
const bits=n=>Number((BigInt(n)*8000000000n+16499n)/16500n);
function csv(file) {
  const csv=read(file).toString().trimEnd();
  assert(!csv.includes('"'));
  const [head,...lines]=csv.split('\n'), cols=head.split(',');
  return lines.map(line=>{
    const values=line.split(',');
    assert.equal(values.length,cols.length);
    return Object.fromEntries(cols.map((k,i)=>[k,values[i]]));
  });
}
function clock(label) {
  const date=label.date+label.slot;
  const end=Date.UTC(+date.slice(0,4),0,+date.slice(4,7),+date.slice(7,9),+date.slice(9)+15)/1000;
  const raw=label.program.replace(/[ :]/g,'');
  assert(/^\d{14}UTC$/.test(raw));
  const created=Date.UTC(+raw.slice(0,4),+raw.slice(4,6)-1,+raw.slice(6,8),+raw.slice(8,10),+raw.slice(10,12),+raw.slice(12,14))/1000;
  const [d,m,y,h,min]=label.compact.split(/[- :]+/);
  const index='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(' ').indexOf(m.toUpperCase());
  assert(index>=0);
  const converted=Date.UTC(2000+Number(y),index,+d,+h,+min)/1000;
  const stamp=+label.mtime;
  assert(converted<=stamp && stamp<converted+60);
  const wait=t=>Math.max(0,t-end-2);
  return {ready:0,wait30:30,wait60:60,wait120:120,program:wait(created),
          conversion:wait(converted),gzip:wait(stamp),gzip_minus60:wait(stamp-60)};
}
function arrive(route,lead,pause) {
  let sender=0, wire=close-lead*ns;
  for(const job of route.jobs) {
    const released=Math.max(job.ticks*100,job.close?close+pause:0);
    sender=Math.max(sender,released)+5*job.sender_ns;
    wire=Math.max(wire,sender)+bits(job.wire_bytes);
  }
  return wire+reserve+route.receiver_ns;
}
function latest(route,lead,limit) {
  if(!route || route.failure || arrive(route,lead,0)>limit) return null;
  let left=0,right=limit-close+1;
  while(left+1<right) {
    const mid=Math.floor((left+right)/2);
    if(arrive(route,lead,mid)<=limit) left=mid;
    else right=mid;
  }
  assert(arrive(route,lead,left)<=limit && arrive(route,lead,left+1)>limit);
  return left;
}
function roundEven(x) {
  const f=Math.floor(x);
  return x-f===0.5 ? f+(f%2) : Math.round(x);
}
function audit(){
  const summary=JSON.parse(read('early/finalization.json'));
  const values=csv('early/finalization.csv'), labels=csv('early/finalization-labels.csv');
  const actual=jsonl('early/measurements.jsonl');
  const scheduled=JSON.parse(read('quarter/inputs.json')).filter(x=>x.exposure==='fresh');
  const prior=new Map(jsonl('quarter/measurements.jsonl').map(p=>[p.id,p]));
  assert.equal(hash('early/finalization-labels.csv'),summary.labels_sha256);
  assert.equal(hash('early/measurements.jsonl'),summary.original_sha256);
  assert.equal(summary.prior_sha256,'eeacaa9e0f40c78ad01a58a5600a9a967ce7bf4bfa3d8b02e636cf36d1cbf61d');
  assert.equal(summary.aligned_labels,528);
  for(const panel of [values,labels,actual,scheduled]) assert.equal(panel.length,528);
  let aggregate=new Map(), latestCount=0;
  for(let i=0;i<values.length;i++) {
    const row=values[i], label=labels[i], raw=actual[i], origin=scheduled[i];
    assert.equal(row.id,label.id);
    assert.equal(raw.id,+row.id);
    assert.equal(origin.id,raw.id);
    assert.equal(row.date,origin.group);
    assert.equal(label.date,origin.group);
    for(const k of ['site','slot']) {
      assert.equal(row[k],origin[k]);
      assert.equal(label[k],origin[k]);
    }
    for(const k of ['source_sha256','crx_sha256']) assert.equal(label[k],origin[k]);
    const old=prior.get(raw.id), deadline=old.clock.last_ticks*100+300*ns;
    const transfer=old.methods.delivery;
    const work=roundEven(ns*(5*(transfer.encode.cpu_s+transfer.verify.cpu_s)+transfer.decode.cpu_s));
    const whole=t=>t<=deadline?deadline-t:null;
    const limits={
      instant:deadline-close,
      direct:whole(close+reserve+bits(old.published_bytes)),
      delivery:whole(close+reserve+bits(transfer.size+1024)+work)
    };
    for(const route of ['held','body']) for(const lead of [120,900]) {
      const key=route+'_'+lead;
      limits[key]=latest(raw.routes[route],lead,deadline);
      latestCount++;
    }
    for(const [name,value] of Object.entries(limits))
      assert.equal(row[name+'_ns'],value===null?'':String(value));
    for(const [name,delay] of Object.entries(clock(label))) {
      assert.equal(row[name+'_s'],String(delay));
      for(const [route,allow] of Object.entries(limits)) {
        const key=name+'|'+route;
        const passed=allow!==null && allow>=delay*ns;
        if(route.includes('_')) {
          const [k,lead]=route.split('_'), data=raw.routes[k];
          if(data && !data.failure)
            assert.equal(arrive(data,+lead,delay*ns)<=deadline,passed);
        }
        if(!aggregate.has(key)) aggregate.set(key,{});
        const sites=aggregate.get(key);
        sites[row.site]=(sites[row.site]||0)+Number(passed);
      }
    }
  }
  assert.equal(aggregate.size,56);
  assert.equal(summary.comparisons.length,56);
  for(const row of summary.comparisons) {
    const key=row.wait+'|'+row.product;
    const sites=aggregate.get(key);
    assert.deepEqual(sites,row.by_site);
    assert.equal(Object.keys(sites).length,11);
    assert.equal(Object.values(sites).filter(n=>n>=44).length,row.sites_44);
    assert.equal(Object.values(sites).reduce((a,b)=>a+b),row.on_time);
    assert(aggregate.delete(key));
  }
  assert.equal(aggregate.size,0);
  console.log('Verified 528 identities,',latestCount,'end-of-file limits and 56 paired cells.');
}
const example={jobs:[{ticks:1,close:false,sender_ns:2,wire_bytes:561},
                     {ticks:2,close:true,sender_ns:3,wire_bytes:1700}],receiver_ns:123};
const deadline=close+reserve+15+bits(1700)+123+100;
assert.equal(latest(example,120,deadline),100);
assert.equal(latest(example,120,deadline-100),0);
assert.equal(latest(example,120,deadline-101),null);
if(!process.argv.includes('--self-test')) audit();
