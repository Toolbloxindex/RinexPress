/* Verify the actual Windows mode 130 bytes in the offline WebAssembly runtime. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const folder = path.join(root, "build/exchange-tracks");
const read = file => new Uint8Array(fs.readFileSync(file));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js","archive.js"].map(x=>path.join(root,"web",x))]){
  vm.runInThisContext(fs.readFileSync(name,"utf8"),{filename:name});
}
async function check(){
  const expected=JSON.parse(fs.readFileSync(path.join(folder,"generate.json"),"utf8"));
  const rows=JSON.parse(fs.readFileSync(path.join(root,"studies/tracks/inputs.json"),"utf8"));
  const ids=new Map();
  for(const row of rows){
    if(row.exposure==="fresh" && !["mixed","ordinary"].includes(row.category))continue;
    const key=row.exposure==="temporal"?"time-"+row.site:row.category+"-"+row.cohort;
    if(!ids.has(key))ids.set(key,row.id);
  }
  assert.deepEqual(expected.records.map(x=>x.id),Array.from(ids.values()));
  const engine=read(path.join(bin,"engine.wasm"));
  const codec=await makeCodec(engine,kind => startGo(read(path.join(bin,({2:"deflate.wasm",4:"deflate27.wasm",6:"parallel.wasm",7:"kp20.wasm"})[kind])),kind));
  const start=performance.now(), cpu=process.cpuUsage();
  const records=[];
  for(const rec of expected.records){
    const row=rows[rec.id];
    const src=read(path.join(root,"cache/tracks",row.url.split("/").pop()));
    const plain=new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),row.source_sha256);
    assert.equal(sha(plain),row.crx_sha256);
    const proof={id:row.id,site:row.site,source_sha256:sha(src),crx_sha256:sha(plain)};
    for(const [tag,original] of [["arc_delivery",src],["arc",plain]]){
      const ext=read(path.join(folder,String(rec.id).padStart(3,"0")+"-"+tag+".rxp"));
      const target=await codec.decode(ext);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      const payload=await codec.decode(ext,{payloadOnly:true});
      assert(equalBytes(payload.bytes,plain));
      const generated=await codec.roundtrip(original,{mode:130});
      assert(equalBytes(ext,generated.bytes));
      proof[tag]=sha(generated.bytes);
      proof[tag+"_bytes"]=ext.length;
    }
    assert.deepEqual(proof,rec);
    records.push(proof);
    console.log("Verified",rec.id,rec.site);
  }
  const elapsed=process.cpuUsage(cpu);
  const out={engine:sha(engine),records,seconds:(performance.now()-start)/1000,cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(folder,"web.json"),JSON.stringify(out,null,2)+"\n");
  console.log("Verified",records.length,"pairs",out.seconds,"wall s",out.cpu_s,"CPU s");
}
check().catch(e=>{console.error(e);process.exitCode=1;});
