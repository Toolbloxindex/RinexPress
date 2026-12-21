/* Paired-clock replay and supplemental conditional estimates. No raw station data. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const study = path.join(__dirname, "..", "studies", "paired");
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
  let fixed = (9000000000 - last) * 1e-7 + delay + 15;
  let bytes = record.published_bytes;
  if (route !== "direct") {
    const m = record.methods[route];
    fixed += factor * (m.encode[timer]+m.verify[timer]) + m.decode[timer];
    if (route === "text") fixed += factor * record.gunzip[timer];
    bytes = m.size + 1024;
  }
  bytes += record.navigation ?? 0;
  const elapsed = fixed + 8*bytes/(speed*1000);
  return {hit: elapsed <= 300, elapsed, rate: fixed>=300 ? null : 8*bytes/((300-fixed)*1000)};
}

function checkTimes(records, expected, route, ...args) {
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

function exact(sites, n) {
  // Coefficients of the station-count polynomial raised to the station count.
  let mass = new Map([[0,1n]]);
  for (let i=0; i<sites.length; i++) {
    const next = new Map();
    for (const [k,v] of mass) for (const increment of sites) {
      next.set(k+increment, (next.get(k+increment) ?? 0n) + v);
    }
    mass=next;
  }
  const total = BigInt(sites.length)**BigInt(sites.length);
  const keys = [...mass.keys()].sort((a,b)=>a-b);
  let observed = 0n, lower = null, upper = null;
  for (const k of keys) {
    observed += mass.get(k);
    if (lower===null && 40n*observed>=total) lower = k/n;
    if (upper===null && 40n*observed>=39n*total) upper = k/n;
  }
  assert.equal(observed,total);
  return {draws:total.toString(), interval:[lower,upper]};
}


function panel(assignments,records,report) {
  const valid=records.filter(Boolean);
  assert.equal(report.coverage.acquired,valid.length);
  assert.equal(report.clock_valid,valid.filter(r=>!r.clock.issue).length);
  assert.equal(report.complete_grid,valid.filter(r=>r.clock.complete_grid).length);
  const c=report.cost;
  assert.equal(c.observations,sum(valid,r=>r.published_bytes));
  assert.equal(c.navigation,sum(valid,r=>r.navigation ?? 0));
  assert.equal(c.original,c.navigation+c.observations);
  checkTimes(records,report.primary,"delivery");
  for(const name of ["legacy","delivery","text"]) {
    const s=report.sensitivity[name];
    for(const k of [5.5,11,16.5,22,44,128]) checkTimes(records,s.kbps[k],name,k);
    for(const k of [60,120]) checkTimes(records,s.delay_s[k],name,16.5,k);
    for(const k of [1,10,20]) checkTimes(records,s.sender[k],name,16.5,0,k);
    checkTimes(records,s.wall,name,16.5,0,5,"wall_s");
    assert.equal(c[name].observations,sum(valid,r=>r.methods[name].size));
    assert.equal(c[name].bytes,c.navigation+c[name].observations);
    near(c[name].saving,1-c[name].bytes/c.original);
  }
  for(const name of ["direct","legacy","delivery","text"]) {
    const misses=assignments.filter(x=>!timing(records[x.pair],name).hit).map(x=>x.pair);
    assert.deepEqual(misses,report.misses[name]);
  }
  const sites=[...new Set(assignments.map(x=>x.site))];
  assert.equal(sites.length,14);
  const totals={direct:[],proposed:[],difference:[]};
  const covered=[];
  for(const site of sites) {
    const values=assignments.filter(x=>x.site===site).map(x=>records[x.pair]);
    const n=values.filter(Boolean).length;
    assert.equal(values.length,24);
    assert.equal(report.coverage.by_site[site],n);
    if(n>=20) covered.push(site);
    const item=report.by_site[site];
    checkTimes(values,item.timing,"delivery");
    const a=sum(values,x=>Number(timing(x,"direct").hit));
    const b=sum(values,x=>Number(timing(x,"delivery").hit));
    totals.direct.push(a);totals.proposed.push(b);totals.difference.push(b-a);
  }
  assert.equal(report.coverage.sites_20,covered.length);
  assert.equal(report.coverage.eligible,covered.length>=13 && valid.length>=310);
  return Object.fromEntries(Object.entries(totals).map(([k,v])=>[k,exact(v,records.length)]));
}

function secondary(records) {
  const n=records.length;
  const valid=records.filter(Boolean);
  const need=Math.ceil(n*0.95);
  const supplement={
    complete:valid.length,
    assigned:n,
    missing:n-valid.length,
    goal:need,
    missing_even_if_every_admitted_pair_succeeds:Math.max(0,need-valid.length),
    availability_ceiling:valid.length/n,
    route:{}
  };
  for(const route of ["direct","legacy","delivery","text"]) {
    const actual=valid.map(r=>timing(r,route));
    const key=x=>x.hit;
    const passed=actual.filter(key).length;
    const threshold=percentile95(actual,"rate");
    const delayed=valid.filter((r,i)=>timing({...r,navigation:0},route).hit&&!actual[i].hit);
    const gains=valid.filter((r,i)=>!timing({...r,navigation:0},route).hit&&actual[i].hit);
    assert.equal(gains.length,0);
    supplement.route[route]={
      on_time:passed,among_complete:passed/valid.length,
      required_kbps_95_complete:threshold,seconds_95_complete:percentile95(actual,"elapsed"),
      late_due_to_navigation:delayed.map(r=>r.id/2),
      range_if_missing_became_available:[passed/n,(passed+n-valid.length)/n],
    };
  }
  const delta=supplement.route.delivery.on_time-supplement.route.direct.on_time;
  const lost=supplement.missing;
  supplement.difference_if_missing_became_available=[(delta-lost)/n,(delta+lost)/n];
  supplement.difference_among_complete=delta/valid.length;
  supplement.navigation_total_s=sum(valid,r=>8*r.navigation/16500);
  supplement.navigation_95_s=percentile95(valid.map(r=>({seconds:8*r.navigation/16500})),"seconds");
  return supplement;
}

function controls() {
  const row={clock:{last_ticks:8990000000},published_bytes:283999,navigation:1};
  assert(timing(row,"direct",8).hit);
  row.navigation++;
  assert(!timing(row,"direct",8).hit);
  assert(!timing(null,"direct").hit);
  assert(!timing({clock:{issue:"missing"}},"direct").hit);
  assert.deepEqual(exact([-1,1],2),{draws:"4",interval:[-1,1]});
  assert.deepEqual(exact(Array(14).fill(1),14),{draws:(14n**14n).toString(),interval:[1,1]});
  assert.equal(percentile95([{t:1},{}],"t"),null);
}

function audit() {
  const rows=json("inputs.json"), result=json("summary.json"), host=json("host.json");
  assert.equal(sha("inputs.json"),"af225d3e2a021425ba3d40bef7d8c14be4bca937f5f5d8288b43987ade73733b");
  assert.equal(sha("plan.json"),json("plan.lock.json").sha256);
  assert.deepEqual(json("plan.json"),json("plan.lock.json").snapshot);
  for(const [name,digest] of Object.entries(host.study)) assert.equal(sha(name),digest);
  const scores=raw("measurements.jsonl").toString("utf8").trim().split(/\r?\n/).map(x=>JSON.parse(x));
  const byId=new Map(scores.map(r=>[r.id,r]));
  assert.equal(scores.length,byId.size);
  assert.equal(rows.length,672);
  const assignments=[], available=[], pairs=[], navigation=[];
  const selected=new Set(),representatives=new Map(),types=new Map();
  for(let i=0;i<rows.length;i+=2) {
    const source=rows[i],nav=rows[i+1];
    assert.equal(source.id,i);
    assert.equal(nav.id,i+1);
    assert.equal(source.product,"observations");
    assert.equal(nav.product,"navigation");
    assert.equal(source.pair,i/2);
    for(const k of ["pair","site","slot","group"]) assert.equal(source[k],nav[k]);
    if(!nav.problem) navigation.push(Object.fromEntries(
      ["id","pair","source_sha256","nav_sha256","published_bytes","nav_bytes"].map(k=>[k,nav[k]])));
    const record=byId.get(i);
    assignments.push(source);
    if(source.problem) assert(!record);
    else {
      assert(record && record.legacy_compatible && record.fingerprint===host.fingerprint);
      for(const field of ["source_sha256","crx_sha256","site","id","group","slot","published_bytes","crx_bytes"])
        assert.equal(record[field],source[field]);
      for(const field of ["source_sha256","crx_sha256","id"]) assert.equal(record.clock[field],source[field]);
      for(const m of Object.values(record.methods)) {
        assert(m.verified && m.payload_verified);
        assert.match(m.sha256,/^[a-f0-9]{64}$/);
      }
      if(record.methods.delivery.recipe==="gzip-128k") {
        assert(record.older_receiver_rejects);
        assert.equal(record.methods.legacy.recipe,"stored");
      } else assert.equal(record.methods.delivery.sha256,record.methods.legacy.sha256);
    }
    available.push(record);
    const pair=record&&!nav.problem ? {...record,navigation:nav.published_bytes} : null;
    pairs.push(pair);
    if(pair) {
      if(!representatives.has(source.site)) representatives.set(source.site,i);
      if(!types.has(record.methods.delivery.recipe)) types.set(record.methods.delivery.recipe,i);
    }
  }
  assert.equal(available.filter(Boolean).length,scores.length);
  assert.equal(scores.length,result.compatibility);
  assert.deepEqual(json("navigation.json").records,navigation);
  assert.equal(result.navigation.bytes,sum(navigation,x=>x.published_bytes));
  const first=json("cross/generate.json").records;
  assert.deepEqual(first,json("cross/restore.json").records);
  assert.deepEqual(first,json("cross/web.json").records);
  for(const code of [...representatives.values(),...types.values()]) selected.add(code);
  assert.deepEqual([...selected],first.map(r=>r.id));
  for(const r of first) {
    const nav=rows[r.id+1], measured=byId.get(r.id);
    assert.equal(r.nav_id,nav.id);
    assert.equal(r.nav_source_sha256,nav.source_sha256);
    assert.equal(r.nav_bytes,nav.published_bytes);
    for(const key of ["legacy","delivery","text"])
      assert.equal(r[key].sha256,measured.methods[key].sha256);
  }
  const paired=panel(assignments,pairs,result.paired);
  const observations=panel(assignments,available,result.observations_only);
  const conditional=secondary(pairs);
  const service=result.paired;
  const p=service.primary;
  assert.equal(conditional.route.direct.on_time,p.direct);
  assert.equal(conditional.route.delivery.on_time,p.proposed);
  const checks={
    on_time:100*p.proposed>=95*p.assigned,
    improvement:5*(p.proposed-p.direct)>=p.assigned,
    lower:service.interval.difference[0]>0,
    byte_saving:5*service.cost.delivery.bytes<=3*service.cost.original,
  };
  assert.deepEqual(service.checks,checks);
  const decision=service.coverage.eligible?(Object.values(checks).every(Boolean)?"PROMISING":"STOP"):"INCONCLUSIVE";
  assert.equal(decision,result.decision);
  const output=JSON.stringify({paired,observations,conditional},null,2)+"\n";
  const dest=path.join(study,"sensitivity.json");
  if(process.argv[2]==="--save") fs.writeFileSync(dest,output,{flag:"wx"});
  else assert.equal(fs.readFileSync(dest,"utf8"),output);
  console.log("Verified",p.assigned,"assignments,",navigation.length,"navigation copies,",decision);
}

controls();
if(process.argv[2]!=="--test") audit();
