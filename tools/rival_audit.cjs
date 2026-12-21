/* Independently check the stronger comparison and summarize implementable fixed recipes. */
"use strict";

const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const root=path.join(__dirname,"..","studies");
const directory=path.join(root,"rivals");
const read=(file,base=directory)=>fs.readFileSync(path.join(base,file));
const json=(name,base)=>JSON.parse(read(name+".json",base));
const sha=bytes=>crypto.createHash("sha256").update(bytes).digest("hex");
const lines=bytes=>bytes.toString("utf8").trimEnd().split(/\r?\n/).map(s=>JSON.parse(s));
const sum=(values,f)=>values.reduce((a,x)=>a+f(x),0);
const near=(x,y)=>assert(Math.abs(x-y)<=1e-8*Math.max(1,Math.abs(y)),x+" vs "+y);
const candidates=["rxp","arc","delivery","arc_delivery"];
const direct=["srnx","scan","all"];

function controls(deep) {
  const streams=["xz6","zstd9","zstd19","brotli9","ppmd8"];
  if(deep) streams.push("xz9e","zstd22","brotli11");
  const text=["gzip9",...streams];
  return {text,observation:[...direct,...direct.flatMap(k=>streams.map(z=>k+"_"+z))]};
}

function msr(row,name) {
  if(name==="published") return {
    bytes:row.published_bytes,encode_cpu_s:0,decode_cpu_s:0,encode_wall_s:0,decode_wall_s:0
  };
  const entry=row.methods[name],prefix=name.split("_")[0];
  const layers=[entry];
  if(direct.includes(prefix) && prefix!==name) layers.push(row.methods[prefix]);
  const result={bytes:entry.size};
  for(const stage of ["encode","decode"]) for(const k of ["cpu_s","wall_s"]) {
    let v=sum(layers,x=>x[stage][k]);
    if(stage==="encode" && direct.includes(prefix) && row.reference_input==="converted")
      v+=row.conversion_time[k];
    result[stage+"_"+k]=v;
  }
  return result;
}

function totals(rows,name) {
  const runs=rows.map(r=>msr(r,typeof name==="string"?name:name(r)));
  if(!runs.length) return {n:0};
  return {n:rows.length,...Object.fromEntries(Object.keys(runs[0]).map(k=>[k,sum(runs,r=>r[k])]))};
}

function smallest(values,rank) {
  return values.reduce((a,x)=>rank(x)<rank(a)?x:a);
}

function stats(rows,left,right) {
  const a=totals(rows,left),b=totals(rows,right);
  if(!rows.length) return {n:0};
  const terms=rows.map(r=>{
    const ref=msr(r,typeof right==="string"?right:right(r)).bytes;
    return (ref-msr(r,left).bytes)/ref;
  }).sort((x,y)=>x-y);
  return {n:terms.length,bytes:a.bytes,reference:b.bytes,
          wins:terms.filter(t=>t>0).length,ties:terms.filter(t=>t===0).length,
          median:(terms[Math.floor(terms.length/2)]+terms[Math.floor((terms.length-1)/2)])/2,
          aggregate:(b.bytes-a.bytes)/b.bytes,worst:terms[0],best:terms.at(-1)};
}

function compare(actual,expected) {
  for(const [k,v] of Object.entries(actual)) near(v,expected[k]);
}

function frontier(table) {
  const names=Object.keys(table);
  const fields=["bytes","encode_cpu_s","decode_cpu_s"];
  return names.filter(k=>!names.some(j=>
    fields.every(f=>table[j][f]<=table[k][f]) && fields.some(f=>table[j][f]<table[k][f])));
}

function specialists(rows,reference,deep) {
  const set=controls(deep);
  const rivals=["published",...set.text,...set.observation];
  const eligible=rows.filter(r=>rivals.slice(1).every(k=>r.methods[k]?.verified));
  assert.equal(reference.selected,rows.length);
  assert.equal(reference.paired,eligible.length);
  const winner=r=>smallest(rivals,k=>msr(r,k).bytes);
  compare(totals(eligible,winner),reference.minimum);
  compare(totals(eligible,"srnx_zstd19"),reference.fixed_srnx_zstd19);
  for(const candidate of candidates) {
    const expected=reference.profiles[candidate];
    compare(stats(eligible,candidate,winner),expected.vs_minimum);
    compare(stats(eligible,candidate,"srnx_zstd19"),expected.vs_fixed);
    compare(stats(rows,candidate,"published"),expected.vs_download);
    compare(totals(eligible,candidate),expected.cost_paired);
    compare(totals(rows,candidate),expected.cost_all);
  }
  if(!eligible.length) return {eligible:0};
  const choices={original:["published","delivery","arc_delivery"],
                 crx:["rxp","arc",...set.text],observation:set.observation};
  const output={eligible:eligible.length};
  for(const [contract,names] of Object.entries(choices)) {
    const table=Object.fromEntries(names.map(k=>[k,totals(eligible,k)]));
    output[contract]={smallest:smallest(names,k=>table[k].bytes),fastest_decode:smallest(names,k=>table[k].decode_cpu_s),
                      nondominated:frontier(table),costs:table};
  }
  output.minimum_reference=totals(eligible,winner);
  const opt=output.observation.smallest;
  output.rxp_vs_smallest_fixed_specialist=stats(eligible,"rxp",opt);
  output.rxp_vs_best_fixed_generic=stats(eligible,"rxp",smallest(set.text,k=>output.crx.costs[k].bytes));
  return output;
}

