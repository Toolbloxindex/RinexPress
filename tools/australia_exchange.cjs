/* Independent verification of Australian original and payload archives. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const cache = path.join(root, "cache/australia");
const folder = path.join(root, "build/exchange-australia");
const read = file => new Uint8Array(fs.readFileSync(file));
const json = file => JSON.parse(fs.readFileSync(file, "utf8"));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
const tag = id => String(id).padStart(4, "0");
const source = row => read(path.join(cache, row.url.split("/").pop()));
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js", "archive.js"].map(x=>path.join(root,"web",x))]) {
  vm.runInThisContext(fs.readFileSync(name, "utf8"), {filename:name});
}
function chosen(rows) {
  assert.equal(rows.length, 256);
  const sites = new Map(), kinds = new Map();
  for (let i=0; i<rows.length; ++i) {
    const row = rows[i];
    if (row.problem) continue;
    const score = json(path.join(root,"cache/scores-australia",tag(row.id)+".json"));
    assert.equal(row.id, score.id);
    const kind = score.methods.delivery.recipe;
    if (!sites.has(row.site)) sites.set(row.site, row.id);
    if (!kinds.has(kind)) kinds.set(kind, row.id);
  }
  return [...new Set([...sites.values(), ...kinds.values()])];
}
async function main() {
  const prior = json(path.join(folder, "generate.json"));
  const rows = json(path.join(root, "studies/australia/inputs.json"));
  assert.deepEqual(prior.records.map(x=>x.id), chosen(rows));
  const engine = read(path.join(bin, "engine.wasm"));
  const codec = await makeCodec(engine,kind => startGo(read(path.join(bin,({2:"deflate.wasm",4:"deflate27.wasm",6:"parallel.wasm",7:"kp20.wasm"})[kind])),kind));
  const start = performance.now(), cpu = process.cpuUsage(), records = [];
  for (const rec of prior.records) {
    const row = rows[rec.id], src = source(row);
    const plain = new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),row.source_sha256);
    assert.equal(sha(plain),row.crx_sha256);
    const proof = {id:row.id, site:row.site, group:row.group, source_sha256:sha(src), crx_sha256:sha(plain)};
    for (const key of ["legacy", "delivery", "text"]) {
      const original = key === "text" ? plain : src;
      const ext = read(path.join(folder, tag(rec.id)+"-"+key+".rxp"));
      const target = await codec.decode(ext);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      const payload = await codec.decode(ext,{payloadOnly:true});
      assert(equalBytes(payload.bytes,plain));
      const generated = await codec.roundtrip(original,{mode:129, gzip128:key==="delivery"});
      assert(equalBytes(ext, generated.bytes));
      proof[key] = {recipe:target.profile.recipe, size:ext.length, sha256:sha(generated.bytes)};
    }
    assert.deepEqual(proof,rec);
    records.push(proof);
    console.log("Verified",row.id,row.site);
  }
  const elapsed = process.cpuUsage(cpu);
  const out = {engine:sha(engine), controls:false, negative:false, records, seconds:(performance.now()-start)/1000, cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(folder,"web.json"),JSON.stringify(out,null,2)+"\n");
  console.log("Verified",records.length,"triples",out.seconds,"wall s",out.cpu_s,"CPU s");
}
main().catch(e=>{console.error(e);process.exitCode=1;});
