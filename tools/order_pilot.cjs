/* Restore actual trial archives and regenerate them with the offline WASM engine. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const cache = path.resolve(process.argv[2] || path.join(root, "cache/west"));
const out = path.join(root, "build/order-pilot");
const read = file => new Uint8Array(fs.readFileSync(file));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js","archive.js"].map(x=>path.join(root,"web",x))]){
  vm.runInThisContext(fs.readFileSync(name,"utf8"),{filename:name});
}
async function check(){
  const rows = JSON.parse(fs.readFileSync(path.join(root,"studies/west/inputs.json"), "utf8"));
  const native = JSON.parse(fs.readFileSync(path.join(out,"native.json"), "utf8")).records;
  const engine = read(path.join(bin,"engine.wasm"));
  const codec = await makeCodec(engine,kind => startGo(read(path.join(bin,({2:"deflate.wasm",4:"deflate27.wasm",6:"parallel.wasm",7:"kp20.wasm"})[kind])),kind));
  const start = performance.now(), cpu=process.cpuUsage();
  const records=[];
  for(const rec of native.filter(r=>["SPAB","TALV","SMDV"].includes(r.site))){
    const row=rows[rec.id];
    const src = read(path.join(cache,row.url.split("/").pop()));
    const plain = new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),row.source_sha256);
    assert.equal(sha(plain),row.crx_sha256);
    const files={id:rec.id,site:rec.site};
    for(const [tag,original] of [["delivery",src],["new",plain]]){
      const packed = read(path.join(out,rec.site+"-"+tag+".rxp"));
      assert.equal(sha(packed),rec.methods[tag].sha256);
      const target=await codec.decode(packed);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      const payload=await codec.decode(packed,{payloadOnly:true});
      assert(equalBytes(payload.bytes,plain));
      const generated=await codec.roundtrip(original,{mode:130});
      assert(equalBytes(generated.bytes,packed));
      files[tag]=sha(generated.bytes);
    }
    records.push(files);
    console.log("Verified", rec.site);
  }
  assert.equal(records.length,3);
  const elapsed=process.cpuUsage(cpu);
  const summary={engine:sha(engine),records,wall_s:(performance.now()-start)/1000,cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(out,"web.json"),JSON.stringify(summary,null,2)+"\n");
}
check().catch(e=>{console.error(e);process.exitCode=1;});