function cached(rows) {
  const original=sum(rows,r=>r.published_bytes);
  const use=r=>r.methods.delivery.size<r.published_bytes;
  const keep=rows.filter(r=>!use(r));
  const result={files:rows.length,original,raw_ids:keep.map(r=>r.index)};
  for(const [key,chosen] of [["everything",()=>true],["only_smaller",use]]) {
    const filtered=rows.filter(chosen);
    const transmitted=original+sum(filtered,r=>r.methods.delivery.size-r.published_bytes);
    const cpu=sum(filtered,r=>r.methods.delivery.decode.cpu_s);
    const breakEven=transmitted>=original ? 0 : cpu>0 ? 8*(original-transmitted)/1e6/cpu : null;
    const gain={};
    for(const speed of [1,5,20,100]) gain[speed]=1-(8*transmitted+cpu*speed*1e6)/(8*original);
    result[key]={archived:filtered.length,transmitted,recipient_cpu_s:cpu,crossover_mbps:breakEven,gain};
  }
  return result;
}

function audit() {
  const host=json("host"), plan=json("plan.lock"), registered=json("summary");
  assert.deepEqual(plan.snapshot,json("plan"));
  assert.equal(plan.sha256,sha(read("plan.json")));
  assert.equal(host.study.plan,plan.sha256);
  assert.equal(host.study.selection,sha(read("selection.json")));
  const selection=json("selection");
  const scores=lines(read("measurements.jsonl"));
  const previous={};
  const history=process.argv.indexOf("--history-study");
  for(const label of ["history","west"]) {
    const base=label==="history"&&history!==-1 ? process.argv[history+1]:path.join(root,label);
    const old=read("measurements.jsonl",base);
    assert.equal(sha(old),registered.checks.previous[label]);
    previous[label]=new Map(lines(old).map(x=>[x.id,x]));
  }
  assert.equal(selection.length,101);
  assert.equal(scores.length,101);
  const discrepancies=[];
  let common=0;
  for(const [i,x] of scores.entries()) {
    const s=selection[i],old=previous[s.study].get(s.id);
    assert.equal(x.index,i);
    assert.equal(x.input_sha256,s.source_sha256);
    assert.equal(x.input_sha256,old.input_sha256);
    assert.equal(x.crx_sha256,s.crx_sha256);
    assert.equal(x.site,s.site);
    assert.equal(x.deep,s.deep);
    assert.equal(x.fingerprint,host.fingerprint);
    if(old.methods.rxp.rxp_sha256!==x.methods.rxp.sha256) discrepancies.push(i);
    const tags=["srnx","scan"];
    tags.push(...tags.flatMap(t=>["xz6","zstd9","zstd19","brotli9"].map(k=>t+"_"+k)));
    for(const name of tags) {
      if(!old.methods[name]?.verified||!x.methods[name]?.verified) continue;
      common++;
      if(x.methods[name].size!==old.methods[name].size) discrepancies.push(i);
    }
    for(const name of candidates) {
      const m=x.methods[name];
      assert(m.verified);
      assert.match(m.sha256,/^[a-f0-9]{64}$/);
      if(name.endsWith("delivery")) assert(m.payload_verified);
    }
  }
  assert.equal(common,registered.checks.specialist_size_checks);
  assert.equal(discrepancies.length,registered.checks.differences.length);
  const general=scores.slice(0,96),deep=general.filter(r=>r.deep),stress=scores.slice(96);
  assert.equal(deep.length,24);
  const output={};
  let qualified=true,adequate=!discrepancies.length;
  for(const [tag,set,min] of [["general",general,92],["deep",deep,23],["stress",stress,0]]) {
    const rec=registered[tag];
    output[tag]=specialists(set,rec,tag!=="general");
    output[tag].cached_delivery=cached(set);
    if(!min) continue;
    if(rec.paired<min) {adequate=false;continue;}
    const r=rec.profiles.rxp.vs_minimum;
    qualified&&=r.aggregate>0 && r.median>=0.05 && 4*r.wins>=3*set.length;
  }
  assert.equal(registered.status,!adequate?"INCONCLUSIVE":qualified?"PROMISING":"STOP");
  const report=JSON.stringify(output,null,2)+"\n";
  const dest=path.join(directory,"fixed.json");
  if(process.argv.includes("--save")) fs.writeFileSync(dest,report,{flag:"wx"});
  else assert.equal(fs.readFileSync(dest,"utf8"),report);
  console.log("Verified",scores.length,"cases,",common,"prior specialist overlaps.",registered.status);
}

function tests() {
  const d={cpu_s:1,wall_s:2};
  const x={published_bytes:500,reference_input:"converted",conversion_time:d,
           methods:{srnx:{encode:d,decode:d,size:300},srnx_zstd19:{encode:d,decode:d,size:250},
                    delivery:{encode:d,decode:d,size:588}}};
  assert.equal(msr(x,"srnx_zstd19").encode_cpu_s,3);
  assert.equal(msr(x,"srnx_zstd19").decode_wall_s,4);
  assert.equal(cached([x]).only_smaller.recipient_cpu_s,0);
  assert.equal(cached([x]).only_smaller.transmitted,500);
  assert.equal(controls(false).observation.length+controls(false).text.length,24);
  assert.equal(controls(true).observation.length+controls(true).text.length,36);
  assert.equal(stats([x],"srnx_zstd19","published").median,0.5);
}
tests();
if(!process.argv.includes("--test")) audit();
