/* Offline interactive viewer of a finite field panel. No generated HTML from data. */
(() => {
  const study = stationEvidence?.relay;
  if (!study) return;
  const D = DeliveryModel, el = id => document.getElementById("dl"+id);
  const put = (id,val) => { el(id).textContent=val; };
  const make = (tag, text, css) => {
    const n=document.createElement(tag); if (text!==null) n.textContent=text; if (css) n.className=css; return n;
  };
  const months=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  function dayName(key) {
    const d=new Date(Date.UTC(+key.slice(0,4),0,+key.slice(4)));
    return d.getUTCDate()+" "+months[d.getUTCMonth()];
  }
  const short = v => v==null?"Unreachable":v.toFixed(2)+" kb/s";
  const sec = v => v==null||!Number.isFinite(v)?"—":v.toFixed(2)+" s";
  const status = {both:"Both on time",saved:"Only selected",lost:"Only direct",late:"Both late",missing:"Unpaired"};
  const rank = {lost:0,late:1,saved:2,missing:3,both:4};
  let active=null, page=0, size=6;
  function showRows() {
    const f=el("Filter").value;
    const records=active.selection.filter(r=>f==="all"||r.status===f);
    records.sort((a,b)=>rank[a.status]-rank[b.status] || a.record.id-b.record.id);
    const start=page*size, end=Math.min(start+size,records.length);
    el("Rows").replaceChildren();
    for (const r of records.slice(start,end)) {
      const row=make("tr",null);
      const q=r.record, label=q.slot.slice(0,2)+":"+q.slot.slice(2);
      const remark=q.recipe==="stored"?"Literal":"Classic";
      const field=make("td",null);
      field.append(make("b",q.station.slice(0,4)),make("small",active.opts.method==="delivery"?remark:q.station));
      row.append(field);
      const cells=[dayName(q.date)+" · "+label, (q.source/1000).toFixed(1)+" kB",sec(r.direct),sec(r.via),r.status==="missing"?"—":short(r.viaRate),status[r.status]];
      for (const [j,v] of cells.entries()) {
        const td=make("td",null);
        td.append(make(j===5?"b":"span",v,j===5?"dl-"+r.status:""));
        row.append(td);
      }
      el("Rows").append(row);
    }
    put("Page", records.length?(start+1)+"–"+end+" of "+records.length+" files · direct-only arrivals shown first":"No files match this filter.");
    el("Prev").disabled=page===0;
    el("Next").disabled=end>=records.length;
  }
  const dayButtons=[];
  for(const day of D.forecast(study).days) {
    const option=make("option",dayName(day.key)+" 2026");option.value=day.key;el("Day").append(option);
    const button=make("button",null,"dl-day");
    button.type="button";
    const blocks=make("span",null,"dl-blocks");
    blocks.setAttribute("aria-hidden","true");
    for(let i=0;i<day.rows.length;i++)blocks.append(make("i",null));
    button.append(make("span",dayName(day.key)),blocks,make("span",""));
    button.addEventListener("click",()=>{
      el("Day").value=el("Day").value===day.key?"all":day.key;
      refresh();
    });
    dayButtons.push(button);
    el("Plot").append(button);
  }
  function refresh(){
    const method=el("Product").value;
    const rxp=["delivery","text"].includes(method);
    el("Cold").disabled=!rxp;
    if (!rxp) el("Cold").checked=false;
    const settings={method,kbps:Number(el("Rate").value),sender:Number(el("Sender").value),outage:Number(el("Outage").value),
      wall:el("Timer").value==="wall",cold:el("Cold").checked,day:el("Day").value};
    active=D.forecast(study,settings);
    page=0;
    const a=active, share=v=>a.n?(v*100/a.n).toFixed(1)+"%":"—";
    put("RateLabel",a.opts.kbps+" kb/s");
    el("Rate").setAttribute("aria-valuetext",a.opts.kbps+" kilobits per second");
    for (const btn of el("Speeds").children) btn.setAttribute("aria-pressed",String(Number(btn.value)===settings.kbps));
    put("Type",D.methods[method]);
    put("Count",a.via+" / "+a.n);
    put("Direct",a.direct+" / "+a.n);
    put("Share",share(a.via)+" on time");
    put("DirectShare",share(a.direct)+" on time");
    const margin=a.via-a.goal;
    const call=(margin<0?(-margin)+" short of":margin===0?"Exactly at":margin+" above")+" the 95% target";
    put("Callout",call+" · "+a.saved+" rescued · "+a.lost+" lost"+(a.missing?" · "+a.missing+" excluded":""));
    el("Callout").classList.toggle("dl-under",margin<0);
    put("Extra",method==="delivery"?(settings.cold?"Full receiver and setup for every file. An installed runtime is still required.":"Receiver ready. Each transfer must restore the original gzip exactly."):method==="srnx_zstd19"?"Requires agreement to accept equivalent observations. Text may differ.":"Requires agreement to accept CRX observation text without the original gzip.");
    el("MissingKey").hidden=!a.days.some(d=>d.missing>0);
    for(const [j,d] of a.days.entries()) {
      const b=dayButtons[j];
      b.setAttribute("aria-pressed",String(settings.day===d.key));
      b.setAttribute("aria-label",dayName(d.key)+" 2026. "+d.via+" of "+d.n+" selected and "+d.direct+" direct on time. "+d.missing+" unpaired.");
      b.lastChild.textContent=d.via+" / "+d.n;
      for(const [k,v] of d.rows.entries()) {
        const cell=b.children[1].children[k];
        cell.className="dl-"+v.status;
        cell.title=v.record.station+" · "+v.record.slot+" UTC · "+status[v.status]+" · "+sec(v.direct)+" direct, "+sec(v.via)+" selected";
      }
    }
    const label="Rate needed for 95% on time";
    put("Explain",label+"  ·  "+short(a.viaRate)+" selected, "+short(a.directRate)+" direct. Each block is one file. Select a date to filter.");
    showRows();
  }
  el("Next").onclick=()=>{page++; showRows();};
  el("Prev").onclick=()=>{page--; showRows();};
  el("Filter").onchange=()=>{page=0;showRows();};
  for(const v of [5.5,11,16.5,22,44,128]){
    const b=make("button",String(v));b.type="button";b.value=String(v);
    b.setAttribute("aria-label",v+" kilobits per second");
    b.onclick=()=>{el("Rate").value=v; refresh();};
    el("Speeds").append(b);
  }
  el("Form").addEventListener("submit",e=>e.preventDefault());
  el("Rate").oninput=refresh;
  for (const key of ["Day","Product","Cold","Sender","Timer","Outage"]) el(key).onchange=refresh;
  el("Reset").onclick=()=>{
    el("Form").reset();el("Day").value="all";el("Filter").value="all";refresh();
  };
  el("Export").onclick=()=>{
    const report={study:"IGN 1 Hz · 512 files · historical window model",assumptions:active.opts,
      time_limit_seconds:study.model.deadline_s,reserve_seconds:study.model.reserve_s,rxp_frame_bytes:study.model.framing_bytes,
      software_bytes:study.model.software_bytes,software_setup_seconds:study.model.setup_cpu_s,method:D.methods[active.opts.method],
      stage_order:"bytes, CPU encode/verify/decode in seconds, elapsed encode/verify/decode in seconds",
      available:active.n,missing:active.missing,on_time:active.via,direct:active.direct,required_kbps_95:active.viaRate,
      records:active.selection};
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
    const a=make("a",null);a.href=url;a.download="RinexPress-"+active.opts.method+"-"+active.opts.day+".json";a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1200);
  };
  function add(name,rate,a,b) {
    const row=make("tr",null);
    const fmt=values=>values.map(v=>v.toFixed(2)).join(" / ")+" s";
    const win=Math.max(...b)<Math.min(...a)?"Packet":Math.min(...b)>Math.max(...a)?"Direct":"Mixed";
    for(const value of [name,rate+" Mb/s",fmt(a),fmt(b),win])row.append(make("td",value));
    el("Trials").append(row);
  }
  for(const [title,trial] of [["Windows · Node",study.node],["Linux · Native",study.native]]) {
    for(const k of [1,5,20])add(title+" · Ready",k,trial[k].direct.map(x=>x[0]),trial[k].packet.map(x=>x[0]));
    add(title+" · First use",1,trial[1].direct.map(x=>x[0]),[trial.cold.elapsed_including_sender]);
  }
  const tm=study.subset.times_s;
  add("Linux · Full catalog entry",1,tm.direct,tm.full);
  add("Linux · Selected helpers",1,tm.direct,tm.selected);
  refresh();
})();
