/* Rebuild the declaration threshold and size policy directly from the pinned receipts. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const root = path.join(__dirname, '..', 'studies');
const dir = path.join(root, 'guard');
const sha = x => createHash('sha256').update(x).digest('hex');
const read = (d, file) => fs.readFileSync(path.join(d, file));
const obj = (d, f) => JSON.parse(read(d, f));
const lines = (d, f) => read(d, f).toString().trimEnd().split('\n').map(s => JSON.parse(s));
function flag(order) {
  const count = Object.values(order).reduce((a,b) => a+b, 0);
  return count >= 24 && order[3] >= 8 && [0,1,2].reduce((a,k) => a+(order[k] || 0),0) >= 8;
}
function audit() {
  const opt = process.argv.indexOf('--rivals');
  const rivals = opt > 0 ? path.resolve(process.argv[opt+1]) : path.join(root, 'rivals');
  const summary = obj(dir, 'summary.json');
  assert.equal(sha(read(dir,'prefixes.jsonl')),summary.prefixes_sha256);
  assert.equal(sha(read(dir,'environment.json')),summary.environment_sha256);
  const receipts = lines(dir,'prefixes.jsonl');
  const prior = [...lines(rivals,'measurements.jsonl'), ...lines(path.join(root,'tracks'),'measurements.jsonl')];
  const csv = read(dir,'by_case.csv').toString().trimEnd().split('\n');
  const keys = csv.shift().split(',');
  assert.equal(csv.length,150);
  assert.equal(receipts.length,150);
  assert.equal(prior.length,150);
  const totals = {};
  const misses=[], lost=[], harmful=[];
  let detected=0, expansions=0, guards=0;
  for (const [i,line] of csv.entries()) {
    const cols=line.split(',');
    const row=Object.fromEntries(keys.map((k,j)=>[k,cols[j]]));
    const s=receipts[i], input=prior[i];
    assert.equal(s.key,row.key);
    assert.equal(s.source_sha256,input.input_sha256);
    assert.equal(s.crx_sha256,input.crx_sha256);
    const flagged=flag(s.declarations.orders || {});
    const original=input.published_bytes;
    const rxp=input.methods.rxp.size;
    const minimum=Math.min(original,...Object.entries(input.methods)
      .filter(([k])=>!['rxp','arc','delivery','arc_delivery'].includes(k))
      .map(([,d])=>d.size));
    assert.equal(Number(row.observation_min),minimum);
    assert.equal(Number(row.flagged),Number(flagged));
    if(rxp>=original) {
      expansions++;
      if(flagged) detected++; else misses.push(s.key);
    } else if(flagged) {
      lost.push(s.key);
      if(10*rxp<=9*original) harmful.push(s.key);
    }
    const sizes={
      rxp, pre_skip:flagged?original:rxp,
      post_check:Math.min(original,rxp),
      post_1024:Math.min(original,rxp+1024),
      both:flagged?original:Math.min(original,rxp),
      fallback_zstd9:rxp>=original?Math.min(input.methods.zstd9.size,original):rxp,
      fallback_ppmd8:rxp>=original?Math.min(input.methods.ppmd8.size,original):rxp
    };
    guards++;
    if (i<101) {
      sizes.delivery=input.methods.delivery.size;
      sizes.delivery_checked=Math.min(original,sizes.delivery);
      sizes.delivery_checked_1024=Math.min(original,sizes.delivery+1024);
      guards++;
    }
    for(const [k,v] of Object.entries(sizes)) {
      assert.equal(Number(row[k]),v,k);
      for(const panel of ['all',row.subset,...(row.subset==='dates'&&input.deep?['deep-dates']:[])]) {
        totals[panel] ||= {};
        totals[panel][k] = (totals[panel][k] || 0)+v;
      }
    }
  }
  for(const [panel,stats] of Object.entries(totals)) for(const [k,b] of Object.entries(stats)) {
    assert.equal(summary.panels[panel].policies[k].original.bytes,b);
  }
  assert.deepEqual(summary.misses,misses);
  assert.deepEqual(summary.lost,lost);
  assert.deepEqual(summary.lost_tenth,harmful);
  assert.equal(summary.nonshrinking,expansions);
  assert.equal(summary.caught,detected);
  assert.equal(summary.bounds_checked,guards);
  const verdict=expansions<3?'INCONCLUSIVE':
    detected*10>=expansions*9&&!harmful.length?'PROMISING':'STOP';
  assert.equal(verdict,summary.verdict);
  console.log('Recalculated',guards,'bounds,',expansions,'nonshrinking text cases,',harmful.length,
              'mistaken skips above threshold,',verdict);
}
assert(flag({3:8,1:8,0:8}));
assert(!flag({3:100,1:7}));
assert(!flag({3:10,1:10}));
assert(!flag({}));
if(!process.argv.includes('--self-test')) audit();
