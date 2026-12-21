"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path");
const D=require("../web/relay.js");
const markup=fs.readFileSync(path.join(__dirname,"../web/index.html"),"utf8");
const view=fs.readFileSync(path.join(__dirname,"../web/relay_view.js"),"utf8");
const ids=[...markup.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size);
for(const [,name] of view.matchAll(/(?:el|put)\("([A-Za-z]+)"/g))assert(ids.includes("dl"+name),name);
for(const label of ["Rate","Product","Day","Cold","Sender","Timer","Outage","Filter","Export"])assert(ids.includes("dl"+label));
assert(!view.includes("innerHTML"));
const data=JSON.parse(fs.readFileSync(process.argv[2]||path.join(__dirname,"../build/web/study.json"))).relay;
const read=(dir,name="summary")=>JSON.parse(fs.readFileSync(path.join(__dirname,"../studies",dir,name+".json")));
const scores=read("window"), records=read("window","arrivals");
assert.equal(data.files.length,512);
assert.equal(new Set(data.files.map(r=>r.sha)).size,512);
const match=(v,w)=>Number.isFinite(w)?assert(Math.abs(v-w)<1e-8,[v,w].join(" != ")):assert.equal(v,w);
let cases=0;
function check(s,config) {
  const result=D.forecast(data,config);
  for(const [key,value] of Object.entries({n:"available",missing:"unavailable",direct:"direct",via:"proposed",saved:"rescued",lost:"lost",directRate:"direct_95_kbps",viaRate:"proposed_95_kbps",directTime:"direct_95_s",viaTime:"proposed_95_s"}))match(result[key],s[value]);
  assert.equal(result.direct,result.both+result.lost);
  assert.equal(result.via,result.both+result.saved);
  assert.equal(result.n,result.both+result.lost+result.saved+result.late);
  cases++;
  return result;
}
const r=check(scores.primary,{});
assert.equal(r.goal,487);
for(const v of r.selection){
  const a=records.find(x=>x.id===v.record.id);
  for(const [method,key] of [["direct","direct"],["delivery","via"]]){
    match(v[key],a[method].seconds);
    match(v[key+"Rate"],a[method].required_kbps);
    assert.equal(v[key]<=300,a[method].in_time);
  }
}
for(const [day,s] of Object.entries(scores.by_day))check(s,{day});
for(const [method,s] of Object.entries(scores.other_products))check(s,{method});
for(const [k,s] of Object.entries(scores.speed_kbps))check(s,{kbps:Number(k)});
for(const [k,s] of Object.entries(scores.sender_factor))check(s,{sender:Number(k)});
for(const [k,s] of Object.entries(scores.extra_downtime_s))check(s,{outage:Number(k)});
check(scores.wall,{wall:true});check(scores.cold,{cold:true});
assert.equal(D.forecast(data,{outage:300}).viaRate,null);
assert.throws(()=>D.forecast(data,{kbps:0}));
assert.throws(()=>D.forecast(data,{method:"abc"}));
assert.equal(D.quantile(Array(19).fill(1).concat(null)),1);
assert.equal(D.quantile(Array(18).fill(1).concat(null,null)),null);
const boundary={source:1000,age:0,cases:{delivery:[500,0,0,0]}};
assert.equal(D.evaluate(boundary,{...D.defaults,kbps:1},{deadline_s:8,reserve_s:0,framing_bytes:500}).status,"both");
for(const [name,dir] of [["node","link"],["native","native-link"],["subset","receiver"]])assert.deepEqual(data[name],read(dir));
const quarter=read("quarter"), input=read("quarter","inputs");
const demand=read("demand");
assert.deepEqual(data.demand,demand);
const dict=new Map(input.map(x=>[x.id,x]));
const csv=fs.readFileSync(path.join(__dirname,"../studies/quarter/by_quarter.csv"),"utf8").trim().split(/\r?\n/);
const header=csv.shift().split(",");
const times=new Map(csv.map(row=>{
  const parts=row.split(",");
  assert.equal(parts.length,header.length);
  const rec=Object.fromEntries(header.map((k,i)=>[k,parts[i]]));
  return [+rec.id,rec];
}));
let updated=0,files=0;
for(const group of ["fresh","repeat"]){
 const merged=quarter[group];
 function verify(s,opts){
   const out=D.forecast(data,{group,...opts});
   for(const [k,v] of Object.entries({n:"assigned",absent:"missing",direct:"direct",via:"proposed",saved:"rescued",lost:"lost",directRate:"direct_95_kbps",viaRate:"proposed_95_kbps",directTime:"direct_95_s",viaTime:"proposed_95_s"}))match(out[k],s[v]);
   assert.equal(out.n,out.both+out.saved+out.lost+out.late+out.absent);
   assert.equal(out.missing,0);
   updated++;
   return out;
 }
 const result=verify(merged.primary,{});
 for(const r of result.selection){
   const rec=r.record,t=times.get(rec.id),v=dict.get(rec.id);
   assert.equal(rec.station,v.station);
   assert.equal(rec.sha,v.source_sha256??null);
   assert.equal(rec.source,v.published_bytes??null);
   assert.equal(group,v.exposure);
   const get=k=>t[k]===""?null:+t[k];
   for(const method of ["delivery","legacy","text"]){
     const x=D.evaluate(rec,{...D.defaults,method},data.model);
     match(x.via,get(method+"_seconds"));
     match(x.viaRate,get(method+"_required_kbps"));
     assert.equal(x.onTime,t[method+"_on_time"]==="True");
   }
   match(r.direct,get("direct_seconds"));
   match(r.directRate,get("direct_required_kbps"));
   assert.equal(r.raw,t.direct_on_time==="True");
   files++;
 }
 for(const [day,v] of Object.entries(merged.by_group))verify(v.timing,{day});
 for(const [method,table] of Object.entries(merged.sensitivity)){
    for(const [key,setting] of [["kbps","kbps"],["delay_s","outage"],["sender","sender"]]){
        for(const [v,s] of Object.entries(table[key]))verify(s,{method,[setting]:+v});
    }
    verify(table.wall,{method,wall:true});
 }
}
assert.equal(files,656);
// Match each archive marker, signed UTC lag and resulting arrival separately.
const labels=new Map(fs.readFileSync(path.join(__dirname,"../studies/stamps/labels.jsonl"),"utf8").trim().split(/\r?\n/).map(x=>JSON.parse(x)).filter(x=>x.cohort==="quarter-fresh").map(x=>[x.gzip_sha256,x]));
assert.equal(labels.size,528);
for(const [clock,remitted,received] of [["close",285,528],["program",216,384],["compact",0,0],["gzip",0,0]]){
  const sim=D.forecast(data,{group:"fresh",clock});
  assert.equal(sim.direct,remitted);
  assert.equal(sim.via,received);
  for(const obs of sim.selection){
    const t=obs.record;
    const raw=labels.get(t.sha);
    const close=Date.UTC(+t.date.slice(0,4),0,+t.date.slice(4),+t.slot.slice(0,2),+t.slot.slice(2)+15)/1000;
    const alt=raw.rnx.label.replace(/\D/g,"");
    const utc=Date.UTC(+alt.slice(0,4),+alt.slice(4,6)-1,+alt.slice(6,8),+alt.slice(8,10),+alt.slice(10,12),+alt.slice(12))/1000;
    assert.equal(t.lag.program,utc-close);
    assert.equal(t.lag.gzip,raw.gzip_mtime-close);
    assert.equal(t.lag.compact,raw.crx.nominal-close);
    const lag=clock==="close"?0:Math.max(0,t.lag[clock]-2);
    assert.equal(obs.wait,lag);
    const primary=D.evaluate(t,D.defaults,data.model);
    assert(Math.abs(primary.direct+lag-obs.direct)<1e-8);
    assert(Math.abs(primary.via+lag-obs.via)<1e-8);
  }
}
assert.throws(()=>D.forecast(data,{group:"repeat",clock:"compact"}));
assert.throws(()=>D.forecast(data,{group:"fresh",clock:"unchecked"}));
console.log("PASS 2,112 readiness scenarios against source labels and both transfer times");
assert.throws(()=>D.forecast(data,{group:"fresh",cold:true}));
assert.throws(()=>D.forecast(data,{group:"repeat",method:"xz6"}));
assert.throws(()=>D.forecast(data,{method:"legacy"}));
assert.throws(()=>D.forecast(data,{group:"x"}));
assert.throws(()=>D.forecast(data,{day:"2030123"}));
console.log("PASS ",updated,"later scenarios, all 2,624 individual decisions and on-demand loopback results.");
console.log("PASS ",cases,"deadline scenarios, 1,024 individual decisions and three measured loopback studies");
