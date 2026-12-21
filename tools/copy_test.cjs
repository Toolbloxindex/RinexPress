/* Synthetic functional and negative tests of the exact-copy command. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const assert = require("node:assert/strict");
const {execute,app,embedded,indexOf,hash} = require("./copy.cjs");
const base = path.resolve(__dirname, "../build");
const fixture = name => fs.readFileSync(name==="dictionary.gz"
  ? path.resolve(__dirname,"../examples/observations/long.crx.gz")
  : path.resolve(__dirname,"../tests/expected",name));

async function test(root) {
  function local(folder) {
    return path.join(root,folder);
  }
  function create(folder) {
    const dir = local(folder);
    fs.mkdirSync(dir);
    return dir;
  }
  const input = create("input");
  const sample = Buffer.from(embedded(app(),"demoData"),"base64");
  const exact = fixture("sample.crx");
  assert.deepEqual(zlib.gunzipSync(sample),exact);
  const unknown = zlib.gzipSync(exact,{level:0});
  for (const [file,bytes] of [["A.crx.gz",sample],["B.crx.gz",unknown],["C.CRX",exact]]) {
    fs.writeFileSync(path.join(input,file),bytes);
  }
  const dictSrc = create("dict-input");
  const dictBytes = fixture("dictionary.gz");
  fs.writeFileSync(path.join(dictSrc,"lab.crx.gz"),dictBytes);
  await assert.rejects(execute(["prepare",dictSrc,local("dict-oops"),"--guess"]),/usage/);
  const legacy = await execute(["prepare",dictSrc,local("dict-legacy")]);
  assert.equal(legacy.originals,1);
  const trial = await execute(["prepare",dictSrc,local("dict-new"),"--gzip128"]);
  assert.equal(trial.originals,0);
  const entry = indexOf(local("dict-new"),trial.indexSHA256).records[0];
  assert.equal(entry.objectSHA256,hash(fixture("dictionary.rxp")));
  assert.equal(entry.recipe,"gzip-128k");
  await execute(["restore",local("dict-new"),local("dict-restored"),trial.indexSHA256]);
  assert.deepEqual(fs.readFileSync(local("dict-restored/lab.crx.gz")),dictBytes);
  console.log("PASS  Recipe 8 requires explicit selection and restores exactly.");
  const dest = local("packet");
  await assert.rejects(execute(["prepare",input,path.join(input,"nested")]),/outside/);
  const stats = await execute(["prepare",input,dest]);
  assert.equal(stats.files,3);
  assert.equal(stats.originals,1,"unsupported writer");
  const {records} = indexOf(dest,stats.indexSHA256);
  assert.equal(records[0].objectSHA256,hash(fixture("sample-6.rxp")));
  assert.equal(records[1].kind,"original");
  assert.equal(records[1].objectSHA256,hash(unknown));
  assert.equal(stats.packetBytes,fs.readdirSync(dest).reduce((n,f)=>n+fs.statSync(path.join(dest,f)).size,0));
  const recovered = local("recovered");
  await execute(["restore",dest,recovered,stats.indexSHA256]);
  await execute(["check",dest,input]);
  for (const file of fs.readdirSync(input)) {
    assert.deepEqual(fs.readFileSync(path.join(recovered,file)),fs.readFileSync(path.join(input,file)));
  }
  await assert.rejects(execute(["prepare",input,dest]),/EEXIST/);
  await assert.rejects(execute(["restore",dest,recovered]),/EEXIST/);
  await assert.rejects(execute(["check",dest,input,"0".repeat(64)]),/digest/);
  const held = fs.readFileSync(path.join(input,"A.crx.gz"));
  const broken = create("bad-input");
  fs.writeFileSync(path.join(broken,"BROKEN.crx.gz"),held.subarray(0,40));
  await assert.rejects(execute(["prepare",broken,local("bad-out")]));
  assert(!fs.existsSync(local("bad-out/index.sha256")));
  const wrong = create("unrecognized");
  fs.writeFileSync(path.join(wrong,"report.txt"),"unexpected");
  await assert.rejects(execute(["prepare",wrong,local("unused")]),/filenames/);
  const absent = create("absent");
  for (const name of fs.readdirSync(dest)) {
    if(name !== "000001.original") fs.copyFileSync(path.join(dest,name),path.join(absent,name));
  }
  await assert.rejects(execute(["restore",absent,local("missing")]),/ENOENT/);
  const altered = path.join(dest,"000000.rxp");
  const object = fs.readFileSync(altered);
  object[96] ^= 1;
  fs.writeFileSync(altered,object);
  await assert.rejects(execute(["restore",dest,local("bitflip")]),/checksum/);
  assert.deepEqual(fs.readdirSync(local("bitflip")),[]);
  const list = path.join(dest,"index.json");
  const info = JSON.parse(fs.readFileSync(list));
  info.records[1].name = "OTHER.crx.gz";
  fs.writeFileSync(list,JSON.stringify(info));
  await assert.rejects(execute(["restore",dest,local("different")]),/Index checksum/);
  for (const name of ["../invalid.crx","a.CRX.GZ","CON.crx.gz"]) {
    info.records[1].name = name;
    const text = JSON.stringify(info);
    fs.writeFileSync(list,text);
    fs.writeFileSync(path.join(dest,"index.sha256"),hash(text)+"\n");
    assert.throws(()=>indexOf(dest),/target|filenames/);
  }
  assert.deepEqual(held,fs.readFileSync(path.join(input,"A.crx.gz")));
  console.log("PASS  Three exact restorations, raw fallback and packed sample agreement.");
  console.log("PASS  Missing and damaged objects, invalid inputs, names, index and collisions rejected.");
}

fs.mkdirSync(base,{recursive:true});
const temp = fs.mkdtempSync(path.join(base,"copytest-"));
test(temp).catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
  const resolved = fs.realpathSync(temp);
  if (path.dirname(resolved) === fs.realpathSync(base) && path.basename(resolved).startsWith("copytest-")) {
    fs.rmSync(resolved,{recursive:true});
  }
});
