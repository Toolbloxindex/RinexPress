/* Independent WebAssembly decoding and regeneration of the Windows archives.
   An optional prior-cache argument switches to previously exposed controls. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const controls = process.argv.length === 3;
assert(process.argv.length <= 3);
const cache = controls ? path.resolve(process.argv[2]) : path.join(root, "cache/quarter");
const folder = path.join(root, "build/exchange-quarter" + (controls ? "-controls" : ""));
const read = file => new Uint8Array(fs.readFileSync(file));
const json = file => JSON.parse(fs.readFileSync(file, "utf8"));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of [path.join(bin, "wasm_exec.js"), ...["runtime.js", "archive.js"].map(x=>path.join(root,"web",x))]) {
  vm.runInThisContext(fs.readFileSync(name, "utf8"), {filename:name});
}
function chosen(rows) {
  if (controls) return [0,68,124,132,200,264,332,379,387,396,410,464,472,480,488,496,504,512,520];
  const base = new Map(), novel = new Map();
  for (const row of rows) {
    if (row.problem) continue;
    const score = json(path.join(root, "cache/scores-quarter", String(row.id).padStart(4, "0")+".json"));
    assert.equal(row.id, score.id);
    const key = row.site+"-"+row.group;
    if (!base.has(key)) base.set(key, row.id);
    if (score.methods.delivery.recipe === "gzip-128k") {
      const first = row.exposure+"-"+row.group;
      if (!novel.has(first)) novel.set(first, row.id);
    }
  }
  return [...new Set([...base.values(), ...novel.values()])];
}
async function negative(codec, archive, raw) {
  for (const [kind, level] of [[8,0],[8,5],[8,7],[9,6],[255,0]]) {
    const test = archive.slice();
    test[4] = kind;
    test[5] = level;
    test.set(await digest(concatBytes(test.subarray(0,56),test.subarray(88))),56);
    await assert.rejects(codec.decode(test,{payloadOnly:true}), /header|level/);
  }
  // With the full digest field changed and the outer checksum recomputed,
  // full restoration must fail and explicitly extracted text must still match.
  const test = archive.slice();
  test[24] ^= 1;
  test.set(await digest(concatBytes(test.subarray(0,56),test.subarray(88))),56);
  await assert.rejects(codec.decode(test), /Recovered bytes/);
  const payload = await codec.decode(test, {payloadOnly:true});
  assert(!payload.sourceVerified && equalBytes(payload.bytes,raw));
}
async function main() {
  const prior = json(path.join(folder, "generate.json"));
  const rows = json(path.join(root, controls ? "studies/relay/inputs.json" : "studies/quarter/inputs.json"));
  assert.equal(prior.controls, controls);
  assert.deepEqual(prior.records.map(x=>x.id), chosen(rows));
  const engine = read(path.join(bin, "engine.wasm"));
  const codec = await makeCodec(engine,kind => startGo(read(path.join(bin,({2:"deflate.wasm",4:"deflate27.wasm",6:"parallel.wasm",7:"kp20.wasm"})[kind])),kind));
  const start = performance.now(), cpu = process.cpuUsage(), records = [];
  let tested = false;
  for (const rec of prior.records) {
    const row = rows[rec.id];
    assert.equal(row.id, rec.id);
    const src = read(path.join(cache, row.url.split("/").pop()));
    const plain = new Uint8Array(zlib.gunzipSync(src));
    assert.equal(sha(src),row.source_sha256);
    assert.equal(sha(plain),row.crx_sha256);
    const proof = {id:row.id, site:row.site, group:row.group, source_sha256:sha(src), crx_sha256:sha(plain)};
    for (const key of ["legacy", "delivery", "text"]) {
      const original = key === "text" ? plain : src;
      const ext = read(path.join(folder, String(rec.id).padStart(4, "0")+"-"+key+".rxp"));
      const target = await codec.decode(ext);
      assert(target.sourceVerified && equalBytes(target.bytes,original));
      const payload = await codec.decode(ext,{payloadOnly:true});
      assert(equalBytes(payload.bytes,plain));
      const generated = await codec.roundtrip(original,{mode:129, gzip128:key==="delivery"});
      assert(equalBytes(ext, generated.bytes));
      proof[key] = {recipe:target.profile.recipe, size:ext.length, sha256:sha(generated.bytes)};
      if (!tested && controls && target.profile.kind === 8) {
        await negative(codec, ext, plain);
        tested = true;
      }
    }
    assert.deepEqual(proof,rec);
    records.push(proof);
    console.log("Verified",rec.id,rec.site);
  }
  assert.equal(tested, controls);
  const elapsed = process.cpuUsage(cpu);
  const out = {engine:sha(engine), controls, negative:tested, records,
               seconds:(performance.now()-start)/1000, cpu_s:(elapsed.user+elapsed.system)/1e6};
  fs.writeFileSync(path.join(folder,"web.json"),JSON.stringify(out,null,2)+"\n");
  console.log("Verified",records.length,"triples",out.seconds,"wall s",out.cpu_s,"CPU s");
}
main().catch(e=>{console.error(e);process.exitCode=1;});
