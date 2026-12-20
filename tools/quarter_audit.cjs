/* Independent recalculation from JSON receipts. No compiled code or raw files.
   Exact finite resampling is supplemental and never replaces the locked draws. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const study = path.join(__dirname, "..", "studies", "quarter");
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

function panel(inputs,byId,report,expectedSites,perSite) {
  const scores = inputs.map(x=>byId.get(x.id));
  const available = scores.filter(Boolean);
  assert.equal(available.length,report.coverage.acquired);
  assert.equal(scores.length,expectedSites*perSite);
  checkTimes(scores,report.primary,"delivery");
  for (const name of ["legacy","delivery","text"]) {
    const s = report.sensitivity[name];
    for (const rate of [5.5,11,16.5,22,44,128]) checkTimes(scores,s.kbps[rate],name,rate);
    for (const delay of [60,120]) checkTimes(scores,s.delay_s[delay],name,16.5,delay);
    for (const factor of [1,10,20]) checkTimes(scores,s.sender[factor],name,16.5,0,factor);
    checkTimes(scores,s.wall,name,16.5,0,5,"wall_s");
    assert.equal(sum(available,r=>r.methods[name].size),report.cost[name].bytes);
  }
  assert.equal(sum(available,r=>r.published_bytes),report.cost.original);
  const literal=available.filter(r=>r.methods.legacy.recipe==="stored");
  const converted=literal.filter(r=>r.methods.delivery.recipe==="gzip-128k" &&
                                      r.methods.delivery.size<r.methods.legacy.size);
  assert.equal(literal.length,report.writer.literal_files);
  assert.equal(converted.length,report.writer.recaptured);
  assert.equal(new Set(literal.map(r=>r.site)).size,report.writer.literal_sites);
  const buckets=new Map();
  for (const x of inputs) {
    if (!buckets.has(x.site)) buckets.set(x.site,[]);
    buckets.get(x.site).push(byId.get(x.id));
  }
  assert.equal(buckets.size,expectedSites);
  const sites=[];
  for (const [site,values] of buckets) {
    assert.equal(values.length,perSite);
    checkTimes(values,report.by_site[site].timing,"delivery");
    const direct=sum(values,v=>Number(timing(v,"direct").hit));
    const proposed=sum(values,v=>Number(timing(v,"delivery").hit));
    sites.push({direct,proposed,difference:proposed-direct});
  }
  const output={};
  for (const key of ["direct","proposed","difference"]) {
    output[key]=exact(sites.map(r=>r[key]),scores.length);
    output[key].registered=report.interval[key];
  }
  return output;
}

function tests() {
  const row={clock:{last_ticks:8990000000},published_bytes:284000};
  assert(timing(row,"direct",8).hit);
  row.published_bytes++;
  assert(!timing(row,"direct",8).hit);
  assert(!timing(null,"direct").hit);
  assert(!timing({clock:{issue:"missing"}},"direct").hit);
  assert.deepEqual(exact([-1,1],2),{draws:"4",interval:[-1,1]});
  assert.deepEqual(exact([1,1,1],3),{draws:"27",interval:[1,1]});
  assert.equal(percentile95([{t:1},{}],"t"),null);
}

function run() {
  const inputs=json("inputs.json"), result=json("summary.json"), host=json("host.json");
  const lock=json("plan.lock.json");
  assert.deepEqual(lock.snapshot,json("plan.json"));
  assert.equal(sha("plan.json"),lock.sha256);
  for (const [name,hash] of Object.entries(host.study)) assert.equal(sha(name),hash);
  const rows=raw("measurements.jsonl").toString("utf8").trim().split(/\r?\n/).map(x=>JSON.parse(x));
  const byId=new Map(rows.map(r=>[r.id,r]));
  assert.equal(rows.length,byId.size);
  assert.equal(inputs.length,656);
  assert.equal(rows.length,655);
  for (const x of inputs) {
    const r=byId.get(x.id);
    if (x.problem) {
      assert(!r && x.id===635 && x.site==="EBN2" && x.problem==="HTTP 404");
      continue;
    }
    assert(r && r.legacy_compatible && r.fingerprint===host.fingerprint);
    for (const k of ["site","group","slot","exposure","source_sha256","crx_sha256","published_bytes","crx_bytes"]) assert.equal(x[k],r[k]);
    for (const m of Object.values(r.methods)) {
      assert(m.verified && m.payload_verified);
      assert.match(m.sha256,/^[a-f0-9]{64}$/);
    }
    if (r.methods.delivery.recipe==="gzip-128k") {
      assert(r.older_receiver_rejects);
      assert.equal(r.methods.legacy.recipe,"stored");
    } else assert.equal(r.methods.legacy.sha256,r.methods.delivery.sha256);
  }
  const first=json("cross/generate.json").records;
  assert.deepEqual(first,json("cross/restore.json").records);
  assert.deepEqual(first,json("cross/web.json").records);
  for (const x of first) for (const tag of ["legacy","delivery","text"]) {
    assert.equal(x[tag].sha256,byId.get(x.id).methods[tag].sha256);
  }
  const fresh=panel(inputs.filter(x=>x.exposure==="fresh"),byId,result.fresh,11,48);
  const repeat=panel(inputs.filter(x=>x.exposure==="repeat"),byId,result.repeat,8,16);
  const output=JSON.stringify({fresh,repeat},null,2)+"\n";
  const dest=path.join(study,"exact_intervals.json");
  if (process.argv[2]==="--save") fs.writeFileSync(dest,output,{flag:"wx"});
  else assert.equal(fs.readFileSync(dest,"utf8"),output);
  console.log("Verified all 656 assignments, three archive routes and sensitivities.");
  console.log("Fresh exact vs registered interval",fresh.difference);
}

tests();
if (process.argv[2]!=="--test") run();
