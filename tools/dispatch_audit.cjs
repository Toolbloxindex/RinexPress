/* Alternative reconstruction of file framing, limits, pacing and paired thresholds. */
"use strict";

const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const study=path.join(__dirname,"..","studies","dispatch");
const raw=name=>fs.readFileSync(path.join(study,name));
const read=name=>JSON.parse(raw(name));
const hash=data=>crypto.createHash("sha256").update(data).digest("hex");
const near=(x,y)=>assert(Math.abs(x-y)<1e-8*Math.max(1,Math.abs(y)),x+" vs "+y);
const sum=list=>list.reduce((a,b)=>a+b,0);

const methods=['direct','release','hinted','plain3','plain9'];
const cohorts=['FR','AU','FX'];
function schedule() {
  const cases=[];
  for(const panel of cohorts) {
    for(const round of [1,2]) {
      const current=round===1 ? methods:[...methods].reverse();
      for(const route of current) cases.push({panel,mbps:8,route,index:cases.length,round});
    }
  }
  return cases;
}

function writer(c,previous,route,size) {
  const item=c.writer;
  assert.equal(item.strategy,route);
  assert.deepEqual(item.prior,previous);
  assert.equal(item.zstd,{hinted:7,plain3:3,plain9:9}[route]);
  const key=item.selection;
  const rejected=item.rejected;
  assert(['cold','hint','fallback','size','unknown','invalid_source','writer_unavailable'].includes(key));
  assert.equal(item.attempted,key==='hint'||rejected);
  if(item.attempted) assert(previous!==null);
  if(key==='cold') assert.equal(previous,null);
  if(key==='hint') {
    assert(!rejected && item.predicted_size===c.bytes);
    assert.deepEqual(item.after,previous);
  }
  if(key==='fallback') assert(rejected);
  if(rejected) {
    assert(item.reason.startsWith("Restored bytes do not match the recorded source."));
    assert.equal(item.rejected_bytes,item.predicted_size);
  } else {
    assert.equal(item.rejected_bytes,null); assert.equal(item.reason,null);
  }
  if(key==='size') assert(item.predicted_size>=size && c.recipe==='stored');
  if(c.recipe==='stored') {
    assert.equal(c.bytes,size+88);
    assert.equal(item.mode,null);
    assert.deepEqual(item.after,previous);
  } else {
    const index={'gzip-go-1.26.12':2,'gzip-zlib':3,'gzip-go-1.27.5':4,'gzip-classic-32k':5,
                 'gzip-parallel-1m':6,'gzip-kp-1.20.4':7,'gzip-128k':8};
    assert.equal(item.after[0],index[c.recipe]);
    assert(({2:[0],3:[1,6,9],4:[5],5:[6],6:[5],7:[5],8:[6]})[item.after[0]].includes(item.after[1]));
    assert.equal(item.mode,route==='hinted'?129:255);
  }
  return item.after;
}

function envelope(ordinal,row,packed,length,digest) {
  const frame=Buffer.alloc(84);
  frame.write("RFR1","ascii");
  frame.writeUInt16BE(ordinal,4);
  frame.writeUInt16BE(Number(packed),6);
  frame.writeUInt32BE(row.id,8);
  frame.writeUInt32BE(row.published_bytes,12);
  frame.writeUInt32BE(length,16);
  Buffer.from(row.source_sha256,"hex").copy(frame,20);
  Buffer.from(digest,"hex").copy(frame,52);
  const ack=Buffer.alloc(36);
  ack.writeUInt32BE(row.id,0);
  Buffer.from(row.source_sha256,"hex").copy(ack,4);
  return {header:hash(frame),ack:hash(ack)};
}

