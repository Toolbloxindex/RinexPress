/* Independent two-direction timing audit from the existing condensed receipts. */
'use strict';
const fs=require('node:fs'), path=require('node:path');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const folder=path.join(__dirname,'..','studies','flow');
const read=f=>fs.readFileSync(path.join(folder,f));
function rows(name) {
  const csv=read(name).toString().trimEnd();
  assert(!csv.includes('"'),name+' requires simple fields');
  const [first,...rest]=csv.split('\n'), keys=first.split(',');
  return rest.map(line=>{
    const data=line.split(',');
    assert.equal(data.length,keys.length);
    return Object.fromEntries(keys.map((k,i)=>[k,data[i]]));
  });
}
function ns(value) {
  assert(value!=='');
  const exact=Number(value)*1e9, rounded=Math.round(exact);
  assert(Number.isSafeInteger(rounded) && Math.abs(rounded-exact)<0.001);
  return rounded;
}
function timeline(durations,serial,rtt,scaleA,scaleB) {
  if(!durations.length) return null;
  let wireFree=0, ready=0, receiverFree=0;
  let sent=[], receipts=[];
  const oneWay=rtt*500000;
  for(let i=0;i<durations.length;i++) {
    const [prepare,active,serve]=durations[i];
    const prepBegin=i ? (serial ? receipts[i-1] : sent[i-1]) : 0;
    ready=prepBegin+Math.ceil(prepare*scaleA);
    const start=Math.max(ready,wireFree,i>=2?receipts[i-2]:0);
    sent.push(start);
    wireFree=start+active;
    const serviceStart=Math.max(receiverFree,wireFree+oneWay);
    receiverFree=serviceStart+Math.ceil(serve*scaleB);
    receipts.push(receiverFree+oneWay);
  }
  assert(Number.isSafeInteger(receipts.at(-1)));
  return receipts.at(-1);
}
assert.equal(timeline([[2,1,7],[1,1,2],[9,9,1]],false,0,1,1),22);
assert.equal(timeline([[2,1,7],[1,1,2],[9,9,1]],true,0,1,1),33);
assert.equal(timeline([[1,1,1],[1,1,1],[1,1,1]],false,1,1,1),2000005);
if(process.argv.includes('--self-test')) process.exit(0);
const sources=rows('by_transfer.csv'), fileRows=rows('by_file.csv');
const checks=rows('calibration.csv'), tests=rows('sensitivity.csv');
const summary=JSON.parse(read('sensitivity.json'));
for(const [file,digest] of Object.entries(summary.inputs)) {
  assert.equal(createHash('sha256').update(read(file)).digest('hex'),digest);
}
assert.equal(sources.length,30);
assert.equal(tests.length,2000);
assert.equal(summary.cases,tests.length);
assert.equal(checks.length,sources.length);
const history=new Map(), samples=new Map(), panels=new Map();
const trial=(row,route)=>[row.panel,row.mbps,row.round,route].join('|');
const stamp=(x,y)=>Math.abs(+x-y)<1e-12 && x!=='';
const flag=v=>v?'True':'False';
for(const [i,row] of sources.entries()) {
  const key=trial(row,row.route), evidence=checks[i];
  assert.equal(evidence.index,String(i));
  assert.equal(key,trial(evidence,evidence.route));
  assert(!history.has(key));
  const parts=fileRows.filter(f=>f.index===row.index);
  assert(parts.length===0 || parts.length===16);
  const t=parts.map((p,j)=>{
    assert.equal(p.ordinal,String(j));
    return [p.prepare_s,p.wire_s,p.receiver_s].map(ns);
  });
  const predicted=timeline(t,row.route==='serial',0,1,1);
  assert.equal(evidence.measured_ns,row.elapsed_ns||'');
  assert.equal(evidence.predicted_ns,predicted===null?'':String(predicted));
  const actual=Number(row.elapsed_ns);
  const eligible=row.valid==='True' && actual>0 && predicted!==null &&
    50*Math.abs(predicted-actual)<=actual;
  if(predicted!==null) assert(stamp(evidence.signed_error,(predicted-actual)/actual));
  assert.equal(evidence.calibrated,flag(eligible));
  assert.equal(evidence.observed_valid,row.valid);
  history.set(key,{t,eligible});
}
assert.equal(summary.calibrated,[...history.values()].filter(r=>r.eligible).length);
let examples=[];
for(const cell of tests) {
  const d=+cell.rtt_ms, p=+cell.preparation_multiplier, q=+cell.recovery_multiplier;
  assert([0,20,50,100,250,500,1000,2000].includes(d));
  assert([p,q].every(x=>[1,1.25,1.5,2,5].includes(x)));
  const base=[cell.panel,cell.mbps].join('|');
  const index=[base,d,p,q].join('|');
  if(!samples.has(index)) samples.set(index,new Map());
  const byRound=samples.get(index);
  assert(!byRound.has(cell.round));
  const values={}, ok={};
  for(const route of ['direct','serial','pipeline']) {
    const registered=history.get(trial(cell,route));
    const time=timeline(registered.t,route==='serial',d,p,q);
    assert.equal(cell[route+'_ns'],time===null?'':String(time));
    values[route]=time;
    ok[route]=registered.eligible;
  }
  for(const rival of ['direct','serial']) {
    const ready=ok[rival]&&ok.pipeline;
    assert.equal(cell['calibrated_vs_'+rival],flag(ready));
    const field=cell['gain_vs_'+rival];
    if(ready) assert(stamp(field,(values[rival]-values.pipeline)/values[rival]));
    else assert.equal(field,'');
  }
  const both=ok.direct && ok.serial && ok.pipeline
    ? flag(10*values.pipeline<=9*Math.min(values.direct,values.serial)) : '';
  assert.equal(cell.both_ten_percent,both);
  byRound.set(cell.round,both);
  if(!panels.has(base)) panels.set(base,new Set());
  panels.get(base).add(index);
  if(d===100 && p===1 && q===2) examples.push(cell);
}
assert.equal(examples.length,10);
assert.equal(summary.example.length,examples.length);
for(const [i,row] of examples.entries()) {
  const reference=summary.example[i];
  assert.deepEqual(Object.keys(row).sort(),Object.keys(reference).sort());
  for(const [k,v] of Object.entries(reference)) {
    if(typeof v==='number') assert(stamp(row[k],v));
    else assert.equal(row[k],v===null?'':typeof v==='boolean'?flag(v):String(v));
  }
}
assert.equal(panels.size,6);
assert.equal(summary.all_rounds.length,panels.size);
for(const detail of summary.all_rounds) {
  const name=[detail.panel,detail.mbps].join('|');
  const group=panels.get(name);
  assert.equal(group.size,200);
  let usable=0, passed=0;
  for(const id of group) {
    const labels=[...samples.get(id).values()];
    assert.equal(labels.length,detail.rounds);
    if(!labels.includes('')) usable++;
    if(labels.every(x=>x==='True')) passed++;
  }
  assert.equal(usable,detail.calibrated_points);
  assert.equal(passed,detail.both_ten_percent);
  panels.delete(name);
}
assert.equal(panels.size,0);
console.log('Verified 30 calibration clocks, 6000 paths, 2000 paired cells and all scenario counts.');
