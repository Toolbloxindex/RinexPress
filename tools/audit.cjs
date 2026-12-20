/* Independent Node audit. Rebuild the comparisons from the native receipts alone.
   No dependence on Python, compiled modules or the precomputed by-site table. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");
const mode = process.argv[2] || "transfer";
assert(["transfer", "replication", "west", "history"].includes(mode));
const newer = mode !== "transfer";
const extended = ["west","history"].includes(mode);
const root = path.join(__dirname, "..", "studies", mode);
const read = file => fs.readFileSync(path.join(root,file));
const json = file => JSON.parse(read(file));
const digest = file => crypto.createHash("sha256").update(read(file)).digest("hex");
const total = a => a.reduce((x,y)=>x+y,0);
const sorted = a => [...a].sort((a,b)=>a-b);
function median(values) {
  const a=sorted(values);
  return a.length ? (a[(a.length-1)>>1]+a[a.length>>1])/2 : null;
}
const names = (a,k) => [...new Set(a.map(x=>x[k]))].sort();
function near(actual, expected) {
  assert(actual === expected || (Number.isFinite(actual) && Number.isFinite(expected) &&
     Math.abs(actual-expected)<1e-10), 'Inconsistent result '+actual+' / '+expected);
}
const checks = json("summary.json");
const inputs = json("inputs.json");
const receipts = read("measurements.jsonl").toString("utf8").trimEnd().split(/\r?\n/).map(x=>JSON.parse(x));
const config = json("host.json");
const selection = json("selection.json");
const plan = json("plan.lock.json");
assert.equal(digest("plan.json"),plan.sha256);
assert.deepEqual(json("plan.json"),plan.snapshot);
assert(JSON.stringify(plan.snapshot).includes(digest("selection.json")));
assert.equal(selection.length,{transfer:156,replication:192,west:144,history:292}[mode]);
assert.equal(names(inputs,"site").length,selection.length);
assert.equal(inputs.length,selection.length);
for (const x of inputs) for (const [k,v] of Object.entries(selection[x.id])) assert.equal(x[k],v);
const valid = inputs.filter(x=>!x.problem);
assert.equal(valid.length,receipts.length);
assert.equal(names(valid,"source_sha256").length,valid.length);
assert.equal(names(valid,"crx_sha256").length,valid.length);
const inputSet = new Set(valid.map(x=>x.site));
const prior = JSON.parse(read("../development/inputs.json"));
for(const x of prior) assert(!inputSet.has(x.url.split("/").pop().slice(0,4)));
if (newer) {
  const transfer = JSON.parse(read("../transfer/inputs.json"));
  const studies = ["transfer",...(extended?["replication","edges"]:[]),...(mode==="history"?["west"]:[])];
  const old = studies.flatMap(k=>json("../"+k+"/inputs.json"));
  const prefix=extended?json("../edges/screening.json"):[];
  const oldDates = new Set(["2025100",...[...old,...prefix].map(x=>x.group.slice(0,7))]);
  const oldData = new Set([...prior,...old].map(x=>x.crx_sha256));
  const previous = new Set(old.map(x=>x.site));
  const screened = new Set(prefix.map(x=>x.site));
  for(const x of valid) {
    assert(!oldDates.has(x.group.slice(0,7)) && !oldData.has(x.crx_sha256));
    const exposure=previous.has(x.site)?"full":screened.has(x.site)?"prefix":"new";
    if(mode==="history")assert.equal(x.prior,exposure);
    if(mode!=="history" || x.cohort!=="BKG")assert.equal(exposure,"new");
  }
}
const retries = [71,74,115,116];
const data = valid.map((x,i)=>{
  const r = receipts[i], m=r.methods;
  assert.equal(x.id,r.id);
  assert.equal(x.site,r.site);
  assert.equal(x.source_sha256,r.input_sha256);
  assert.equal(r.fingerprint,config.fingerprint);
  const bytes = key => {
    assert(m[key].verified && Number.isSafeInteger(m[key].size) && m[key].size>0);
    return m[key].size;
  };
  const n=bytes("rxp"), exact=bytes("delivery"), orig=x.published_bytes;
  const genericKeys=["gzip9","brotli9","zstd9","zstd19","xz6"];
  const alternatives=[orig,...genericKeys.map(bytes)];
  const generic=Math.min(...alternatives);
  const match=m.delivery.recipe!=="stored";
  if(!match) assert.equal(exact,orig+88);
  assert.equal(r.paired,m.srnx.verified && m.scan.verified);
  if(extended && r.corrected_reference){
    assert(r.paired && !(r.standard_final.scan.verified && r.standard_final.srnx.verified));
  }
  const item={
    site:x.site,day:x.group,family:x.receiver.split(" ")[0]||"UNKNOWN",
    cohort:x.cohort,orig,n,exact,match,paired:r.paired,
    service: x.cohort.startsWith("IGN-")?"IGN":x.cohort,
    corrected:!!r.corrected_reference,
    retried:newer?r.attempt>1:retries.includes(r.id),
    converted:r.reference_input==="converted",
    genericGain:1-n/generic
  };
  if(r.paired){
    const direct=Math.min(bytes("srnx"),bytes("scan"));
    alternatives.push(direct);
    for(const key of ["srnx","scan"]){
      for(const field of ["encoder","decoder","compare","compare_restored"])
        assert.equal(m[key][field].status,0);
      if(newer||key==="scan")
        for (const k of genericKeys.slice(1)) alternatives.push(bytes(key+"_"+k));
    }
    const best = Math.min(...alternatives);
    Object.assign(item,{best,directGain:1-n/direct,gain:1-n/best,exactGain:1-exact/best,
      rate: m.delivery.encode.cpu_s/m.scan.encode.cpu_s,
      encode:x.crx_bytes/1e6/m.rxp.encode.wall_s, decode:x.crx_bytes/1e6/m.rxp.decode.wall_s});
  }
  return item;
});
function results(all){
  const p=all.filter(x=>x.paired);
  const source=total(all.map(x=>x.orig)),archive=total(all.map(x=>x.exact));
  const payload=total(p.map(x=>x.n)), best=total(p.map(x=>x.best));
  const stats={
    acquired:all.length, paired:p.length, matched:all.filter(x=>x.match).length,
    delivery_bytes:archive, original_bytes:source, gross:1-archive/source,
    payload_bytes_paired:payload, best_bytes_paired:best,
    wins:p.filter(x=>x.gain>0).length,
    exact_wins:p.filter(x=>x.exactGain>0).length,
    median:median(p.map(x=>x.gain)),
    median_exact:median(p.map(x=>x.exactGain)),
    median_direct:median(p.map(x=>x.directGain)),
    median_generic:median(p.map(x=>x.genericGain)),
    encode:median(p.map(x=>x.encode)),
    decode:median(p.map(x=>x.decode)),
    time_ratio:median(p.map(x=>x.rate)),
    exact_volume: best?1-total(p.map(x=>x.exact))/best:null,
  };
  return stats;
}
function compare(group, summary) {
  const q = results(group);
  near(q.acquired,newer?summary.sites:summary.selected_with_data);
  near(q.paired,summary.paired);
  near(q.gross,newer?summary.aggregate_delivery_gain:summary.delivery_aggregate_gain);
  near(q.delivery_bytes,newer?summary.delivery:summary.gross_archived);
  near(q.original_bytes,newer?summary.published:summary.gross_published);
  if (q.paired){
    near(q.median,summary.median_gain);
    near(q.median_direct,summary.median_direct_gain);
    near(q.median_generic,summary.median_generic_gain);
    near(q.wins,newer?summary.payload_wins:summary.wins);
    near(q.payload_bytes_paired,summary.paired_sums.rxp_bytes);
    near(q.best_bytes_paired,summary.paired_sums.best_bytes);
    near(q.encode,newer?summary.median_rxp_encode_MBps:summary.median_encode_MBps);
    near(q.decode,newer?summary.median_rxp_decode_MBps:summary.median_decode_MBps);
    if(newer) {
      near(q.exact_wins,summary.exact_wins);
      near(q.median_exact,summary.median_exact_vs_best);
      near(q.exact_volume,summary.aggregate_exact_vs_best);
      near(q.time_ratio,summary.median_cpu_ratio);
      near(q.matched,summary.matched);
    }
  }
  return q;
}
const audit={study:mode,plan:plan.sha256,receipts:digest("measurements.jsonl"),groups:{}};
if (mode==="west") for (const c of names(data,"cohort")) compare(data.filter(x=>x.cohort===c),checks.strata[c]);
const groupNames=mode==="west"?["all","NSGI+IGN",...names(data,"service")]:names(data,"cohort");
for (const cohort of groupNames){
  const group=data.filter(x=>mode!=="west"?x.cohort===cohort:
    cohort==="all" || x.service===cohort || (cohort==="NSGI+IGN" && x.service!=="ERGNSS"));
  const stored=newer?checks.groups[cohort]:checks.cohorts[cohort];
  const result=compare(group,stored);
  const diagnostic={all:result, no_retry:results(group.filter(x=>!x.retried)),
    no_conversion:results(group.filter(x=>!x.converted)),
    losses:group.filter(x=>x.paired&&x.gain<=0).map(x=>x.site),
    unpaired:group.filter(x=>!x.paired).map(x=>x.site)};
  for(const key of ["day","family"]){
    const table=key==="day"?(newer?stored.by_group:stored.by_date_or_hour):(newer?stored.by_family:stored.families);
    const values=names(group,key);
    assert.deepEqual(values,Object.keys(table).sort());
    for(const value of values) compare(group.filter(x=>x[key]===value),table[value]);
    if(values.length<2)continue;
    const cases=values.map(value=>results(group.filter(x=>x[key]!==value))).filter(x=>x.paired);
    const spans={};
    for (const metric of ["median","median_exact","gross"]) {
      const a=cases.map(x=>x[metric]);
      spans[metric]=[Math.min(...a),Math.max(...a)];
    }
    diagnostic["leave_one_"+key+"_out"]=spans;
  }
  if(extended) {
    diagnostic.uncorrected = results(group.filter(x=>!x.corrected));
    diagnostic.corrected = group.filter(x=>x.corrected).map(x=>x.site);
    const days=names(group,"day").map(k=>results(group.filter(x=>x.day===k)));
    const ne=days.filter(x=>x.median_exact>0).length;
    const np=days.filter(x=>x.median>0).length;
    near(ne,stored.positive_dates);
    if(mode==="history"){
      near(np,stored.positive_payload_dates);
      assert.deepEqual(diagnostic.corrected,stored.corrected);
      const [need,numDays,required]=({BKG:[154,40,30],GA:[68,12,9],RBMC:[57,12,9]})[cohort];
      const covered=result.acquired>=need&&result.paired>=.9*result.acquired&&days.filter(x=>x.paired>0).length===numDays;
      const textPass=covered?result.median_direct>=.10&&result.median>=.05&&stored.ci95_median_payload[0]>0
        &&result.payload_bytes_paired<result.best_bytes_paired&&result.wins>=.8*result.acquired&&np>=required
        &&result.encode>=5&&result.decode>=5:null;
      const wholePass=covered?textPass&&result.gross>=.45&&stored.ci95_aggregate_delivery[0]>.35
        &&result.matched>=.85*result.acquired&&result.median_exact>=.05&&stored.ci95_median_exact[0]>0
        &&result.exact_volume>0&&result.exact_wins>=.8*result.acquired&&ne>=required&&result.time_ratio<=1:null;
      assert.deepEqual([textPass,wholePass],[checks.acceptance[cohort].payload_pass,checks.acceptance[cohort].delivery_pass]);
    }
  }
  audit.groups[cohort]=diagnostic;
  console.log(cohort,"recomputed",result.acquired,"records",result.paired,"pairs",result.wins,"payload wins");
}
if(mode==="west" && checks.sufficient_coverage) {
  const regions=["NSGI+IGN","ERGNSS"],services=["NSGI","IGN","ERGNSS"];
  const q = audit.groups.all.all;
  const ok=regions.every(k=>audit.groups[k].all.gross>=.40&&checks.groups[k].ci95_aggregate_delivery[0]>.30&&
    audit.groups[k].all.matched>=.8*audit.groups[k].all.acquired)&&services.every(k=>audit.groups[k].all.gross>=.25&&audit.groups[k].all.median_exact>0)&&
    q.median_exact>=.05&&checks.groups.all.ci95_median_exact[0]>0&&q.exact_volume>0&&q.exact_wins>=.75*q.acquired&&
    checks.groups.all.positive_dates>=23&&q.time_ratio<=1&&q.encode>=5&&q.decode>=5;
  assert.equal(checks.decision,ok?"PASS":"STOP");
}
const output=JSON.stringify(audit,null,2)+"\n";
if(process.argv.includes("--save"))fs.writeFileSync(path.join(root,"audit.json"),output);
else if(fs.existsSync(path.join(root,"audit.json")))assert.equal(read("audit.json").toString(),output);
console.log("Verified selection, input hashes, receipts, denominators, byte totals, wins, medians, dates and receiver families.");
