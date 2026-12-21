/* Independent integer inequalities for the supplementary post hoc size limits. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const get = name => fs.readFileSync(path.join(__dirname,'..','studies','visibility',name),'utf8');
// These two restricted tables contain only simple ASCII identifiers and numbers.
function rows(name) {
  const csv = get(name).trimEnd();
  assert(!csv.includes('"'));
  const [names,...body] = csv.split('\n');
  const keys=names.split(',');
  return body.map(line=>{
    const values=line.split(',');
    assert.equal(values.length,keys.length);
    return Object.fromEntries(keys.map((k,i)=>[k,values[i]]));
  });
}
function toNs(text) {
  if(text==='') return null;
  assert(/^-?\d+(\.\d{1,9})?$/.test(text));
  const [whole,part='']=text.replace('-','').split('.');
  return BigInt(whole+part.padEnd(9,'0'))*(text.startsWith('-')?-1n:1n);
}
const truth = b => b?'True':'False';
const obs=rows('observed.csv'), supp=rows('posthoc.csv');
assert.equal(obs.length,32);
assert.equal(supp.length,128);
const used=new Set();
for(const row of supp) {
  const baseline=obs[+row.id];
  assert.equal(row.station,baseline.station);
  assert.equal(row.slot,baseline.slot);
  const mark=row.id+'|'+row.case;
  assert(!used.has(mark));
  used.add(mark);
  const wait={
    at_close:0n, fixed_120:120000000000n, as_checked:toNs(baseline.first_presence_upper_s),
    as_modified:toNs(baseline.modified_s)
  }[row.case];
  assert.notEqual(wait,undefined);
  assert.equal(row.announced_bytes,baseline.announced_bytes);
  if(!row.announced_bytes || wait===null) {
    for(const k of Object.keys(row).slice(5)) assert.equal(row[k],'');
    continue;
  }
  assert.equal(row.wait_ns,String(wait));
  // Enforce L <= maximum whole bytes and L+1 > maximum by cross multiplication.
  function audit(limit,reserve,framing) {
    const ticks=(300000000000n-reserve-(wait<0n?0n:wait))*16500n;
    const time=(BigInt(limit)+framing)*8000000000n;
    assert(BigInt(limit)>=0n);
    assert(BigInt(limit)===0n || time<=ticks);
    assert(time+8000000000n>ticks);
  }
  audit(row.wire_only_limit,0n,0n);
  audit(row.limit_with_reserve,15000000000n,1024n);
  const cap=+row.limit_with_reserve, n=+row.announced_bytes;
  assert.equal(row.direct_with_reserve,truth(n<=cap));
  assert.equal(row.half_with_reserve,truth(n<=2*cap));
  const reduction=Math.max(0,100-100*cap/n);
  assert(Math.abs(reduction-(+row.minimum_reduction_pct_with_reserve))<1e-10);
}
console.log('Verified',used.size,'post hoc assignment and payload-ceiling cases.');
