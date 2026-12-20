/* A portable second copy for trusted, flat CRX directories. No npm dependencies.
 * Only run from a trusted source tree. No code is loaded from a packet. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { Worker } = require("node:worker_threads");
const { performance } = require("node:perf_hooks");
const ROOT = path.resolve(__dirname, "..");
const MAX = 48 * 1024 * 1024;
const MAX_INDEX = 32 * 1024 * 1024;
const LIMIT = 50000;
const FORM = "RinexPress-copy-1";
const hash = data => crypto.createHash("sha256").update(data).digest("hex");
const isDigest = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);

function need(ok, message) {
  if (!ok) throw new Error(message);
}
function directory(where) {
  need(fs.lstatSync(where).isDirectory(), "Expected an ordinary directory.");
}
function read(file, limit) {
  const stat = fs.lstatSync(file);
  need(stat.isFile() && stat.size <= limit, "Expected a regular file within the size limit.");
  const data = fs.readFileSync(file);
  need(data.length === stat.size, "File size changed during the operation.");
  return data;
}
function write(file, data) {
  fs.writeFileSync(file, data, {flag:"wx",mode:0o600});
  need(read(file,data.length).equals(data), "Read-back check failed.");
}
function checkName(file) {
  need(typeof file === "string" && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,192}\.crx(?:\.gz)?$/i.test(file)
    && !/^(?:AUX|CON|PRN|NUL|COM[1-9]|LPT[1-9])\./i.test(file),
    "Use portable station filenames ending in .crx or .crx.gz.");
}
function objName(id, kind) {
  return String(id).padStart(6,"0") + (kind === "original" ? ".original" : ".rxp");
}
function sourceNames(input) {
  directory(input);
  const names = fs.readdirSync(input).sort();
  need(names.length && names.length <= LIMIT,"Provide 1 to 50,000 station files.");
  const seen = new Set();
  for (const name of names) {
    checkName(name);
    need(!seen.has(name.toLowerCase()), "Duplicate name ignoring case.");
    seen.add(name.toLowerCase());
    const st = fs.lstatSync(path.join(input,name));
    need(st.isFile() && st.size > 0 && st.size <= MAX,"Expected nonempty files up to 48 MiB.");
  }
  return names;
}
function app() {
  const release = path.join(ROOT,"RinexPress.html");
  const file = fs.existsSync(release) ? release : path.join(ROOT,"build/web/RinexPress.html");
  const bytes = read(file, 64 * 1024 * 1024);
  const manifest = path.join(ROOT,"MANIFEST.sha256");
  if (fs.existsSync(manifest)) {
    const lines = read(manifest, MAX_INDEX).toString().split("\n");
    need(lines.includes(hash(bytes)+"  RinexPress.html"), "Bundled application checksum differs.");
  }
  return bytes.toString("utf8");
}
function embedded(page, id) {
  const tag = '<script id="' + id + '"';
  const start = page.indexOf(tag);
  const a = page.indexOf(">",start) + 1;
  const b = page.indexOf("</script>",a);
  need(start >= 0 && start === page.lastIndexOf(tag) && b > a, "Missing application asset.");
  return page.slice(a,b);
}
let code;
function workerCode() {
  if (!code) {
    code = 'const { parentPort } = require("node:worker_threads"); globalThis.self = globalThis;\n'
      + 'globalThis.postMessage = (data,options)=>parentPort.postMessage(data,options);\n'
      + embedded(app(),"workerSource")
      + '\nparentPort.on("message", data=>{ self.onmessage({data}); });';
  }
  return code;
}
async function transcode(bytes, open, gzip128 = false) {
  const worker = new Worker(workerCode(), {eval:true});
  let timer;
  try {
    const result = await new Promise((resolve,reject) => {
      timer = setTimeout(()=>reject(new Error("Local engine timeout.")), 300000);
      worker.once("error",reject);
      worker.once("exit",()=>reject(new Error("Local engine exited early.")));
      worker.on("message",m=>{
        if (m.type === "progress") return;
        if (m.type === "result" && m.sourceVerified) resolve(m);
        else reject(new Error(m.error || "Verification failed."));
      });
      const data = new Uint8Array(bytes);
      worker.postMessage({input:data.buffer,open,payloadOnly:false,gzip128},[data.buffer]);
    });
    const data = Buffer.from(result.buffer);
    const digest = open ? result.profile.originalHash : result.profile.archiveHash;
    need(isDigest(digest) && hash(data) === digest, "Engine output hash differs.");
    const before = open ? result.profile.archiveHash : result.profile.originalHash;
    need(hash(bytes) === before, "Engine input hash differs.");
    return {data,recipe:result.profile.recipe};
  } finally {
    clearTimeout(timer);
    await worker.terminate();
  }
}
function requireDistinct(input, dest) {
  if (dest === undefined) return;
  const source = fs.realpathSync(input);
  const parent = fs.realpathSync(path.dirname(dest));
  const relative = path.relative(source,parent);
  need(relative === ".." || relative.startsWith(".."+path.sep) || path.isAbsolute(relative),
    "Choose a destination outside the source directory.");
  fs.mkdirSync(dest,{mode:0o700});
}
function finish(action, start, records, digest, overhead) {
  const source = records.reduce((s,r)=>s+r.bytes,0);
  const packed = records.reduce((s,r)=>s+r.stored,overhead);
  const originals = records.filter(r=>r.kind==="original").length;
  return {action,files:records.length,packed:records.length-originals,originals,
    sourceBytes:source,packetBytes:packed,metadataBytes:overhead,
    savedBytes:source-packed,seconds:(performance.now()-start)/1000,indexSHA256:digest};
}
async function prepare(input,dest,gzip128) {
  const start = performance.now();
  const names = sourceNames(input);
  workerCode();
  requireDistinct(input,dest);
  const records = [];
  for (const name of names) {
    const f = path.join(input,name);
    const bytes = read(f,MAX);
    const encoded = await transcode(bytes,false,gzip128);
    const keep = encoded.data.length >= bytes.length;
    const saved = keep ? bytes : encoded.data;
    const kind = keep ? "original" : "rxp";
    need(bytes.equals(read(f,MAX)), "Source changed while packing.");
    write(path.join(dest,objName(records.length,kind)),saved);
    records.push({name,kind,bytes:bytes.length,sha256:hash(bytes),stored:saved.length,
                  objectSHA256:hash(saved),recipe:keep ? null : encoded.recipe});
  }
  const index = Buffer.from(JSON.stringify({format:FORM,records})+"\n");
  need(index.length <= MAX_INDEX,"Index is too large.");
  const digest = hash(index);
  write(path.join(dest,"index.json"),index);
  write(path.join(dest,"index.sha256"),Buffer.from(digest+"\n"));
  return finish("prepare",start,records,digest,index.length+65);
}
function indexOf(input,pin) {
  directory(input);
  const sig = read(path.join(input,"index.sha256"),65);
  const index = read(path.join(input,"index.json"),MAX_INDEX);
  const digest = hash(index);
  need(sig.equals(Buffer.from(digest+"\n")), "Index checksum differs.");
  if (pin !== undefined) need(isDigest(pin) && digest === pin, "Independent index digest differs.");
  const {format,records} = JSON.parse(index);
  need(format === FORM && Array.isArray(records) && records.length > 0 && records.length <= LIMIT,
    "Invalid copy index.");
  const names = new Set();
  const expected = new Set(["index.json","index.sha256"]);
  for (const [i,r] of records.entries()) {
    checkName(r.name);
    need(!names.has(r.name.toLowerCase()), "Duplicate target in index.");
    names.add(r.name.toLowerCase());
    need([r.bytes,r.stored].every(n=>Number.isSafeInteger(n) && n > 0 && n <= MAX)
      && isDigest(r.sha256) && isDigest(r.objectSHA256), "Invalid size or digest.");
    need((r.kind === "original" && r.sha256 === r.objectSHA256 && r.stored === r.bytes && r.recipe === null)
      || (r.kind === "rxp" && r.stored < r.bytes && typeof r.recipe === "string"),
      "Invalid copy policy.");
    const name = objName(i,r.kind);
    const st = fs.lstatSync(path.join(input,name));
    need(st.isFile() && st.size === r.stored, "Object size differs.");
    expected.add(name);
  }
  need(fs.readdirSync(input).every(n=>expected.has(n)), "Unlisted file in packet.");
  return {records,digest,overhead:index.length+sig.length};
}
async function recover(input,dest,against,pin) {
  const start = performance.now();
  const {records,digest,overhead} = indexOf(input,pin);
  if (against !== undefined) {
    const names = sourceNames(against);
    need(names.length === records.length && names.every((n,i)=>records[i].name===n),
         "Original directory membership differs.");
  }
  requireDistinct(input,dest);
  for (const [i,r] of records.entries()) {
    const saved = read(path.join(input,objName(i,r.kind)),MAX);
    need(hash(saved) === r.objectSHA256, "Object checksum differs at record "+i+".");
    let bytes = saved;
    if (r.kind === "rxp") {
      const decoded = await transcode(saved,true);
      need(decoded.recipe === r.recipe, "Recipe differs.");
      bytes = decoded.data;
    }
    need(bytes.length === r.bytes && hash(bytes) === r.sha256, "Original checksum differs.");
    if (against !== undefined) {
      need(bytes.equals(read(path.join(against,r.name),MAX)), "Original file differs.");
    }
    if (dest !== undefined) write(path.join(dest,r.name),bytes);
  }
  return finish(dest === undefined ? "check" : "restore",start,records,digest,overhead);
}
async function execute(args) {
  need(Number(process.versions.node.split(".")[0]) >= 22, "Use Node.js 22 or later.");
  const [action,input,output,pin] = args;
  need((action === "prepare" && (args.length === 3 || (args.length===4 && pin==="--gzip128"))) ||
       (["restore","check"].includes(action) && [3,4].includes(args.length)),
    "Run node tools/copy.cjs --help for usage.");
  if (action === "prepare") return prepare(input,output,pin==="--gzip128");
  if (action === "restore") return recover(input,output,undefined,pin);
  return recover(input,undefined,output,pin);
}

if (require.main === module) {
  if (process.argv[2] === "--help") {
    console.log("Prepare a verified second copy. Use trusted files and keep the originals.\n"
      +"  node tools/copy.cjs prepare originals packet [--gzip128]\n"
      +"  Use --gzip128 only with an agreed v0.6 receiver supporting recipe 8.\n"
      +"  node tools/copy.cjs check packet originals [index-sha256]\n"
      +"  node tools/copy.cjs restore packet restored [index-sha256]\n"
      +"Use new destination folders. See docs/copy.md for limits and recovery.");
  } else {
    execute(process.argv.slice(2)).then(r=>console.log(JSON.stringify(r,null,2)))
      .catch(e=>{console.error("Copy failed. Keep the originals and treat any new output as incomplete.\n"+e.message);
                 process.exitCode=2;});
  }
}
module.exports = {execute,app,embedded,indexOf,hash};
