/* Read the actual Python archives and independently recreate them through
   the same WebAssembly and JS paths used by the self-contained demo. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const read = file => new Uint8Array(fs.readFileSync(file));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js","archive.js"].map(x=>path.join(root,"web",x))]){
  vm.runInThisContext(fs.readFileSync(name,"utf8"),{filename:name});
}
async function check(){
  const study = process.argv[2] || "replication";
  assert(["replication","west","history"].includes(study));
  const folder = path.join(root,"build","exchange-"+study);
  const reference = JSON.parse(fs.readFileSync(path.join(folder,"generate.json"),"utf8"));
  const inputs = JSON.parse(fs.readFileSync(path.join(root,"studies",study,"inputs.json"),"utf8"));
  const firstPerDate=inputs.filter((record,i)=>!i || record.group!==inputs[i-1].group).map(x=>x.id);
  const ids = study==="history" ? firstPerDate : study==="replication" ? Array.from({length:192},(_,i)=>i).filter(i=>[0,5].includes(i%8)) : [0,24,36,48,72,143];
  assert.deepEqual(reference.records.map(x=>x.id),ids);
  const engine = read(path.join(bin,"engine.wasm"));
  const codec = await makeCodec(engine,kind => startGo(read(path.join(bin,({2:"deflate.wasm",4:"deflate27.wasm",6:"parallel.wasm",7:"kp20.wasm"})[kind])),kind));
  const a = performance.now(), c=process.cpuUsage();
  const cases=[];
  for(const rec of reference.records){
    const row=inputs[rec.id];
    const src = read(path.join(root,"cache",study,row.url.split("/").pop()));
    const plain = new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),rec.source_sha256);
    assert.equal(sha(plain),rec.crx_sha256);
    const files={id:rec.id,site:rec.site};
    for(const [tag,original] of [["delivery",src],["rxp",plain]]){
      const ext=read(path.join(folder,String(rec.id).padStart(3,"0")+"-"+tag+".rxp"));
      const target=await codec.decode(ext);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      const generated=await codec.roundtrip(original);
      assert(equalBytes(ext,generated.bytes));
      assert.equal(sha(ext),rec[tag+"_sha256"]);
      files[tag]=sha(generated.bytes);
    }
    cases.push(files);
    if(cases.length%4===0)console.log(cases.length,"records checked",Math.round(performance.now()-a)/1000);
  }
  const elapsed=process.cpuUsage(c);
  const out={engine:sha(engine),cases,seconds:(performance.now()-a)/1000,cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(folder,"web.json"),JSON.stringify(out,null,2)+"\n");
  console.log("Verified",cases.length,"source and payload pairs",out.seconds,"wall s",out.cpu_s,"CPU s");
}
check().catch(e=>{console.error(e);process.exitCode=1;});
