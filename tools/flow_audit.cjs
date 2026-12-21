/* Alternative reconstruction of file framing, limits, pacing and paired thresholds. */
"use strict";

const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const study=path.join(__dirname,"..","studies","flow");
const raw=name=>fs.readFileSync(path.join(study,name));
const read=name=>JSON.parse(raw(name));
const hash=data=>crypto.createHash("sha256").update(data).digest("hex");
const near=(x,y)=>assert(Math.abs(x-y)<1e-8*Math.max(1,Math.abs(y)),x+" vs "+y);
const sum=list=>list.reduce((a,b)=>a+b,0);

function schedule() {
  const cases=[];
  for(const [panel,mbps] of [["FR",1],["AU",5],["FR",5],["AU",1],["FR",20],["AU",20]]) {
    const routes=["direct","serial","pipeline"];
    if(mbps<20) routes.push("pipeline","serial","direct");
    routes.forEach((route,i)=>cases.push({panel,mbps,route,index:cases.length,round:i<3 ? 1:2}));
  }
  return cases;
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
  let previous=sender.start_ns;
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
    const packed=!!candidate && candidate.bytes<row.published_bytes;
    const body=packed ? candidate.bytes:row.published_bytes;
    const digest=packed ? candidate.sha256:row.source_sha256;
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
          files:n,chunks,late,pace,ideal:Math.max(...cpu,deadline)};
}

function gate(d,s,p) {
  const states=[d.state,s.state,p.state];
  if(states.includes("STOP")) return "STOP";
  if(states.includes("INCONCLUSIVE")) return "INCONCLUSIVE";
  return 10*p.elapsed<=9*Math.min(d.elapsed,s.elapsed) && 4*p.cpu<=5*s.cpu ? "PROMISING":"STOP";
}

function tests() {
  const d={state:"measured",elapsed:100,cpu:100};
  assert.equal(gate(d,d,{...d,elapsed:90,cpu:125}),"PROMISING");
  assert.equal(gate(d,d,{...d,elapsed:91}),"STOP");
  assert.equal(gate(d,d,{...d,elapsed:89,cpu:126}),"STOP");
  assert.equal(gate({...d,state:"INCONCLUSIVE"},d,d),"INCONCLUSIVE");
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
  for(const panel of ["FR","AU"]) for(const rate of [1,5,20]) {
    const report=result.by_panel[panel][rate];
    const statuses=[];
    for(const round of rate===20?[1]:[1,2]) {
      const [d,s,p]=["direct","serial","pipeline"].map(route=>values[expected.find(x=>
          x.panel===panel && x.mbps===rate && x.round===round && x.route===route).index]);
      const verdict=gate(d,s,p);
      const current=report.rounds[round-1];
      if([d,s,p].every(x=>x.state==="measured")) {
        near(1-p.elapsed/d.elapsed,current.gain_vs_direct);
        near(1-p.elapsed/s.elapsed,current.gain_vs_serial);
        near(p.cpu/s.cpu,current.cpu_ratio);
        near(1-p.ideal/d.elapsed,current.ideal_gain_vs_observed_direct);
      }
      if(rate!==20) {
        assert.equal(current.decision,verdict);
        statuses.push(verdict);
      }
    }
    if(rate!==20) {
      assert.equal(merge(statuses),report.decision);
      verdicts.push(report.decision);
    }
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
  assert.equal(hash(raw("inputs.json")),"33919eb93915cd2d1a69fd304d5efd0fffa6737ecb59f2d894e2207fb48019ea");
  assert.deepEqual(locked.snapshot,read("plan.json"));
  assert.equal(hash(raw("plan.json")),locked.sha256);
  assert.equal(locked.sha256,studyPlan.plan_sha256);
  assert.deepEqual(read("start.json").release,studyPlan.release);
  const runs=raw("runs.jsonl").toString("utf8").split(/\r?\n/).filter(Boolean).map(s=>JSON.parse(s));
  assert.equal(read("end.json").records,runs.length);
  audit(runs,studyPlan,read("summary.json"));
}
