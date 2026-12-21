/* Supplemental read-only, independent audit of the registered foreground log. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const folder = path.join(__dirname, '..', 'studies', 'visibility');
const read = file => fs.readFileSync(path.join(folder, file));
const scale = 1000000000n;
const seconds = x => BigInt(x) * scale;
const abs = x => x >= 0n ? x : -x;
const stamp = x => Number.isFinite(Date.parse(x)) ? BigInt(Date.parse(x)) * 1000000n : null;
const min = (a,b) => a<b ? a:b;
const max = (a,b) => a>b ? a:b;
const decimal = x => typeof x === 'string' && /^[0-9]{1,18}$/.test(x);
function assess(e) {
  const h=e.headers, date=stamp(h.date);
  const a=BigInt(e.start_ns), b=BigInt(e.end_ns);
  if (![200,404].includes(e.status) ||
      (e.status===200 && (!decimal(h['content-length']) || BigInt(h['content-length'])===0n)) ||
      date===null || date>b+5n*scale || date+6n*scale<a ||
      b<a || b-a>10n*scale || BigInt(e.elapsed_ns)>10n*scale ||
      abs(b-a-BigInt(e.elapsed_ns))>scale ||
      (e.target!==null && a>seconds(e.target+50)) ||
      (h.age!==null && (!decimal(h.age)||BigInt(h.age)!==0n)) ||
      h.warning || h.duplicates || h.cached) return null;
  return {lo:min(date,a)-2n*scale, hi:max(b,date+scale)+2n*scale};
}
function audit() {
  const plan=JSON.parse(read('selection.json'));
  const summary=JSON.parse(read('summary.json'));
  const outcome=JSON.parse(read('end.json'));
  const data=read('events.jsonl');
  assert.equal(createHash('sha256').update(data).digest('hex'),summary.markers_sha256);
  const events=data.toString().trimEnd().split('\n').map(line=>JSON.parse(
    line.replace(/("[a-z_]+_ns":)([0-9]+)/g,'$1"$2"')));
  const targets=plan.assignments;
  assert.equal(targets.length,32);
  const seen=new Set(), misses=new Map(), first=new Map();
  let active=0, cursor=0, last=null, lastEnd=null, controls=0, halted=false;
  const statuses={};
  function consume(row,kind,delay=null) {
    if (halted || cursor===events.length) return;
    if (kind==='target' && seen.has(row.id)) return;
    const event=events[cursor++];
    const target=delay===null?null:row.close_utc+delay;
    assert.equal(event.id,row.id);
    assert.equal(event.purpose,kind);
    assert.equal(event.delay,delay);
    assert.equal(event.target,target);
    assert.equal(event.url,row.url);
    if('skipped_ns' in event) {
      assert(target!==null && BigInt(event.skipped_ns)>seconds(target+50));
      return;
    }
    assert.equal(event.attempt,++active);
    assert(active<=130);
    const now=BigInt(event.steady_ns);
    if(last!==null) assert(now-last>=scale && now>=lastEnd);
    last=now; lastEnd=now+BigInt(event.elapsed_ns);
    if(target!==null) assert(BigInt(event.start_ns)>=seconds(target));
    statuses[event.status]=(statuses[event.status]||0)+1;
    const decision=assess(event);
    if(kind==='target') {
      if(event.status===200) seen.add(row.id);
      if(decision) {
        if(event.status===404) misses.set(row.id,max(misses.get(row.id)||0n,decision.lo));
        else first.set(row.id,decision.hi);
      }
    }
    halted=Boolean(event.error || ![200,404].includes(event.status) ||
             event.headers['retry-after']!==null);
    if(kind!=='target') {
      if(event.status!==200 || !decision ||
         Number(event.headers['content-length'])!==plan.control.published_bytes) halted=true;
      if(!halted) controls++;
    }
  }
  consume(plan.control,'first_control');
  const gaps=[60,150,300,600];
  for(let q=0;q<4;q++) for(let phase=0;phase<4;phase++) for(let i=0;i<8;i++) {
    consume(targets[q*8+(q+phase+i)%8],'target',gaps[phase]);
  }
  consume(plan.control,'last_control');
  assert.equal(cursor,events.length);
  assert.equal(active,summary.attempts);
  assert.equal(active,outcome.attempts);
  assert.equal(summary.skips,events.length-active);
  assert.equal(Boolean(outcome.halt),halted);
  assert.deepEqual(statuses,summary.statuses);
  assert.equal(controls,summary.controls);
  assert.equal(first.size,summary.present);
  const positive=new Set(), quarters=new Set(), transitions=[], repeats={};
  const bounds={30:0,120:0,300:0};
  for(const [id,present] of first) {
    const row=targets[id], absent=misses.get(id);
    assert.equal(row.id,id);
    positive.add(row.station); quarters.add(row.slot);
    if(absent!==undefined && absent<present) {
      transitions.push(id);
      for(const gap of [30,120,300]) {
        if(absent>=seconds(row.close_utc+gap)) {
          bounds[gap]++;
          if(gap===30) repeats[row.station]=(repeats[row.station]||0)+1;
        }
      }
    }
  }
  const reliable=Object.keys(repeats).filter(k=>repeats[k]>=2).sort();
  const adequate=controls===2 && !halted && first.size>=24 && positive.size>=6 && quarters.size>=3;
  const decision=adequate?(reliable.length>=2?'PROMISING':'STOP'):'INCONCLUSIVE';
  assert.equal(summary.decision,decision);
  assert.equal(summary.sites_with_presence,positive.size);
  assert.equal(summary.quarters_with_presence,quarters.size);
  assert.equal(summary.observed_transitions,transitions.length);
  assert.deepEqual(summary.at_least_s,bounds);
  assert.deepEqual(summary.repeated_sites,reliable);
  console.log('Reconstructed',active,'anonymous response records,',first.size,'present,',
              transitions.length,'qualified status changes,',decision);
}
const e={start_ns:100100000000n, end_ns:100900000000n, elapsed_ns:800000000n,
  status:200, target:100, headers:{age:null, date:'Thu, 01 Jan 1970 00:01:40 GMT','content-length':'8'}};
assert.deepEqual(assess(e),{lo:98000000000n,hi:103000000000n});
assert(!assess({...e,headers:{...e.headers,age:'1'}}));
assert(!assess({...e,headers:{...e.headers,date:null}}));
assert(!assess({...e,headers:{...e.headers,cached:true}}));
assert(!assess({...e,status:403}));
assert(!assess({...e,status:503}));
if (!process.argv.includes('--self-test')) audit();
