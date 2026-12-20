/* Legacy NSGI and IGN compatibility. Test complete published gzip files.
   Previously seen records, distinct from the independent European trial. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const data = path.resolve(process.argv[2] || path.join(root, "cache/transfer"));
const outputs = path.join(root, "build/classic");
fs.mkdirSync(outputs, {recursive:true});
const read = file => new Uint8Array(fs.readFileSync(file));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js","archive.js"].map(x=>path.join(root,"web",x))]){
  vm.runInThisContext(fs.readFileSync(name,"utf8"),{filename:name});
}
async function check(){
  const codec = await makeCodec(read(path.join(bin,"engine.wasm")),
    kind => startGo(read(path.join(bin,kind===4?"deflate27.wasm":"deflate.wasm")),kind));
  const records = JSON.parse(fs.readFileSync(path.join(root,"studies/transfer/inputs.json"),"utf8")).slice(96,128);
  const a = performance.now(), c=process.cpuUsage();
  let slots=[];
  for(const record of records){
    const src = read(path.join(data,record.url.split("/").pop()));
    assert.equal(sha(src), record.source_sha256);
    const enc = await codec.roundtrip(src);
    const pl = await codec.decode(enc.bytes,{payloadOnly:true});
    assert.equal(sha(pl.bytes),record.crx_sha256);
    assert.equal(enc.profile.kind,record.site==="IGNP"?0:5);
    fs.writeFileSync(path.join(outputs,record.site+".rxp"),enc.bytes);
    slots.push({site:record.site, recipe:enc.profile.recipe, sha256:sha(enc.bytes), bytes:enc.bytes.length,
      original:src.length, verified:enc.sourceVerified});
    if(slots.length%4===0) console.log(slots.length,"of",records.length,"checked",Math.round(performance.now()-a)/1000);
  }
  const elapsed=process.cpuUsage(c);
  const d={wall_s:(performance.now()-a)/1000,cpu_s:(elapsed.user+elapsed.system)/1e6,
    wasm:sha(read(path.join(bin,"engine.wasm"))),rows:slots};
  fs.writeFileSync(path.join(outputs,"web.json"),JSON.stringify(d,null,2)+"\n");
  console.log("Legacy compatibility verified",d.wall_s,"s",d.cpu_s,"CPU seconds");
}
check().catch(e=>{console.error(e);process.exitCode=1;});
