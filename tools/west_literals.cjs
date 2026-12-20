/* Post hoc confirmation of the original Linux hashes on the five literal cases. */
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
  const folder = path.join(root,"studies/west");
  const rows = JSON.parse(fs.readFileSync(path.join(folder, "inputs.json"), "utf8"));
  const orig = fs.readFileSync(path.join(folder, "measurements.jsonl"), "utf8")
    .trim().split("\n").map(line => JSON.parse(line));
  const engine = read(path.join(bin,"engine.wasm"));
  const codec = await makeCodec(engine,kind => startGo(read(path.join(bin,kind===4?"deflate27.wasm":"deflate.wasm")),kind));
  const start = performance.now(), cpu=process.cpuUsage();
  const cases=[];
  for(const rec of orig.filter(r=>r.methods.delivery.recipe==="stored")){
    const row=rows[rec.id];
    const src = read(path.join(root,"cache/west",row.url.split("/").pop()));
    const plain = new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),row.source_sha256);
    assert.equal(sha(plain),row.crx_sha256);
    const files={id:rec.id,site:rec.site};
    for(const [tag,original] of [["delivery",src],["rxp",plain]]){
      const generated=await codec.roundtrip(original);
      assert.equal(sha(generated.bytes),rec.methods[tag].rxp_sha256);
      const target=await codec.decode(generated.bytes);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      files[tag]=sha(generated.bytes);
    }
    cases.push(files);
    console.log("Verified", rec.site);
  }
  assert.equal(cases.length,5);
  const elapsed=process.cpuUsage(cpu);
  const out={engine:sha(engine),cases,seconds:(performance.now()-start)/1000,cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(root,"build/west-literals-web.json"),JSON.stringify(out,null,2)+"\n");
}
check().catch(e=>{console.error(e);process.exitCode=1;});
