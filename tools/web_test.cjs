/* Node test runner for the off-line browser engine. No network. */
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
for (const file of [path.join(bin, "wasm_exec.js"), ...["runtime.js", "archive.js"].map(x => path.join(root, "web", x))]) {
  vm.runInThisContext(fs.readFileSync(file, "utf8"), { filename: file });
}

async function check() {
  const codec = await makeCodec(read(path.join(bin, "engine.wasm")),
    kind => startGo(read(path.join(bin, kind === 4 ? "deflate27.wasm" : "deflate.wasm")), kind));
  const file = read(path.join(bin, "sample.crx"));
  const archived = read(path.join(bin, "sample.rxp"));
  assert.deepEqual((await codec.decode(archived)).bytes, file);
  const a = await codec.roundtrip(file);
  assert.deepEqual(a.bytes, archived);
  const dictionary = read(path.join(bin, "dictionary.gz"));
  const exact = read(path.join(bin, "dictionary.rxp"));
  const plain = new Uint8Array(zlib.gunzipSync(dictionary));
  assert.equal((await codec.roundtrip(dictionary)).profile.kind, 0);
  assert.deepEqual((await codec.roundtrip(dictionary, {gzip128:true})).bytes, exact);
  assert.deepEqual((await codec.decode(exact)).bytes, dictionary);
  assert.deepEqual((await codec.decode(exact, {payloadOnly:true})).bytes, plain);
  await assert.rejects(() => codec.encode(dictionary, {gzip128:"false"}), /boolean/);
  await assert.rejects(() => codec.encode(dictionary, {gzip128:true, payloadOnly:true}), /original/);
  const damaged = exact.slice();
  damaged[5] = 5;
  await assert.rejects(() => codec.decode(damaged), /level/);
  damaged[5] = 6;
  damaged[24] ^= 1;
  damaged.set(await digest(concatBytes(damaged.subarray(0,56), damaged.subarray(88))), 56);
  await assert.rejects(() => codec.decode(damaged), /Recovered bytes/);
  const extracted = await codec.decode(damaged, {payloadOnly:true});
  assert(!extracted.sourceVerified && equalBytes(extracted.bytes, plain));
  const trials = [new Uint8Array(0), new Uint8Array([0,2,3,7]), new Uint8Array(500).fill(1),
    ...[1,6,9].map(level => new Uint8Array(zlib.gzipSync(file, {level})))];
  for (const x of trials) {
    const enc = await codec.roundtrip(x);
    assert.deepEqual((await codec.decode(enc.bytes)).bytes, x);
    if (isGzip(x)) {
      const explicit = await codec.roundtrip(x, { payloadOnly: true });
      assert.deepEqual((await codec.decode(explicit.bytes)).bytes, file);
      assert([0,3].includes(enc.profile.kind));
    }
  }
  for (const level of [1,6,9]) {
    const z = read(path.join(bin, "sample-"+level+".gz"));
    const enc = await codec.roundtrip(z);
    assert.equal(enc.profile.kind, 3);
    assert.deepEqual(enc.bytes,read(path.join(bin,"sample-"+level+".rxp")));
  }
  for (const kind of [2,4]) {
    const zfile = path.join(bin, "go-" + kind + ".gz");
    if (!fs.existsSync(zfile)) {console.log("Optional helper fixture absent:",kind);continue;}
    const source = read(zfile);
    const enc = await codec.roundtrip(source);
    assert.equal(enc.profile.kind, kind);
    assert.deepEqual(enc.bytes,read(path.join(bin, "go-" + kind + ".rxp")));
    assert.deepEqual((await codec.decode(enc.bytes)).bytes,source);
    console.log("Matched reference for",enc.profile.recipe);
  }
  if (fs.existsSync(path.join(bin, "classic.gz"))) {
    const source = read(path.join(bin, "classic.gz"));
    const enc = await codec.roundtrip(source);
    assert.equal(enc.profile.kind, 5);
    assert.deepEqual(enc.bytes,read(path.join(bin, "classic.rxp")));
    assert.deepEqual((await codec.decode(enc.bytes)).bytes,source);
    console.log("Matched reference for",enc.profile.recipe);
  }
  for (let mode = 0; mode < 130; mode++) {
    const arc = await codec.roundtrip(file, {mode});
    assert.equal(arc.profile.mode, mode);
    assert.equal(arc.profile.originalHash, sha(file));
  }
  for (const pos of [0,4,6,22,47,63,88,102,207,archived.length - 1]) {
    const copy = archived.slice();
    copy[pos] ^= 128;
    await assert.rejects(() => codec.decode(copy));
  }
  await assert.rejects(() => codec.decode(archived.slice(0, -1)));
  await assert.rejects(() => codec.decode(concatBytes(archived, new Uint8Array(1))));
  await assert.rejects(() => codec.roundtrip(file, {mode: 130}));
  console.log("Integrated WebAssembly tests passed. Python fixture, 130 modes, gzip, literal and 12 damage cases.");
  if (!process.argv[2]) return;
  const inputs = JSON.parse(fs.readFileSync(path.join(root, "studies/development/inputs.json"), "utf8"));
  const linux = JSON.parse(fs.readFileSync(path.join(root,"studies/portability/linux.json"),"utf8"));
  const result = [];
  for (const row of inputs) {
    const fname = row.url.split("/").pop();
    const z = read(path.join(process.argv[2], fname));
    assert.equal(sha(z), row.source_sha256);
    // Compare to archived version 0.2 receipts in the original mode.
    const enc = await codec.roundtrip(z, {mode: 127});
    const inner = await codec.decode(enc.bytes, {payloadOnly:true});
    assert.equal(sha(inner.bytes), row.crx_sha256);
    assert.equal(enc.profile.kind, 2);
    const restored = await codec.decode(enc.bytes);
    assert.deepEqual(restored.bytes, z);
    const reference = path.join(root, "build/cross", fname.slice(0,9) + "-linux.rxp");
    const same = sha(enc.bytes) === linux.find(v => v.station === fname.slice(0,9)).archive_sha256;
    assert.equal(same, true);
    if(fs.existsSync(reference)) assert(equalBytes(enc.bytes,read(reference)));
    const evidence = { site: fname.slice(0,4), original_sha256: sha(z), payload_sha256: sha(inner.bytes),
      archive_bytes: enc.bytes.length, archive_sha256: sha(enc.bytes), verified: true, exact_reference_match: same };
    result.push(evidence);
    console.log(evidence.site, evidence.archive_bytes, evidence.archive_sha256, same);
  }
  fs.writeFileSync(path.join(bin, "web_roundtrips.json"), JSON.stringify(result,null,2)+"\n");
}
check().catch(err => { console.error(err); process.exitCode = 1; });
