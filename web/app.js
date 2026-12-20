/* File UI. Each operation gets a fresh worker, including a fresh WASM heap. */
"use strict";
const $ = id => document.getElementById(id);
const stationEvidence = JSON.parse($("studyData").textContent);
const hasStudy = !!stationEvidence;
$("navStudy").hidden = !hasStudy;
$("fieldShortcut").hidden = !hasStudy;
$("navDeadline").hidden = !stationEvidence?.relay;

function view() {
  let tab = location.hash.slice(1);
  if (!["archive","guide","study","deadline"].includes(tab) || (tab === "study" && !hasStudy) || (tab === "deadline" && !stationEvidence?.relay)) tab = "archive";
  for (const link of document.querySelectorAll("[data-tab]")) {
    if (link.dataset.tab === tab) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
  for (const section of document.querySelectorAll("[data-page]")) section.hidden = section.dataset.page !== tab;
  if (location.hash !== "#content") window.scrollTo(0,0);
}
view();
window.addEventListener("hashchange",view);

const bytesLabel = n => Number(n).toLocaleString("en-US") + (n === 1 ? " byte" : " bytes");
const msLabel = t => t < 1 ? "<1 ms" : t < 1000 ? Math.round(t) + " ms" : (t/1000).toFixed(2) + " s";
const notify = s => { $("announce").textContent = s; };
const contents = (id, value) => { $(id).textContent = value; };
const max = 48*1024*1024;
const state = { file: null, worker: null, output: null, profile: null, example: false, token: 0 };
const workerUrl = URL.createObjectURL(new Blob([$("workerSource").textContent],{type:"text/javascript"}));
const programName = ["Literal copy", "CRX text", "Go 1.26.12", "zlib", "Go 1.27.5", "Classic gzip", "Parallel gzip", "Klauspost 1.20.4", "128 KiB gzip"];

function buttonText(id, text) { $(id).querySelector("span").textContent = text; }
function wait(title, info, error=false) {
  $("verificationPanel").hidden = $("result").hidden = true;
  $("waiting").hidden = false;
  $("waiting").classList.toggle("error",error);
  $("scope").hidden = true;
  contents("statusTitle", title);
  contents("statusInfo", info);
  notify(title + ". " + info);
}
function options() {
  const has = !!state.file;
  const open = state.open;
  const allow = has && (open || state.gzip);
  if (!allow) $("payload").checked = false;
  $("payload").disabled = !!state.worker || !allow;
  const exactGzip = has && state.gzip && !open && !$("payload").checked;
  if (!exactGzip) $("gzip128").checked = false;
  $("gzip128").disabled = !!state.worker || !exactGzip;
  $("sample128").disabled = !!state.worker;
  $("clear").disabled = !has && !state.worker;
  $("go").disabled = !has;
  $("go").hidden = !!state.worker;
  $("cancel").hidden = !state.worker;
  $("waiting").classList.toggle("working", !!state.worker);
  buttonText("go",open ? "Restore & verify" : "Pack & verify");
  contents("choiceHelp", $("payload").checked ?
    (open ? "Extract the inner file without recreating gzip." : "The gzip wrapper will be discarded.") :
    open ? "Off restores the original file from the archive." : has && !state.gzip ?
      "This file is already unwrapped." : "Off preserves the exact download, including gzip.");
}
function terminate() {
  state.token++;
  if (state.worker) state.worker.terminate();
  state.worker = null;
  options();
}
function resetResult() {
  state.output = state.profile = null;
  $("verificationPanel").open = false;
}
function clearFile() {
  terminate();
  resetResult();
  state.example = state.open = state.gzip = false;
  state.file = null;
  $("payload").checked = false;
  $("filename").removeAttribute("title");
  contents("filename","No file selected");
  contents("filedesc","Choose a file or run the example.");
  options();
  wait("Ready for a file","Open a Compact RINEX observation file or an RXP1 archive. Processing stays in this browser.");
}
function fail(reason) {
  terminate();
  resetResult();
  wait("No output created", reason || "The local operation could not finish.", true);
}
function download(data,name,type="application/octet-stream") {
  const a=document.createElement("a");
  const url=URL.createObjectURL(data instanceof Blob ? data : new Blob([data],{type}));
  a.href=url;
  a.download=name.replace(/[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]/g, "_");
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function saveName() {
  let name = state.file.name;
  if (!state.open) {
    if ($("payload").checked) name = name.replace(/\.gz$/i,"");
    return name+".rxp";
  }
  name = name.replace(/\.rxp$/i,"").replace(/(\.crx)?\.gz$/i,"").replace(/\.crx$/i,"");
  const gz = state.output[0]===31 && state.output[1]===139;
  return (name || "station")+".restored.crx"+(gz ? ".gz" : "");
}
function showStats(p,sourceVerified) {
  const opening = state.open;
  const partial = $("payload").checked;
  const verifiedOriginal = !partial || (opening && p.kind === 1);
  const bytes = p.originalBytes, size = p.archiveBytes;
  const savings = bytes - size, percent = Math.abs(savings)*100/Math.max(1,bytes);
  const basis = opening ? (verifiedOriginal ? "Original" : "Original in header") : (partial ? "CRX payload" : "Original");
  contents("resultTitle",opening ? "Restored file" : "Archive size");
  contents("verification", opening ? (sourceVerified ? "Checksum verified" : "Payload verified") : partial ? "Payload verified" : "Byte match");
  contents("percent", bytes ? (percent>0 && percent<0.05 ? "<0.1" : percent.toFixed(1))+"%" : "88 B");
  contents("smaller",savings>0 ? "smaller" : savings<0 ? "larger" : "same size");
  contents("sizeNote",opening ? bytesLabel(p.resultBytes)+" recovered" : savings>0 ?
    bytesLabel(savings)+" saved"+(partial?" against CRX text":" against the original") :
    bytesLabel(-savings)+" of extra framing");
  contents("firstLabel",basis);
  contents("before",bytesLabel(bytes));
  contents("after",bytesLabel(size));
  $("firstBar").style.width=(100*bytes/Math.max(bytes,size,1))+"%";
  $("lastBar").style.width=(100*size/Math.max(bytes,size,1))+"%";
  contents("recipe",programName[p.kind]+(p.level ? " · "+p.level : ""));
  contents("timeLabel",opening ? "Output" : "Pack");
  contents("packTime",opening ? (state.output[0]===31 && state.output[1]===139 ? "CRX.GZ" : "CRX") : msLabel(p.encodeMs));
  contents("decodeTime",msLabel(p.decodeMs));
  buttonText("save", opening ? "Save restored file" : "Save archive");
  $("exampleFile").hidden = !state.example;
  const info=[];
  if (state.example==="dictionary") info.push("Synthetic data with 700 epochs. Switch the optional writer off and pack again to compare.");
  else if (state.example) info.push("Synthetic example with four satellites and 240 epochs. See the field results for measured station files.");
  if (!p.kind) info.push("Literal copy. A matching, smaller encoding was unavailable. The 88-byte archive header adds space.");
  if (p.kind===8 && !opening) info.push("Recipe 8 requires a v0.6 receiver.");
  if (partial) info.push(opening ? "Only the extracted payload is being saved." : "This archive keeps only the uncompressed CRX. The original gzip wrapper is absent.");
  if (opening && !sourceVerified) info.push("The outer header records the original size. The gzip file was not recreated or checked.");
  if (state.example===true && !hasStudy) info[0] = "Synthetic example with four satellites and 240 epochs. Its size illustrates this file only.";
  $("scope").hidden = !info.length;
  contents("scopeText",info.join(" "));
  $("scope").classList.toggle("attention",partial || !p.kind || p.kind===8);
  $("waiting").hidden = true;
  $("result").hidden = false;
  const h = opening ? p.resultHash : p.originalHash;
  contents("summaryHash","SHA-256 · "+h.slice(0,8)+"…"+h.slice(-6));
  contents("originalHash",h);
  contents("archiveHash",p.archiveHash);
  contents("hashLabel",opening?"Saved output SHA-256":partial?"CRX payload SHA-256":"Original SHA-256");
  contents("verifyTitle",opening ? "Restoration checks" : "Byte comparison");
  contents("verifyDetail", opening ?
    (sourceVerified ? "The archive and restored file passed their recorded length and SHA-256 checks." :
    "The archive and inner CRX passed their checks. Restoring the outer gzip file was skipped.") :
    "The worker decoded the new archive and compared each restored byte with "+(partial ? "the uncompressed CRX payload." : "the complete input file."));
  const list=$("parts");
  list.replaceChildren();
  for (const [label,n] of [["Framing and retained header",p.headerBytes],["Literal content",p.kind ? undefined : p.originalBytes],
    ["Compressed layout",p.layout],["Prediction symbols",p.symbols],["Remaining bits",p.suffix]]) {
    if (n===undefined) continue;
    const r=document.createElement("div"), key=document.createElement("span"), value=document.createElement("span");
    r.className="row";
    value.className="val";
    key.textContent=label;
    value.textContent=bytesLabel(n);
    r.append(key,value);
    list.append(r);
  }
  $("verificationPanel").hidden=false;
  notify($("verification").textContent+". "+$("sizeNote").textContent+". File ready to save.");
}

async function start() {
  terminate();
  resetResult();
  if (!state.file) return;
  const token=state.token, open=state.open, payloadOnly=$("payload").checked, gzip128=$("gzip128").checked;
  wait("Preparing file","The browser checks the result before enabling download.");
  try {
    const worker=new Worker(workerUrl);
    state.worker=worker;
    options();
    worker.onerror = event => {
      event.preventDefault();
      if (token===state.token) fail("The browser could not run the local worker. Try a current desktop browser or use the CLI.");
    };
    worker.onmessage = ({ data }) => {
      if (token!==state.token) return;
      if (data.type==="progress") { contents("statusTitle",data.name); return; }
      if (data.type==="failed") { fail(data.error); return; }
      terminate();
      state.output=new Uint8Array(data.buffer);
      state.profile={...data.profile,sourceVerified:data.sourceVerified,payloadOnly,gzip128,operation:open?"restore":"pack"};
      showStats(state.profile,data.sourceVerified);
    };
    const input=await state.file.arrayBuffer();
    if (token===state.token) worker.postMessage({input,open,payloadOnly,gzip128}, [input]);
  } catch(e) { if (token===state.token) fail(e.message); }
}

async function selectFile(file,example=false) {
  if (!file) return;
  clearFile();
  const token = state.token;
  try {
    const ext=file.name.toLowerCase();
    if (!/\.(crx|gz|rxp)$/.test(ext)) throw new Error("Choose a .crx, .crx.gz or .rxp file.");
    const open=ext.endsWith(".rxp");
    if (file.size>max+(open?88:0)) throw new Error("The browser limit is 48 MiB. Use the command line for larger inputs.");
    if (!file.size) throw new Error("The selected file is empty.");
    const prefix=new Uint8Array(await file.slice(0,100).arrayBuffer());
    if (token!==state.token) return;
    const gzip=prefix[0]===31 && prefix[1]===139;
    const magic=prefix[0]===82 && prefix[1]===88 && prefix[2]===80 && prefix[3]===49;
    if (open !== magic) throw new Error("The extension does not match the archive header. Check the original file.");
    if (!open && ext.endsWith(".gz") && !gzip) throw new Error("The selected file lacks a gzip header.");
    if (!open && !gzip && !(new TextDecoder()).decode(prefix).includes("CRINEX")) throw new Error("Expected a Compact RINEX file.");
    Object.assign(state,{file,example,open,gzip});
    $("gzip128").checked = example==="dictionary";
    contents("filename",file.name);
    $("filename").title=file.name;
    contents("filedesc",(example?"Synthetic example":open?"RXP1 archive":gzip?"Gzip file":"Compact RINEX")+" · "+bytesLabel(file.size));
    options();
    if (example) await start();
    else wait(open ? "Ready to restore" : "Ready to pack",open ? "Restore and verify the archive before saving a new file." :
      "Check the recovery setting and select Pack & verify. Your input will stay unchanged.");
  } catch(e) { if (token===state.token) fail(e.message); }
}
function example() {
  const buf=Uint8Array.from(atob($("demoData").textContent), c=>c.charCodeAt(0));
  selectFile(new File([buf],"example.crx.gz",{type:"application/gzip"}),true);
}
$("sample128").onclick=()=>{
  const buf=Uint8Array.from(atob($("dictionaryData").textContent),c=>c.charCodeAt(0));
  selectFile(new File([buf],"dictionary.crx.gz",{type:"application/gzip"}),"dictionary");
};
for (const id of ["payload","gzip128"]) $(id).addEventListener("change",()=>{
  resetResult();
  options();
  wait("Recovery setting changed","Run the operation again to create a fresh verified copy.");
});
$("sample").onclick=example;
$("clear").onclick=clearFile;
$("go").onclick=start;
$("cancel").onclick=()=>{ terminate();resetResult();wait("Stopped","No output created."); };
$("save").onclick=()=>{ if(state.output)download(state.output,saveName()); };
$("receipt").onclick=()=>{ if(state.profile)download(JSON.stringify(state.profile,null,2)+"\n",saveName()+".json","application/json"); };
$("exampleFile").onclick=()=>{ if(state.example)download(state.file,state.file.name); };
$("drop").onclick=()=>$("choose").click();
$("choose").onchange=e=>{selectFile(e.target.files[0]);e.target.value="";};
for(const name of ["dragover","drop"]) window.addEventListener(name,e=>e.preventDefault());
for(const name of ["dragenter","dragover"]) $("drop").addEventListener(name,e=>{
  e.preventDefault();e.dataTransfer.dropEffect="copy";$("drop").classList.add("drag");
});
$("drop").ondragleave=()=>$("drop").classList.remove("drag");
$("drop").ondrop=e=>{
  e.preventDefault();
  $("drop").classList.remove("drag");
  if(e.dataTransfer?.files?.length!==1){ clearFile();fail("Choose one file at a time.");return; }
  selectFile(e.dataTransfer.files[0]);
};
window.addEventListener("pagehide",e=>{
  if(!e.persisted){ terminate();URL.revokeObjectURL(workerUrl); }
});
example();
