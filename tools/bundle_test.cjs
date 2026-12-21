/* Run the exact embedded worker inside Node without a browser or a network.
   Use only on freshly built project files. All test inputs are local. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { Worker } = require("node:worker_threads");
const assert = require("node:assert/strict");
const bin=path.resolve(__dirname,"../build/web");
const expected=path.resolve(__dirname,"../tests/expected");
const source=fs.readFileSync(process.argv[2] || path.join(bin,"RinexPress.html"),"utf8");

function embedded(id) {
  const pos = source.indexOf('<script id="'+id+'"');
  assert(pos>=0);
  const a=source.indexOf(">",pos)+1;
  return source.slice(a,source.indexOf("</script>",a));
}
const engine = embedded("workerSource");
const workerCode = 'const { parentPort } = require("node:worker_threads");globalThis.self=globalThis;\n' +
  'globalThis.postMessage = (data,options)=>parentPort.postMessage(data,options);\n' +
  engine + '\nparentPort.on("message", data=>{self.onmessage({data});});';
function trial(buf,open=false,payloadOnly=false,gzip128=false) {
  return new Promise((resolve,reject)=>{
    const task = new Worker(workerCode,{eval:true});
    const timer=setTimeout(()=>{ task.terminate();reject(new Error("worker timeout")); }, 90000);
    function done(){clearTimeout(timer);task.terminate();}
    task.on("error", err=>{done();reject(err);});
    task.on("message", message=>{
      if(message.type==="progress")return;
      done();
      if(message.type==="result")resolve({...message,bytes:Buffer.from(message.buffer)});
      else reject(new Error(message.error || "unexpected worker result"));
    });
    const data=new Uint8Array(buf);
    task.postMessage({input:data.buffer,open,payloadOnly,gzip128},[data.buffer]);
  });
}
async function run(){
  assert(!source.includes('id="damage"')&&!source.includes('id="recover"'));
  assert(source.includes("connect-src 'none'"));
  assert(!/<script[^>]+src\s*=|<link[^>]+href\s*=|<img[^>]+src\s*=/i.test(source));
  const demo=Buffer.from(embedded("demoData"),"base64");
  assert.deepEqual(demo,fs.readFileSync(path.resolve(__dirname,"../examples/observations/short.crx.gz")));
  const size=source.match(/data-size="true">\s*([0-9,]+)<\/strong>/);
  assert(size&&Number(size[1].replaceAll(",",""))===Buffer.byteLength(source));
  for (const credit of ["The Emscripten Authors","Zig contributors","Nuxi","klauspost","Go 1.26.12","zlib 1.3.2"])assert(source.includes(credit),credit);
  const zipped=await trial(demo);
  assert(zipped.sourceVerified);
  assert.deepEqual(zipped.bytes,fs.readFileSync(path.join(expected,"sample-6.rxp")));
  const z=await trial(zipped.bytes,true);
  assert.deepEqual(z.bytes,demo);
  assert.equal(z.profile.resultHash,zipped.profile.originalHash);
  const inner=await trial(zipped.bytes,true,true);
  assert(!inner.sourceVerified);
  assert.deepEqual(inner.bytes,fs.readFileSync(path.join(expected,"sample.crx")));
  const payload=await trial(demo,false,true);
  const raw=await trial(inner.bytes,false,false);
  assert.deepEqual(payload.bytes,raw.bytes);
  const restored=await trial(payload.bytes,true,false);
  assert.deepEqual(restored.bytes,inner.bytes);
  const bad=zipped.bytes.slice();
  bad[100]^=1;
  await assert.rejects(trial(bad,true),/mismatch/);
  const source128=Buffer.from(embedded("dictionaryData"),"base64");
  assert.deepEqual(source128,fs.readFileSync(path.resolve(__dirname,"../examples/observations/long.crx.gz")));
  const copy128=await trial(source128);
  assert.equal(copy128.bytes[4],0);
  assert.deepEqual((await trial(copy128.bytes,true)).bytes,source128);
  const opted=await trial(source128,false,false,true);
  assert.equal(opted.bytes[4],8);
  assert.deepEqual(opted.bytes,fs.readFileSync(path.join(expected,"dictionary.rxp")));
  assert.deepEqual((await trial(opted.bytes,true)).bytes,source128);
  await assert.rejects(trial(source128,false,true,true),/exact original/);
  await assert.rejects(trial(source128,false,false,"yes"),/boolean/);
  console.log("Recipe 8 opt-in, compatibility, conflicts and exact byte comparison passed.");
  const study=JSON.parse(embedded("studyData"));
  console.log("Bundled worker passed exact, payload-only, recovery and damage checks.",
     demo.length,"->",z.profile.archiveBytes,"->",z.bytes.length,"bytes.");
  console.log("Study rows",study?.rows?.length ?? 0);
  if(process.argv[3]){
    const f=fs.readFileSync(process.argv[3]);
    const packed=await trial(f);
    const copy=await trial(packed.bytes,true);
    assert.deepEqual(f,copy.bytes);
    const digest=crypto.createHash("sha256").update(packed.bytes).digest("hex");
    console.log("Real record",packed.profile.recipe,f.length,"->",packed.bytes.length,digest);
  }
}
run().catch(e=>{console.error(e.message.slice(0,400));process.exitCode=1;});
