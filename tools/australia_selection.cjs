/* Independent assignment from excluded codes, dates and bare filenames only. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");
const dir=path.resolve(__dirname,"../studies/australia");
const read=name=>JSON.parse(fs.readFileSync(path.join(dir,name+".json"),"utf8"));
const sha=s=>crypto.createHash("sha256").update(s,"ascii").digest("hex");
const rank=s=>sha("RinexPress Australian observation clocks 20261226 v1|"+s);
const byRank=(a,b)=>rank(a)<rank(b)?-1:rank(a)>rank(b)?1:0;
const z=(x,n)=>String(x).padStart(n,"0");
const hours=[0,13,6,19,3,16,9,22];
const base="https://ga-gnss-data-rinex-v1.s3.ap-southeast-2.amazonaws.com/";
const suffix="_15M_01S_MO.crx.gz";

function dates(old) {
  const chosen=[];
  for(let bin=0;bin<8;bin++) {
    const days=[];
    for(let i=12;i<=53;i++) {
      const day="2026"+z(42*bin+i,3);
      if(!old.has(day)) days.push(day);
    }
    const day=days.sort(byRank)[0], hour=z(hours[bin],2);
    chosen.push({day,hour,prefix:"public/highrate/2026/"+day.slice(-3)+"/"+hour+"/"});
  }
  return chosen;
}

function reconstruct(excluded,files) {
  const codes=new Set(excluded.codes), old=new Set(excluded.days);
  assert.equal(codes.size,1664);
  assert.equal(old.size,205);
  const plans=dates(old), pool=new Map();
  assert.deepEqual(plans,read("schedule"));
  assert.deepEqual(Object.keys(files).sort(),plans.map(p=>p.day));
  for (const {day,hour} of plans) {
    const names=files[day], seen=new Set(names), allowed=new Map();
    assert.equal(seen.size,names.length);
    assert.deepEqual(names,names.slice().sort());
    for(const s of names) {
      assert.match(s,/^[A-Z0-9]{4}\d{2}AUS_[RS]_\d{9}(00|15|30|45)_15M_01S_MO\.crx\.gz$/);
      assert.equal(s.slice(12,21),day+hour);
      const site=s.slice(0,4),prefix=s.slice(0,11);
      if(codes.has(site)) continue;
      if(![0,15,30,45].every(m=>seen.has(prefix+"_"+day+hour+z(m,2)+suffix))) continue;
      if(!allowed.has(site)||byRank(prefix,allowed.get(site))<0) allowed.set(site,prefix);
    }
    const order=[...allowed.keys()].sort((a,b)=>byRank(day+"|"+a,day+"|"+b));
    pool.set(day,{allowed,order});
  }
  const slots=[...pool.keys()].sort((a,b)=>pool.get(a).order.length-pool.get(b).order.length||Number(a)-Number(b));
  const owner=new Map(), allocation=new Map();
  function augment(key,tried) {
    const day=key.slice(0,7);
    for(const site of pool.get(day).order) {
      if(tried.has(site)) continue;
      tried.add(site);
      if(owner.has(site)&&!augment(owner.get(site),tried)) continue;
      owner.set(site,key);
      allocation.set(key,site);
      return true;
    }
    return false;
  }
  for(const day of slots)
    for(let k=0;k<8;k++) assert(augment(day+"-"+k,new Set()),"No complete assignment");
  assert.equal(owner.size,64);
  const output=[];
  for(const p of plans) for(let k=0;k<8;k++) {
    const site=allocation.get(p.day+"-"+k), stem=pool.get(p.day).allowed.get(site);
    for(const m of ["00","15","30","45"]) {
      const slot=p.hour+m;
      output.push({id:output.length,site,station:stem.slice(0,9),source:stem[10],cohort:"GA-1Hz",
        exposure:"fresh",group:p.day,slot,url:base+p.prefix+stem+"_"+p.day+slot+suffix});
    }
  }
  return output;
}
const expected=reconstruct(read("excluded"),read("inventory"));
const assigned=read("selection");
assert.deepEqual(assigned,expected);
assert.equal(assigned.length,256);
assert.equal(new Set(assigned.map(r=>r.site)).size,64);
for(const test of [
  assigned.slice(1),
  [{...assigned[0],url:assigned[0].url+"x"},...assigned.slice(1)],
  [{...assigned[0],site:assigned[4].site},...assigned.slice(1)]
]) assert.throws(()=>assert.deepEqual(test,expected));
console.log("Verified dates, disjoint assignments, 256 exact URLs and three negative controls.");