function inspect(record,rows,expected) {
  assert.deepEqual(record.case,expected);
  if(record.problem) return {state:record.integrity?"STOP":"INCONCLUSIVE",files:0,bytes:0,wire:0};
  const {sender,receiver,equality}=record;
  const n=rows.length;
  assert.equal(sender.messages.length,n);
  assert.equal(sender.replies.length,n);
  assert.equal(receiver.records.length,n);
  assert.deepEqual(equality,rows.map(r=>r.source_sha256));
  const elapsed=sender.end_ns-sender.start_ns;
  assert(elapsed>0 && receiver.ok);
  let wire=0,active=0,deadline=0,bytes=0,chunks=0,late=0;
  let previous=sender.start_ns, prior=null;
  const signatures=[], prefixes=[];
  for(let i=0;i<n;i++) {
    const row=rows[i], {source,wire:w}=sender.messages[i], p=source.packet;
    const rx=receiver.records[i], reply=sender.replies[i];
    for(const a of [source,rx,reply]) {
      assert.equal(a.id,row.id);
      assert.equal(a.index,i);
    }
    const candidate=source.candidate;
    if(expected.route==="direct") assert.equal(candidate,null);
    else assert(candidate && candidate.encode_ns>0 && candidate.verify_ns>0);
    if(!['direct','release'].includes(expected.route)) {
      prior=writer(candidate,prior,expected.route,row.published_bytes);
    } else assert(!candidate || !candidate.writer);
    const packed=!!candidate && candidate.bytes<row.published_bytes;
    const body=packed ? candidate.bytes:row.published_bytes;
    const digest=packed ? candidate.sha256:row.source_sha256;
    signatures.push(digest);
    prefixes.push(reply.arrival_ns-sender.start_ns);
    const proof=envelope(i,row,packed,body,digest);
    assert.equal(source.source_sha256,row.source_sha256);
    assert.equal(source.source_bytes,row.published_bytes);
    assert.equal(rx.disk_sha256,row.source_sha256);
    assert.equal(reply.ack_sha256,proof.ack);
    for(const a of [p,rx]) {
      assert.equal(a.packed,packed);
      assert.equal(a.body_bytes,body);
      assert.equal(a.body_sha256,digest);
      assert.equal(a.header_sha256,proof.header);
      assert.equal(a.ack_sha256,proof.ack);
    }
    assert.equal(p.paced_bytes,body+120);
    const rate=expected.mbps;
    const target=(body+120)*8000/rate;
    assert.equal(w.deadline_ns,target);
    const stages=Math.ceil((body+84)/(2500*rate));
    assert.equal(w.completion_lag_ns.length,stages);
    let at=0;
    for(const [step,delta] of w.completion_lag_ns.entries()) {
      const completed=(step+1===stages ? target : (step+1)*20e6)+delta;
      assert(delta>=0 && completed>=at);
      at=completed;
      chunks++;
      if(delta>20e6) late++;
    }
    assert.equal(w.end_ns-w.start_ns,at);
    assert(w.start_ns>=previous && w.end_ns<=sender.end_ns);
    previous=w.end_ns;
    assert(source.start_ns>=sender.start_ns && source.end_ns<=w.start_ns);
    assert(w.start_ns+target<=rx.arrived_ns && rx.arrived_ns<=rx.start_ns);
    assert(rx.start_ns<=rx.decoded_ns && rx.decoded_ns<=rx.ack_start_ns);
    assert(rx.ack_start_ns<=reply.arrival_ns && reply.arrival_ns<=sender.end_ns);
    if(i>0) {
      const need=expected.route==="serial" ? sender.replies[i-1].arrival_ns : sender.messages[i-1].wire.start_ns;
      assert(source.start_ns>=need);
    }
    if(i>1) assert(w.start_ns>=sender.replies[i-2].arrival_ns);
    bytes+=row.published_bytes;
    wire+=p.paced_bytes;
    active+=at;
    deadline+=target;
  }
  const pace=active/deadline;
  const placed=String(sender.cpu.affinity)==="0" && String(receiver.cpu.affinity)==="2";
  const valid=placed && 99*deadline<=100*active && 100*active<=115*deadline;
  const cpu=[sender,receiver].map(x=>x.cpu.process_ns+x.cpu.child_ns);
  return {state:valid?"measured":"INCONCLUSIVE",elapsed,cpu:sum(cpu),bytes,wire,active,deadline,
          files:n,chunks,late,pace,signatures,prefixes,sender:cpu[0],receiver:cpu[1]};
}

function verdict(cases) {
  const states=Object.values(cases).map(x=>x.state);
  if(states.includes('STOP')) return {decision:'STOP'};
  if(states.includes('INCONCLUSIVE')) return {decision:'INCONCLUSIVE'};
  const h=cases.hinted, r=cases.release;
  const checks={
    sender:h.sender*5<=r.sender*4,
    release:h.elapsed*100<=r.elapsed*102,
    identical:JSON.stringify(h.signatures)===JSON.stringify(r.signatures),
  };
  for(const x of ['direct','plain3','plain9']) checks[x]=h.elapsed*10<=cases[x].elapsed*9;
  return {checks,decision:Object.values(checks).every(Boolean)?'PROMISING':'STOP'};
}

function tests() {
  const unit={state:'measured',sender:100,elapsed:170,signatures:['abc']};
  const fixed=Object.fromEntries(methods.map(name=>[name,{...unit}]));
  Object.assign(fixed.release,{elapsed:150});
  Object.assign(fixed.hinted,{elapsed:153,sender:80});
  assert.equal(verdict(fixed).decision,'PROMISING');
  for(const rival of ['direct','release','plain3','plain9']) {
    const candidate={...fixed,[rival]:{...fixed[rival],elapsed:fixed[rival].elapsed-1}};
    assert.equal(verdict(candidate).decision,'STOP');
  }
  for(const change of [{sender:81},{signatures:['abc','def']},{state:'STOP'}])
    assert.equal(verdict({...fixed,hinted:{...fixed.hinted,...change}}).decision,'STOP');
  assert.equal(verdict({...fixed,release:{state:'INCONCLUSIVE'}}).decision,'INCONCLUSIVE');
  assert.equal(schedule().length,30);
}

