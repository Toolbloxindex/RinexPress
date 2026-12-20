/* Pure data operations are shared with the independent UI regression tests. */
"use strict";

const Evidence = (() => {
  const sources = {
    all:"All European files", BKG:"BKG · Global", GA:"Geoscience Australia",
    RBMC:"RBMC · Brazil", ERGNSS:"ERGNSS · Spain", NSGI:"NSGI · Netherlands", IGN:"IGN · France",
    "BKG-daily":"BKG · Daily", "BKG-1Hz":"BKG · 1 Hz","NSGI-daily":"NSGI · Daily","IGN-hourly":"IGN · Hourly"
  };
  const names = {scan:"SRNX scan",srnx:"SRNX default",zstd9:"Zstd 9",zstd19:"Zstd 19",xz6:"XZ 6",
    gzip9:"gzip 9",brotli9:"Brotli 9",published:"Original download"};
  const recipes = {"stored":"Literal copy","gzip-go-1.26.12":"Go 1.26.12","gzip-go-1.27.5":"Go 1.27.5",
    "gzip-classic-32k":"Classic gzip","gzip-zlib":"zlib","gzip-parallel-1m":"Parallel gzip","gzip-kp-1.20.4":"Klauspost 1.20.4"};
  const pct = x => x == null ? "—" : (x < 0 ? "−" : "") +
    (Math.abs(x)>0 && Math.abs(x)<0.00005 ? "<0.005" : Math.abs(x*100).toFixed(2)) + "%";
  const size = n => n == null ? "—" : n>=1e6 ? (n/1e6).toFixed(2)+" MB" :
    n>=1e3 ? (n/1e3).toFixed(2)+" kB" : n+" B";
  const method = (r,k) => k==="published"?names.published:
    r[k+"Method"]?r[k+"Method"].split("_").map(m=>names[m]??m).join(" + "):"No valid pair";
  const when = r => new Date(Date.UTC(+r.date.slice(0,4),0,+r.date.slice(4,7))).toISOString().slice(0,10);
  const sum = (rs,k) => rs.reduce((acc,r)=>acc+r[k],0);
  const gain = (r,key,ref) => r[ref]>0 ? (r[ref]-r[key])/r[ref] : null;
  const choose = (rows,trial,group,family="all") => rows.filter(r=>r.trial===trial &&
    (r.group===group||group==="all") && (family==="all"||r.family===family));
  const order = (rows,key,ref) => rows.slice().sort((a,b)=>
    (gain(a,key,ref)??Infinity)-(gain(b,key,ref)??Infinity) || a.site.localeCompare(b.site));
  function describe(rows,key,ref) {
    const paired=order(rows.filter(r=>r[ref]>0),key,ref);
    const n=paired.length, a=sum(paired,key), b=sum(paired,ref);
    const savings=paired.map(r=>gain(r,key,ref));
    const median=n?(savings[(n-1)>>1]+savings[n>>1])/2:null;
    return {paired,n,a,b,savings,median,gross:b?(b-a)/b:null,wins:savings.filter(x=>x>0).length,
      literal:rows.filter(r=>r.recipe==="stored").length,missing:rows.length-n};
  }
  function search(rows,key,ref,q,outcome) {
    const query=q.trim().toUpperCase();
    return order(rows.filter(r=>{
      const v=gain(r,key,ref);
      if(![r.station,r.model,r.date,when(r)].some(s=>s.toUpperCase().includes(query)))return false;
      if(outcome==="unpaired")return !r.paired;
      if(outcome==="literal")return r.recipe==="stored";
      if(outcome==="win")return v!=null && v>0;
      if(outcome==="loss")return v!=null && v<=0;
      return true;
    }),key,ref);
  }
  return {sources,recipes,pct,size,method,when,gain,choose,describe,search};
})();

if (typeof module!=="undefined" && module.exports) module.exports=Evidence;

