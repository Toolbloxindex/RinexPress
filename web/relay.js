/* Deadline arithmetic from the frozen 512-quarter trial. No runtime or service calls. */
"use strict";

const DeliveryModel = (() => {
  const defaults = Object.freeze({kbps:16.5,sender:5,outage:0,wall:false,cold:false,method:"delivery",day:"all"});
  const methods = Object.freeze({
    delivery:"Exact gzip",text:"RXP text",xz6:"XZ 6 text",zstd19:"Zstd 19 text",srnx_zstd19:"SRNX + Zstd 19"
  });
  const quantile = arr => {
    const pos = Math.ceil(0.95 * arr.length) - 1;
    return arr.filter(Number.isFinite).sort((a,b)=>a-b)[pos] ?? null;
  };
  function evaluate(record, opts, model) {
    const m = record.cases[opts.method];
    if (!m) return {record,status:"missing"};
    const step = opts.wall ? 4 : 1;
    const rxp = ["delivery","text"].includes(opts.method);
    const install = rxp && opts.cold;
    const extras = (rxp ? model.framing_bytes : 0) + (install ? model.software_bytes : 0);
    const before = record.age == null ? Infinity : record.age + model.reserve_s + opts.outage;
    const send = opts.sender*(m[step]+m[step+1]), restore = m[step+2];
    const fixed = before+send+restore+(install?model.setup_cpu_s:0);
    const original = record.source*8/1000;
    const proposal = (m[0]+extras)*8/1000;
    const direct = before + original/opts.kbps, via = fixed + proposal/opts.kbps;
    const directRate = before<model.deadline_s ? original/(model.deadline_s-before) : null;
    const viaRate = fixed<model.deadline_s ? proposal/(model.deadline_s-fixed) : null;
    const raw = direct<=model.deadline_s, onTime = via<=model.deadline_s;
    return {record,direct,via,send,restore,fixed,before,directRate,viaRate,bytes:m[0]+extras,raw,onTime,
      status:raw ? (onTime?"both":"lost") : (onTime?"saved":"late")};
  }
  function count(rows) {
    const a=rows.filter(x=>x.status!=="missing"), n=a.length;
    const direct=a.filter(x=>x.raw).length, via=a.filter(x=>x.onTime).length;
    return {n,direct,via,missing:rows.length-n,goal:Math.ceil(.95*n),
      saved:a.filter(x=>x.status==="saved").length, lost:a.filter(x=>x.status==="lost").length,
      late:a.filter(x=>x.status==="late").length, both:a.filter(x=>x.status==="both").length,
      directRate:quantile(a.map(x=>x.directRate)),viaRate:quantile(a.map(x=>x.viaRate)),
      directTime:quantile(a.map(x=>x.direct)),viaTime:quantile(a.map(x=>x.via))};
  }
  function forecast(study, config={}) {
    const opts={...defaults,...config};
    if (!(Number.isFinite(opts.kbps)&&opts.kbps>0&&Number.isFinite(opts.sender)&&opts.sender>=0&&Number.isFinite(opts.outage)&&opts.outage>=0&&Object.hasOwn(methods,opts.method))) throw new Error("Invalid transfer assumptions");
    const rows = study.files.map(r=>evaluate(r,opts,study.model));
    const days=Array.from(new Set(rows.map(v=>v.record.date))).sort().map(key=>{
      const group=rows.filter(v=>v.record.date===key);
      return {key,rows:group,...count(group)};
    });
    const selection=opts.day==="all" ? rows : days.find(d=>d.key===opts.day).rows;
    return {days,selection,opts,...count(selection)};
  }
  return {methods,defaults,evaluate,forecast,quantile};
})();
if (typeof module!=="undefined" && module.exports) module.exports=DeliveryModel;