function audit(runs,plan,result,artificial=false) {
  const expected=schedule();
  assert.deepEqual(expected,plan.schedule);
  const values=expected.map((x,i)=>i<runs.length ? inspect(runs[i],plan.panels[x.panel],x) :
                             {state:"INCONCLUSIVE",files:0,bytes:0,wire:0});
  assert.equal(sum(values.map(r=>r.files)),result.verified_files);
  assert.equal(sum(values.map(r=>r.bytes)),result.verified_bytes);
  assert.equal(sum(values.map(r=>r.wire)),result.paced_bytes);
  assert.equal(sum(values.map(r=>r.chunks||0)),result.chunks);
  assert.equal(sum(values.map(r=>r.late||0)),result.late_over_slot);
  assert.equal(values.filter(r=>r.state==="measured").length,result.valid);
  near(sum(values.map(r=>r.cpu||0))/1e9,result.cpu_s);
  near(sum(values.map(r=>r.elapsed||0))/1e9,result.timed_s);
  const verdicts=[];
  const merge=v=>v.includes("STOP") ? "STOP" : v.includes("INCONCLUSIVE") ? "INCONCLUSIVE":"PROMISING";
  for(const panel of cohorts) {
    const report=result.by_panel[panel], statuses=[];
    for(const round of [1,2]) {
      const samples=Object.fromEntries(methods.map(name=>[name,values[expected.find(x=>
          x.panel===panel && x.round===round && x.route===name).index]]));
      const rule=verdict(samples);
      const current=report.rounds[round-1];
      assert.equal(current.decision,rule.decision);
      if(rule.checks) {
        assert.deepEqual(current.checks,rule.checks);
        const h=samples.hinted;
        near(1-h.sender/samples.release.sender,current.sender_fraction_saved);
        for(const [route,v] of Object.entries(samples)) {
          assert.equal(current.wire_bytes[route],v.wire);
          if(route==='hinted') continue;
          const trial=current.vs[route];
          near(1-h.elapsed/v.elapsed,trial.gain);
          near((v.elapsed-h.elapsed)/1e9,trial.elapsed_saved_s);
          near((v.sender-h.sender)/1e9,trial.sender_cpu_saved_s);
          near((v.receiver-h.receiver)/1e9,trial.receiver_cpu_saved_s);
          const missed=plan.panels[panel].filter((r,i)=>h.prefixes[i]>=v.prefixes[i]).map(r=>r.id);
          assert.deepEqual(missed,trial.prefix_slower_ids);
        }
      }
      statuses.push(rule.decision);
    }
    assert.equal(merge(statuses),report.decision);
    verdicts.push(report.decision);
  }
  let outcome=merge(verdicts);
  if(!result.schedule_complete && outcome==="PROMISING") outcome="INCONCLUSIVE";
  assert.equal(outcome,result.decision);
  if(!artificial) console.log("Verified",result.verified_files,"files,",result.chunks,"paced chunks,",outcome);
}

tests();
if(process.argv[2]==="--synthetic") {
  const [runs,plan,report]=JSON.parse(fs.readFileSync(0,"utf8"));
  audit(runs,plan,report,true);
} else if(process.argv[2]!=="--test") {
  const locked=read("plan.lock.json"), studyPlan=read("inputs.json");
  assert.equal(hash(raw("inputs.json")),"eedc8b896923c3198e4a2b8a7de98cb8df59c9f2dbf2fa7eaaf0e84bf9035f4a");
  assert.deepEqual(locked.snapshot,read("plan.json"));
  assert.equal(hash(raw("plan.json")),locked.sha256);
  assert.equal(locked.sha256,studyPlan.plan_sha256);
  assert.deepEqual(read("start.json").release,studyPlan.release);
  const runs=raw("runs.jsonl").toString("utf8").split(/\r?\n/).filter(Boolean).map(s=>JSON.parse(s));
  assert.equal(read("end.json").records,runs.length);
  const reported=read("summary.json"), runtime=read("start.json");
  const elapsed=read("end.json").mono_stop_ns-runtime.mono_start_ns;
  assert.equal(runtime.limit_s,3600);
  assert.equal(reported.schedule_complete,
    runs.length===30 && elapsed<=3600e9 && read("windows.json").returncode===0);
  audit(runs,studyPlan,reported);
  if(process.argv.includes('--switches')) {
    const replay=read("switches.json");
    let prior=null, hit=0, failed=0;
    assert.equal(replay.records.length,24);
    for(const [i,row] of replay.records.entries()) {
      if(i%8===0) prior=null;
      const panel=cohorts[(Math.floor(i/8)+i%2)%3], index=Math.floor(i/2);
      assert.equal(row.panel,panel);
      const origin=studyPlan.panels[panel][index];
      assert.equal(row.id,origin.id);
      assert.equal(row.source_sha256,origin.source_sha256);
      const ref=runs.find(r=>r.case.route==="release"&&r.case.panel===panel&&r.case.round===1)
        .sender.messages[index].source;
      assert.equal(row.recipe,ref.candidate.recipe);
      assert.equal(row.verified_sha256,origin.source_sha256);
      assert.equal(row.wire_sha256,ref.packet.body_sha256);
      assert(row.same_bytes && !row.problem);
      prior=writer({...ref.candidate,writer:row.trace},prior,"hinted",origin.published_bytes);
      if(row.trace.attempted) row.trace.rejected?failed++:hit++;
    }
    console.log("Alternating original writer sequence verified",hit,"hint hits and",failed,"rejections.");
  }
}
