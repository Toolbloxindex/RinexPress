/* Independent calendar and service replay from projected prior identities and label text. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash}=require('node:crypto');
const dir=path.join(__dirname,'..','studies','stamps');
const read=f=>fs.readFileSync(path.join(dir,f));
const sha=blob=>createHash('sha256').update(blob).digest('hex');
const clocks=['generation','conversion_as_utc','mtime','modified'];
function epoch(y,m,d,h,mi,s) {
  const ms=Date.UTC(y,m-1,d,h,mi,s);
  const a=new Date(ms);
  if(a.getUTCFullYear()!==y || a.getUTCMonth()+1!==m || a.getUTCDate()!==d ||
     a.getUTCHours()!==h || a.getUTCMinutes()!==mi || a.getUTCSeconds()!==s) return null;
  return ms/1000;
}
function interpret(field,primary) {
  if(!field || field.count!==1) return null;
  const x=field.label;
  const iso=x.match(/^(\d{4})(\d\d)(\d\d) (\d\d)(\d\d)(\d\d)(?: ([A-Za-z0-9+-]{1,5}))?$/);
  let t, width=1;
  if(iso) {
    if((primary || iso[7]!==undefined) && iso[7]!=='UTC') return null;
    t=epoch(...iso.slice(1,7).map(Number));
  } else {
    if(primary) return null;
    const parts=x.match(/^(\d{1,2})-([A-Za-z]{3})-(\d\d|\d{4}) +(\d{1,2}):(\d\d)(?::(\d\d))?(?: +([A-Za-z0-9+-]{1,5}))?$/);
    if(!parts || (parts[7]!==undefined && parts[7]!=='UTC')) return null;
    const m='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(' ').indexOf(parts[2].toUpperCase())+1;
    let year=Number(parts[3]);
    if(parts[3].length===2) year+=year>=80?1900:2000;
    width=parts[6]===undefined?60:1;
    t=epoch(year,m,Number(parts[1]),Number(parts[4]),Number(parts[5]),Number(parts[6]||0));
  }
  return t===null?null:[t,width];
}
function audit(){
  const raw=read('labels.jsonl');
  const summary=JSON.parse(read('summary.json'));
  assert.equal(sha(raw),summary.labels_sha256);
  assert.equal(sha(read('environment.json')),summary.environment_sha256);
  const labels=raw.toString().trimEnd().split('\n').map(s=>JSON.parse(s));
  assert.equal(labels.length,2112);
  assert.equal(labels.filter(x=>x.issue===null).length,1854);
  const clocksByGroup=new Map(), headers=new Set(), days=new Set(), affected=[];
  let known=0,eligible=0;
  for(const x of labels) {
    const id=x.cohort;
    let details=clocksByGroup.get(id);
    if (!details) {
      details={assigned:0, available:0, lags:Object.fromEntries(clocks.map(k=>[k,[]])),
                 late:{}, order:{}};
      clocksByGroup.set(id,details);
    }
    details.assigned++;
    if(x.issue!==null) continue;
    details.available++;
    const close=Date.UTC(+x.date.slice(0,4),0,+x.date.slice(4),+x.slot.slice(0,2),
                         +x.slot.slice(2)+15)/1000;
    const markers={
      generation:interpret(x.rnx,true),
      conversion_as_utc:interpret(x.crx,false),
      mtime:x.gzip_mtime?[x.gzip_mtime,1]:null,
      modified:x.s3&&!x.header_error?[Date.parse(x.s3)/1000,1]:null
    };
    for(let i=0;i<clocks.length;i++) {
      const k=clocks[i], a=markers[k];
      if(!a)continue;
      details.lags[k].push(a[0]-close);
      for(const name of clocks.slice(i+1)){
        const b=markers[name];
        if(!b)continue;
        const key=k+'_to_'+name;
        const item=details.order[key]||={reversed:0,after_hour:0,n:0};
        item.n++;
        if(a[0]-b[0]>b[1]+4) item.reversed++;
        if(b[0]-a[0]>3604+a[1]) item.after_hour++;
      }
    }
    if(id!=='quarter-fresh') continue;
    eligible++;
    const old=x.earlier;
    const transfer=(old.bytes+1024)*8/16500;
    const overhead=5*(old.encode_cpu+old.verify_cpu)+old.decode_cpu+15;
    const slack=300-(900-old.last_ticks/1e7)-transfer-overhead;
    assert(slack>=0);
    if(markers.generation) {
      known++;
      headers.add(x.site); days.add(x.date);
      if(markers.generation[0]-close-2>slack) affected.push(x.key);
    }
    for(const k of clocks) {
      const val=markers[k];
      for(const extra of [0,60]) for(const dir of ['lower','upper']) {
        const name=k+'_'+dir+'_'+extra+'_late';
        const delta=dir==='lower'?(-2-extra):(2+extra+(val?val[1]:0));
        details.late[name]=(details.late[name]||0)+Number(Boolean(val && val[0]-close+delta>slack));
      }
    }
  }
  assert.equal(eligible,528);
  for (const [k,d] of clocksByGroup) {
    const target=summary.by_cohort[k];
    assert.equal(d.assigned,target.assigned);
    assert.equal(d.available,target.available);
    for(const name of clocks) {
      const t=target[name], vals=d.lags[name];
      assert.equal(vals.length,t.n);
      if(vals.length) {
        assert.equal(Math.max(...vals),t.max);
        assert.equal(Math.min(...vals),t.min);
        assert.equal(vals.filter(v=>v<0).length,t.negative);
      }
      for(const boundary of [30,120,300,3600]) {
        assert.equal(vals.filter(v=>v>=boundary).length,t.at_least[boundary]);
        assert.equal(vals.filter(v=>v>=boundary+2).length,t.conservative[boundary]);
      }
    }
    for(const [name,z] of Object.entries(d.order)) {
      assert.equal(target[name].elapsed_s.n,z.n);
      assert.equal(target[name].after_hour,z.after_hour);
      assert.equal(target[name].reversed,z.reversed);
    }
    if(k==='quarter-fresh') assert.deepEqual(d.late,target.late);
  }
  const status=known<476||headers.size<10||days.size!==2?'INCONCLUSIVE':
       affected.length>=27?'PROMISING':'STOP';
  assert.equal(summary.verdict,status);
  assert.deepEqual(summary.coverage,{explicit:known,sites:headers.size,dates:days.size});
  assert.deepEqual(summary.affected,affected);
  console.log('Reconstructed 2,112 assignments,',known,'explicit primary labels,',affected.length,'misses,',status);
}
const item=label=>({count:1,label});
assert.deepEqual(interpret(item('20260101 000000 UTC'),true),[1767225600,1]);
assert.deepEqual(interpret(item('01-Jan-26 00:00'),false),[1767225600,60]);
assert.equal(interpret(item('01-Jan-26 00:00'),true),null);
assert.equal(interpret(item('20260230 000000 UTC'),true),null);
assert.equal(interpret(item('20260228 000000 GPS'),true),null);
if(!process.argv.includes('--self-test'))audit();
