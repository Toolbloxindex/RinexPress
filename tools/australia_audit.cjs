/* Independent timelines, fixed-batch arithmetic, cluster intervals and gates. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const study = path.join(__dirname, "..", "studies", "australia");
const raw = x => fs.readFileSync(path.join(study, x));
const json = x => JSON.parse(raw(x));
const sha = x => crypto.createHash("sha256").update(raw(x)).digest("hex");
const sum = (rows, f) => rows.reduce((a,x) => a + f(x), 0);
const near = (a,b) => assert(a === b || Number.isFinite(a) && Number.isFinite(b) &&
  Math.abs(a-b) <= 1e-8 * Math.max(1, Math.abs(b)), String(a)+" vs "+String(b));

function percentile95(rows, field) {
  const values = rows.map(r => r[field] ?? Infinity).sort((a,b) => a-b);
  const x = values[Math.ceil(values.length * 0.95)-1];
  return Number.isFinite(x) ? x : null;
}

function timing(record, route, speed=16.5, delay=0, factor=5, timer="cpu_s") {
  if (!record || record.clock.issue) return { hit: false };
  const last = record.clock.last_ticks;
  assert(Number.isSafeInteger(last) && last >= 0 && last < 9000000000);
  let fixed = (9000000000 - last) * 1e-7 + delay + 15 + (record.wait ?? 0);
  let bytes = record.published_bytes;
  if (route !== "direct") {
    const m = record.methods[route];
    fixed += factor * (m.encode[timer]+m.verify[timer]) + m.decode[timer];
    if (route === "text") fixed += factor * record.gunzip[timer];
    bytes = m.size + 1024;
  }
  const elapsed = fixed + 8*bytes/(speed*1000);
  return {hit: elapsed <= 300, elapsed, rate: fixed>=300 ? null : 8*bytes/((300-fixed)*1000)};
}

function checkTimes(records, expected, route, ...args) {
  assert.equal(records.filter(x=>!x).length,expected.missing);
  assert.equal(records.filter(x=>x?.clock.issue).length,expected.invalid_time);
  const direct = records.map(r => timing(r,"direct",...args));
  const result = records.map(r => timing(r,route,...args));
  assert.equal(sum(result,x=>Number(x.hit)),expected.proposed);
  assert.equal(sum(direct,x=>Number(x.hit)),expected.direct);
  assert.equal(result.filter((t,i)=>t.hit&&!direct[i].hit).length,expected.rescued);
  assert.equal(result.filter((t,i)=>!t.hit&&direct[i].hit).length,expected.lost);
  assert.equal(expected.assigned,records.length);
  near(percentile95(direct,"elapsed"),expected.direct_95_s);
  near(percentile95(result,"elapsed"),expected.proposed_95_s);
  near(percentile95(direct,"rate"),expected.direct_95_kbps);
  near(percentile95(result,"rate"),expected.proposed_95_kbps);
}

function stampLag(row, stamp) {
  assert.equal(row.url, stamp.url);
  assert.equal(row.id, stamp.id);
  const close=Date.UTC(+row.group.slice(0,4), 0, +row.group.slice(4), +row.slot.slice(0,2),
                       Number(row.slot.slice(2))+15);
  assert.match(stamp.last_modified,/Z$/);
  const date=Date.parse(stamp.last_modified);
  assert(Number.isFinite(date));
  return (date-close)/1000;
}

const delayed=(r,s=0)=>r && {...r,wait:Math.max(0,r.lag+s)};
const age=r=>r && !r.clock.issue ? 900-r.clock.last_ticks/1e7 : Infinity;

function batch(scores, expected, route="delivery", timer="cpu_s") {
  const valid=scores.filter(Boolean);
  if (!valid.length) return assert.equal(expected,null);
  const size=sum(valid,r=>r.published_bytes);
  const packed=sum(valid,r=>r.methods[route].size);
  const bytes=packed+256*valid.length;
  assert.equal(expected.files,valid.length);
  assert.equal(expected.original,size);
  assert.equal(expected.packed,packed);
  assert.equal(expected.proposed,true);
  assert(!("cold" in expected));
  near(expected.byte_saving,1-packed/size);
  for (const stage of ["encode","verify","decode"])
    near(expected[stage],sum(valid,r=>r.methods[route][stage][timer]));
  const prepare=sum(valid,r=>r.methods[route].encode[timer]+r.methods[route].verify[timer]);
  const receive=sum(valid,r=>r.methods[route].decode[timer]);
  for (const key of ["one_off","cached"]) {
    const s=expected.installed[key], send=key==="one_off" ? prepare : 0;
    near(s.sender_s,send);
    near(s.recipient_s,receive);
    assert.equal(s.transfer_bytes,bytes);
    near(s.cross_Mbps,Math.max(0,8*(size-bytes)/(send+receive)/1e6));
    for (const speed of [0.5,1,2,5,20,100]) {
      const proposed=8*bytes/(speed*1e6)+send+receive;
      const direct=8*size/(speed*1e6);
      const measured=s.scenarios[speed];
      near(measured.direct_s,direct);
      near(measured.total_s,proposed);
      near(measured.gain,1-proposed/direct);
      if (key==="cached") {
        assert.equal(expected.installed.copies_to_recover_sender_cpu[speed],
                     direct>proposed ? Math.floor(prepare/(direct-proposed))+1 : null);
      }
    }
  }
}

// Reproduce the registered integer-seeded MT19937 draws for groups of exactly eight.
function choose(seed) {
  const a=new Uint32Array(624);
  a[0]=19650218;
  const mix=(x,k)=>Math.imul(x^(x>>>30),k);
  for(let i=1;i<624;i++) a[i]=mix(a[i-1],1812433253)+i;
  let i=1;
  for (const [n,f] of [[624,1664525],[623,1566083941]]) {
    for(let j=0;j<n;j++) {
      a[i]=(a[i]^mix(a[i-1],f))+(n===624 ? seed : -i);
      if(++i===624) {a[0]=a[623]; i=1;}
    }
  }
  a[0]=0x80000000;
  let at=624;
  return ()=>{
    for (;;) {
      if(at===624) {
        for(let j=0;j<624;j++) {
          const y=(a[j]&0x80000000)|(a[(j+1)%624]&0x7fffffff);
          a[j]=a[(j+397)%624]^(y>>>1)^((y&1)?0x9908b0df:0);
        }
        at=0;
      }
      let y=a[at++];
      y^=y>>>11; y^=(y<<7)&0x9d2c5680; y^=(y<<15)&0xefc60000; y^=y>>>18;
      if((y>>>28)<8) return y>>>28;
    }
  };
}

function group(inputs, key) {
  const groups=new Map();
  for(const x of inputs) {
    if(!groups.has(x[key])) groups.set(x[key],[]);
    groups.get(x[key]).push(x);
  }
  return [...groups.keys()].sort().map(k=>groups.get(k));
}

function interval(inputs, scores, expected) {
  const days=group(inputs,"group").map(rows=>group(rows,"site").map(site=>{
    const a=site.map(x=>scores[x.id]).filter(Boolean);
    assert.equal(site.length,4);
    return [
      sum(a,x=>Number(timing(x,"direct").hit)),
      sum(a,x=>Number(timing(x,"delivery").hit)),
      sum(a,x=>x.published_bytes),sum(a,x=>x.methods.delivery.size),
      sum(a,x=>x.methods.delivery.encode.cpu_s+x.methods.delivery.verify.cpu_s),
      sum(a,x=>x.methods.delivery.decode.cpu_s),a.length
    ];
  }));
  assert(days.length===8 && days.every(a=>a.length===8));
  const stats={direct:[],proposed:[],difference:[],bytes:[],one_off_1:[],cached_5:[]};
  const next=choose(20261226);
  for(let j=0;j<10000;j++) {
    const total=Array(7).fill(0);
    for(let d=0;d<8;d++) {
      const sample=days[next()];
      for(let s=0;s<8;s++) {
        const site=sample[next()];
        for(let k=0;k<7;k++) total[k]+=site[k];
      }
    }
    const [direct,proposed,orig,packed,prep,recovery,n]=total;
    stats.direct.push(direct/256); stats.proposed.push(proposed/256);
    stats.difference.push((proposed-direct)/256);
    if(orig) {
      const bits=8*(packed+n*256);
      stats.bytes.push(1-packed/orig);
      stats.one_off_1.push(1-(bits+1e6*(prep+recovery))/(orig*8));
      stats.cached_5.push(1-(bits+5e6*recovery)/(orig*8));
    }
  }
  for(const [k,v] of Object.entries(stats)) {
    v.sort((a,b)=>a-b);
    for(const [i,p] of [0.025,0.975].entries()) {
      const j=(v.length-1)*p, f=Math.floor(j);
      near(v[f]+(j-f)*(v[Math.ceil(j)]-v[f]),expected[k][i]);
    }
  }
}

function decisions(inputs, scores, result) {
  const actual=scores.filter(Boolean);
  const sites=group(actual,"site").filter(r=>r.length>=3).length;
  const days=group(actual,"group");
  const eligible=actual.length>=248 && sites>=60 && days.length===8 && days.every(d=>d.length>=30);
  assert.equal(result.coverage.eligible,eligible);
  assert.equal(result.coverage.sites_at_least_three,sites);
  assert.equal(result.coverage.acquired,actual.length);
  interval(inputs,scores,result.interval);
  const checks={bytes:result.cost.original>0 && 5*result.cost.delivery.bytes<=3*result.cost.original};
  const clock=result.origin;
  const hits=100*clock.proposed>=95*scores.length;
  const improvement=5*(clock.proposed-clock.direct)>=scores.length;
  const decision=good=>!eligible ? "INCONCLUSIVE" : good ? "GO" : "STOP";
  const service=decision(checks.bytes && hits && improvement && result.interval.difference[0]>0);
  assert.equal(service,result.clock_decision.decision);
  if(eligible) for(const [key,name,speed] of [["one_off_1","one_off",1],["cached_5","cached",5]]) {
    const caseFor=x=>x.installed[name].scenarios[speed];
    const fast=Object.values(result.by_date).filter(d=>caseFor(d.batch).total_s<caseFor(d.batch).direct_s);
    const overall=caseFor(result.batch);
    checks[key]=10*overall.total_s<=9*overall.direct_s;
    checks[key+"_dates"]=fast.length>=7;
    checks[key+"_lower"]=result.interval[key][0]>0;
    assert.equal(fast.length,result.backfill.faster_dates[key]);
  }
  assert.deepEqual(result.backfill.checks,eligible?checks:{});
  assert.equal(result.decision,decision(Object.values(checks).every(Boolean)));
  assert.equal(result.decision,result.backfill.decision);
}

function tests() {
  const row={clock:{last_ticks:8990000000},published_bytes:284000};
  assert(timing(row,"direct",8).hit);
  row.published_bytes++;
  assert(!timing(row,"direct",8).hit);
  assert(!timing(null,"direct").hit);
  assert(!timing({clock:{issue:"missing"}},"direct").hit);
  assert.equal(percentile95([{t:1},{}],"t"),null);
  const a={group:"2026365",slot:"2345",id:0,url:"x"};
  assert.equal(stampLag(a,{...a,last_modified:"2027-01-01T00:00:00Z"}),0);
  assert.equal(stampLag(a,{...a,last_modified:"2026-12-31T23:59:58Z"}),-2);
  assert.equal(delayed({lag:-2}).wait,0);
  assert.equal(delayed({lag:3},30).wait,33);
  assert.throws(()=>stampLag(a,{...a,last_modified:"missing"}));
  assert.deepEqual(Array.from({length:20},choose(20261226)),[2,1,6,4,6,1,3,1,6,0,7,6,7,0,6,1,1,2,1,7]);
}

function run() {
  const inputs=json("inputs.json"), result=json("summary.json"), host=json("host.json");
  const stamps=json("stamps.json"), lock=json("plan.lock.json");
  assert.deepEqual(lock.snapshot,json("plan.json"));
  assert.equal(sha("plan.json"),lock.sha256);
  for (const [name,hash] of Object.entries(host.study)) assert.equal(sha(name),hash);
  assert.equal(sha("inputs.json"),"fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3");
  const rows=raw("measurements.jsonl").toString("utf8").trim().split(/\r?\n/).map(x=>JSON.parse(x));
  const byId=new Map(rows.map(r=>[r.id,r]));
  assert.equal(rows.length,byId.size);
  assert.equal(inputs.length,256);
  const scores=inputs.map(x=>byId.get(x.id));
  const lags=inputs.map((x,i)=>stampLag(x,stamps[i]));
  assert.equal(scores.filter(Boolean).length,rows.length);
  for(const [i,x] of inputs.entries()) {
    assert.equal(x.id,i);
    const r=scores[i];
    if(x.problem) {assert(!r); continue;}
    assert(r && r.legacy_compatible && r.fingerprint===host.fingerprint);
    assert.equal(x.published_bytes,stamps[i].listed_bytes);
    for(const k of ["site","group","slot","exposure","source_sha256","crx_sha256","published_bytes","crx_bytes"])
      assert.equal(x[k],r[k]);
    for(const k of ["id","source_sha256","crx_sha256"]) assert.equal(x[k],r.clock[k]);
    for(const m of Object.values(r.methods)) {
      assert(m.verified && m.payload_verified);
      assert.match(m.sha256,/^[a-f0-9]{64}$/);
    }
    if(r.methods.delivery.recipe==="gzip-128k") {
      assert(r.older_receiver_rejects);
      assert.equal(r.methods.legacy.recipe,"stored");
    } else assert.equal(r.methods.legacy.sha256,r.methods.delivery.sha256);
    r.lag=lags[i];
  }
  assert.equal(result.compatibility,rows.length);
  assert.equal(result.older_receivers_reject,rows.filter(r=>r.methods.delivery.recipe==="gzip-128k").length);
  assert.equal(result.timed,scores.filter(r=>Number.isFinite(age(r))).length);
  assert.equal(result.complete_grid,scores.filter(r=>r?.clock.complete_grid).length);
  const first=json("cross/generate.json").records;
  assert.deepEqual(first,json("cross/restore.json").records);
  assert.deepEqual(first,json("cross/web.json").records);
  const chosen=[...new Set(rows.map(r=>r.site))].map(k=>rows.find(r=>r.site===k).id);
  for(const k of new Set(rows.map(r=>r.methods.delivery.recipe))) {
    const next=rows.find(r=>r.methods.delivery.recipe===k);
    if(!chosen.includes(next.id)) chosen.push(next.id);
  }
  assert.deepEqual(first.map(x=>x.id),chosen);
  for(const x of first) for(const tag of ["legacy","delivery","text"])
    assert.equal(x[tag].sha256,byId.get(x.id).methods[tag].sha256);
  batch(scores,result.batch);
  batch(scores,result.legacy_batch,"legacy");
  batch(scores,result.wall_batch,"delivery","wall_s");
  checkTimes(scores,result.origin,"delivery");
  for(const name of ["legacy","delivery","text"]) {
    const s=result.sensitivity[name];
    for(const rate of [5.5,11,16.5,22,44,128]) checkTimes(scores,s.kbps[rate],name,rate);
    for(const delay of [60,120]) checkTimes(scores,s.delay_s[delay],name,16.5,delay);
    for(const factor of [1,10,20]) checkTimes(scores,s.sender[factor],name,16.5,0,factor);
    checkTimes(scores,s.wall,name,16.5,0,5,"wall_s");
    assert.equal(sum(rows,r=>r.methods[name].size),result.cost[name].bytes);
  }
  for(const tag of ["direct","legacy","delivery","text"])
    assert.deepEqual(inputs.filter(x=>!timing(byId.get(x.id),tag).hit).map(x=>x.id),result.misses[tag]);
  assert.equal(sum(rows,r=>r.published_bytes),result.cost.original);
  for(const shift of [-30,0,30]) {
    const extra=scores.map(r=>delayed(r,shift));
    const s=result.delayed[shift];
    for(const route of ["legacy","delivery","text"]) checkTimes(extra,s.routes[route],route);
    assert.equal(s.timed,result.timed);
    assert.equal(s.zero_cost_ceiling,extra.filter(r=>r && age(r)+r.wait<=300).length);
    assert.deepEqual(s.zero_cost_misses,extra.filter(r=>r && Number.isFinite(age(r)) && age(r)+r.wait>300).map(r=>r.id));
  }
  for(const [key,field] of [["group","date"],["receiver","receiver"],["site","site"],["source","source"]]) {
    const groups=group(inputs.map(x=>({...x,receiver:x.receiver??"unavailable"})),key);
    assert.equal(groups.length,Object.keys(result["by_"+field]).length);
    for(const cases of groups) {
      const expected=result["by_"+field][cases[0][key]];
      const data=cases.map(x=>scores[x.id]);
      checkTimes(data,expected.timing,"delivery");
      checkTimes(data.map(x=>delayed(x)),expected.delayed,"delivery");
      batch(data,expected.batch);
    }
  }
  const sorted=lags.toSorted((a,b)=>a-b);
  near(result.lag_s.median,(sorted[127]+sorted[128])/2);
  near(result.lag_s.p95,sorted[Math.ceil(0.95*256)-1]);
  near(result.lag_s.minimum,sorted[0]);
  near(result.lag_s.maximum,sorted[255]);
  assert.equal(result.lag_s.negative,sorted.filter(x=>x<0).length);
  decisions(inputs,scores,result);
  console.log("Verified all 256 assignments, transfer and observation clocks, metadata waits, intervals and decisions.",
              result.decision,result.clock_decision.decision);
}

tests();
if(process.argv[2]==="--synthetic") {
  const [inputs,scores,result]=JSON.parse(fs.readFileSync(0,"utf8"));
  decisions(inputs,scores,result);
  batch(scores,result.batch);
  checkTimes(scores,result.origin,"delivery");
} else if(process.argv[2]!=="--test") run();
