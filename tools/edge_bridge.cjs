/* Decode the Windows archives, encode independently, and leave the files for
   reverse-direction checks by Python. All source data stays in cache and build. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const root = path.resolve(__dirname, "..");
const bin = path.join(root, "build/web");
const bridge = path.join(root, "build/edges");
const read = file => new Uint8Array(fs.readFileSync(file));
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
for (const name of ["runtime.js", "archive.js"]) {
  const file = path.join(root, "web", name);
  vm.runInThisContext(fs.readFileSync(file, "utf8"), { filename: file });
}

async function main(){
  const data = JSON.parse(fs.readFileSync(path.join(root,"studies/edges/inputs.json"),"utf8"));
  const wasm = read(path.join(bin,"engine.wasm"));
  const codec = await makeCodec(wasm, () => { throw Error("Payload-only test requested gzip"); });
  const start = performance.now(), cpu = process.cpuUsage();
  let same = 0, tested = 0;
  for (const q of data) {
    if (q.problem) continue;
    const source = read(path.join(root,"cache/edges",q.url.split("/").pop()));
    const sample = new Uint8Array(zlib.gunzipSync(source));
    assert.equal(sha(source), q.source_sha256);
    assert.equal(sha(sample), q.crx_sha256);
    const foreign = read(path.join(bridge, q.site+".native.rxp"));
    const decoded = await codec.decode(foreign);
    assert(equalBytes(decoded.bytes, sample));
    const own = await codec.roundtrip(sample, {mode:129});
    assert.equal(own.profile.mode, 129);
    assert.equal(own.profile.originalHash, q.crx_sha256);
    fs.writeFileSync(path.join(bridge, q.site+".wasm.rxp"), own.bytes);
    same += Number(equalBytes(own.bytes, foreign));
    if (++tested % 10 === 0) console.log(tested, "verified", Math.round(performance.now()-start)/1000,"s");
  }
  const elapsed = process.cpuUsage(cpu);
  console.log({tested,same,wasm:sha(wasm),cpu_s:(elapsed.user+elapsed.system)/1e6,
    wall_s:(performance.now()-start)/1000});
}
main().catch(e=>{ console.error(e);process.exitCode=1; });