if(typeof document!=="undefined" && hasStudy) (() => {
  const {sources,recipes,pct,size,method,when,gain,choose,describe,search}=Evidence;
  const {rows,trials}=stationEvidence;
  const trial=$("evTrial"), group=$("evGroup"), family=$("evFamily"), ref=$("evRef");
  const slider=$("evSelect"), query=$("evSearch"), outcome=$("evOutcome"), modal=$("evModal");
  const chart=$("evBars"), perPage=9;
  const trialInfo=()=>trials.find(x=>x.id===trial.value);
  const el=(name,label,css)=>{const a=document.createElement(name);if(label!=null)a.textContent=label;if(css)a.className=css;return a;};
  const choices=(select,pairs)=>select.replaceChildren(...pairs.map(([value,name])=>new Option(name,value)));
  const color=(node,x)=>node.classList.toggle("ev-negative",x!=null&&x<0);
  let current=[], metrics, key="delivery", page=0, selected=null, file=null;
  function refreshGroups() {
    choices(group,Object.keys(trialInfo().groups).map(k=>[k,sources[k]]));
    refreshFamilies();
  }
  function refreshFamilies() {
    const eligible=choose(rows,trial.value,group.value);
    const families=Array.from(new Set(eligible.map(x=>x.family))).sort();
    choices(family,[["all","All receivers"],...families.map(f=>[f,f+" ("+eligible.filter(x=>x.family===f).length+")"])]);
    update();
  }
  function rangeLabel(bounds){return bounds.map(pct).join(" to ");}
  function update() {
    const t=trialInfo(), info=t.groups[group.value], baseline=ref.value, full=key==="delivery";
    current=choose(rows,t.id,group.value,family.value);
    metrics=describe(current,key,baseline);
    const m=metrics;
    contents("evKicker",rows.length.toLocaleString("en-US")+" files  /  "+trials.length+" completed trials");
    $("evFull").setAttribute("aria-pressed",String(full));
    $("evText").setAttribute("aria-pressed",String(!full));
    contents("evSavingHead",m.gross<0?"Total increase":"Total reduction");
    contents("evGross",pct(m.gross==null?null:Math.abs(m.gross)));
    color($("evGross"),m.gross);
    contents("evVolume",m.n?size(m.b)+"  →  "+size(m.a):"No paired comparisons");
    contents("evMedian",pct(m.median)); color($("evMedian"),m.median);
    contents("evWins",m.wins+" / "+m.n);
    const ci=family.value!=="all"?null:baseline==="best"?info[key+"CI"]:
      (full && baseline==="published")?info.grossCI:null;
    contents("evConfidence",ci?(baseline==="published"?"Total":"Median")+" 95% interval  ·  "+rangeLabel(ci):
      family.value==="all"?"Descriptive comparison. Intervals are available for selected full groups.":"Selected receiver group. Small groups can vary widely.");
    const missing=m.missing?" · "+m.missing+" excluded without a verified pair":"";
    contents("evCount",m.n+" of "+current.length+(current.length===1?" file compared":" files compared")+missing+
      (full?" · "+m.literal+" literal "+(m.literal===1?"copy":"copies"):" · CRX bytes only"));
    contents("evPlanHash",t.plan);
    contents("evMetricHash",t.measurements);
    const partial=t.id==="history", pass=full?info.delivery:info.text;
    const specific=pass==null?"Inconclusive":pass?"Go":"Stop";
    const verdict=partial?specific:t.decision;
    $("evDecision").className=verdict==="Go"?"ev-pass":"ev-stop";
    contents("evDecision",verdict+" · "+(partial?(full?"download":"text"):"trial"));
    let note=t.note;
    if(t.id==="west")note="The combined European test passed. The archive was 1.13% smaller overall than the strongest comparisons, with a follow-up 95% interval spanning a 5.38% loss to a 5.93% saving. In Spain it was 3.07% larger.";
    if(t.id==="replication")note="The overall test stopped because only 76 of 144 global downloads could be regenerated. The Australian download result was exploratory.";
    if(t.id==="transfer")note="The overall test stopped. The 96 daily BKG downloads saved 21.00% in total against a 30% requirement. The other groups were secondary.";
    if(partial)note="The broad test stopped. "+(group.value==="RBMC"?
      "Brazil missed the 5% median target against the smallest verified alternatives in both modes. Its text also missed the 10% target against direct SRNX.":
      group.value==="BKG"?"BKG passed across dates. Of 160 global sites, 124 had appeared in full and 35 in screening.":"Australia passed on 72 new sites. Brazil fell short on the separate 15-second sample.")+" The badge applies to this source and recovery mode.";
    contents("evComment",note);
    contents("evMeaning","The comparison and receiver filters change the displayed figures only. "+
      (full?"Every original byte must be recovered.":"Only the text inside gzip must be recovered."));
    contents("evLive",m.n+(m.n===1?" file. Median ":" files. Median ")+pct(m.median)+". "+m.wins+" smaller.");
    $("evExport").disabled=!current.length;
    draw();
    page=0;query.value="";outcome.value="all";showTable();
  }

  function svgNode(tag,attrs) {
    const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));
    return node;
  }
  function point(index) {
    if(!metrics.n)return;
    const i=Math.max(0,Math.min(index,metrics.n-1));
    selected=metrics.paired[i];slider.value=i;
    const r=selected,v=metrics.savings[i];
    contents("evSite",r.station+"  /  "+when(r));
    contents("evSiteResult",pct(Math.abs(v))+" "+(v<0?"larger":v>0?"smaller":"change")+" · "+size(r[key])+" vs "+size(r[ref.value]));
    color($("evSiteResult"),v);
    slider.setAttribute("aria-valuetext",r.site+" "+pct(v)+" saving");
    const bars=chart.querySelectorAll("rect[data-idx]");
    for(const rect of bars)rect.classList.toggle("ev-active",+rect.dataset.idx===i);
  }
  function draw() {
    const {savings,n}=metrics;
    slider.disabled=n<2;
    slider.parentElement.hidden=n<2;
    $("evMin").parentElement.hidden=n<2;
    $("evInspect").disabled=!n;
    contents("evMin",savings[0]<0?"Largest loss":"Lowest saving");
    contents("evMax",savings[n-1]>0?"Largest saving":"Smallest loss");
    selected=null;
    chart.replaceChildren();
    if(!n) {
      contents("evSite","No verified pair");contents("evSiteResult","Try the original download comparison.");
      chart.setAttribute("aria-label","No paired files");return;
    }
    const width=Math.max(220,chart.clientWidth||550),height=165,left=56,pad=12;
    const svg=svgNode("svg",{viewBox:"0 0 "+width+" "+height,"aria-hidden":"true"});
    const lo=Math.min(0,...savings), hi=Math.max(0,...savings);
    const step=[.00001,.0001,.001,.005,.01,.025,.05,.1,.2,.25,.5,1,2,5,10,20,50,100].find(x=>x*4>=hi-lo)||Math.pow(10,Math.ceil(Math.log10(hi-lo)));
    const top=Math.max(step,Math.ceil(hi/step)*step);
    const bottom=Math.min(0,Math.floor(lo/step)*step);
    const span=top-bottom;
    const bw=(width-left-2)/n;
    const y=v=>pad+(height-2*pad)*(top-v)/span;
    const zero=y(0);
    for(let i=0;i<=Math.round(span/step);i++) {
      const v=bottom+i*step;
      const line=svgNode("line",{x1:left,x2:width,y1:y(v),y2:y(v),stroke:Math.abs(v)<step*.01?"#92a19b":"#e7ece8","stroke-width":1});
      const tick=svgNode("text",{x:left-7,y:y(v)+4,"text-anchor":"end",fill:"#536762","font-size":11});
      tick.textContent=+(v*100).toFixed(4)+"%";svg.append(line,tick);
    }
    for(let i=0;i<n;i++) {
      const v=savings[i],w=Math.min(42,Math.max(1,bw-(n>90?0.35:1.5)));
      const r=svgNode("rect",{x:left+i*bw+(bw-w)/2,y:Math.min(zero,y(v)),width:w,
        height:v===0?0:Math.max(.7,Math.abs(y(v)-zero)),fill:v<0?"#ba6246":"#27816e","data-idx":i});
      const title=svgNode("title",{});title.textContent=metrics.paired[i].site+" · "+pct(v);
      r.append(title);svg.append(r);
    }
    const pick=e=>{
      const b=svg.getBoundingClientRect();
      if(b.width>0)point(Math.floor(((e.clientX-b.left)*width/b.width-left)/bw));
    };
    svg.onpointermove=e=>{if(e.pointerType==="mouse")pick(e);};
    svg.onclick=pick;
    chart.append(svg);
    chart.setAttribute("aria-label",n===1?"One file with "+pct(savings[0])+" saving.":n+" files sorted by percentage saved from "+pct(savings[0])+" to "+pct(savings[n-1])+". See the station records for every value.");
    slider.max=String(n-1);
    point(0);
  }

  function showTable() {
    const filtered=search(current,key,ref.value,query.value,outcome.value);
    const n=filtered.length, maxPage=Math.max(0,Math.ceil(n/perPage)-1);
    page=Math.max(0,Math.min(maxPage,page));
    const a=page*perPage, b=Math.min(a+perPage,n);
    const items=$("evRows");items.replaceChildren();
    contents("evLogDesc","Sorted by saving, lowest first. Choose a station for bytes, timing, recovery details and hashes. The search applies to this table only.");
    for(const r of filtered.slice(a,b)) {
      const row=el("tr"), button=el("button",r.site,"link");
      button.onclick=()=>inspectFile(r);
      button.setAttribute("aria-label","Inspect "+r.station);
      const site=el("td");
      site.append(button,el("span",r.station.slice(-3),"ev-cc"));
      const stamp=el("td",when(r)), model=el("td",r.model), x=el("td",size(r[key])), y=el("td",size(r[ref.value]));
      const v=gain(r,key,ref.value), z=el("td",pct(v));
      color(z,v);
      row.append(site,stamp,model,x,y,z);
      items.append(row);
    }
    if(!n){
      const empty=el("td","No matching records. Try another station or filter.","ev-empty");
      empty.colSpan=6;const row=el("tr");row.append(empty);items.append(row);
    }
    contents("evPages",n?(a+1)+"–"+b+" of "+n+(n===1?" record":" records"):"0 records");
    $("evPrev").disabled=!page;$("evNext").disabled=page===maxPage;
  }
  function inspectFile(r) {
    if(!r)return;
    file=r;
    contents("evFileTitle",r.station+" · "+when(r));
    contents("evDetails",r.model+"  /  RINEX "+r.format+"  /  v"+r.version+"  /  "+r.cohort);
    const box=$("evFileMetrics");box.replaceChildren();
    const pairs=[
      ["Original download",r.published],["CRX text",r.text],
      ["Exact copy · "+recipes[r.recipe],r.delivery],["Text archive",r.rxp],
      ["Best generic · "+method(r,"generic"),r.generic],["Direct · "+method(r,"direct"),r.direct],
      ["Best overall · "+method(r,"best"),r.best]
    ];
    for(const [label,value] of pairs){
      const line=el("div",null,"row");line.append(el("span",label),el("b",value==null?"—":bytesLabel(value)));
      box.append(line);
    }
    const notes=["CPU seconds to pack and restore "+(key==="rxp"?"the text":"the download")+" were "+
      r[key+"_encode"].toFixed(3)+" and "+r[key+"_decode"].toFixed(3)+"."];
    if(!r.paired)notes.push("No verified specialist pair. This file remains in download totals.");
    if(r.recipe==="stored")notes.push("The exact copy kept the original plus 88 bytes.");
    if(r.converted)notes.push("The specialist reference used converted observation text.");
    if(r.corrected)notes.push("The specialist reference required the header correction.");
    if(r.exposure)notes.push(({full:"This station occurred on a different study date.",prefix:"An earlier file prefix was screened at this station.",new:"No earlier station exposure."})[r.exposure]);
    contents("evCaveat",notes.join(" "));
    const h=$("evHashes");h.replaceChildren();
    const raw=key==="rxp";
    for(const [label,value] of [["Source address",r.source],[raw?"CRX text SHA-256":"Download SHA-256",raw?r.textHash:r.sourceHash],
      [raw?"Text archive SHA-256":"Delivery archive SHA-256",r[key+"Hash"]]]) {
      h.append(el("h3",label),el("code",value));
    }
    modal.showModal();
  }
  function save(list,tag) {
    const data={trial:trialInfo(),group:group.value,receiver:family.value,recover:key,reference:ref.value,records:list};
    download(JSON.stringify(data,null,2)+"\n","RinexPress-"+trial.value+"-"+tag+".json","application/json");
  }
  function setKey(which){key=which;update();}
  trial.onchange=refreshGroups;group.onchange=refreshFamilies;family.onchange=ref.onchange=update;
  $("evFull").onclick=()=>setKey("delivery");$("evText").onclick=()=>setKey("rxp");
  $("evInspect").onclick=()=>inspectFile(selected);
  slider.oninput=()=>point(+slider.value);
  $("evClose").onclick=()=>modal.close();
  $("evPrev").onclick=()=>{page--;showTable();};
  $("evNext").onclick=()=>{page++;showTable();};
  query.oninput=outcome.onchange=()=>{page=0;showTable();};
  $("evExport").onclick=()=>save(current,group.value+"-"+family.value);
  $("evFileExport").onclick=()=>save([file],file.site);
  choices(trial,[...trials].reverse().map(t=>[t.id,"v"+t.version+" · "+t.label]));
  refreshGroups();
  let width=0;
  if(typeof ResizeObserver!=="undefined") {
    new ResizeObserver(()=>{
      if(chart.clientWidth>0 && width!==chart.clientWidth) {
        width=chart.clientWidth;
        const i=+slider.value;draw();point(i);
      }
    }).observe(chart);
  }
})();
