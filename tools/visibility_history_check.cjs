/* Independent UTC day-of-year arithmetic on the earlier modification labels. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const read = f=>fs.readFileSync(path.join(__dirname,'..','studies',f),'utf8');
const stations=new Set(JSON.parse(read('visibility/selection.json')).assignments.map(x=>x.station));
const expected=new Set(Object.values(JSON.parse(read('australia/inventory.json'))).flat()
  .filter(n=>stations.has(n.slice(0,4)) && n[10]==='S'));
const csv = f=>read('visibility/'+f).trimEnd().split('\n').slice(1).map(l=>l.split(','));
const labels=new Map();
for(const [name,modified] of csv('prior.csv')) {
  assert(expected.delete(name));
  const code=name.slice(0,4), text=name.split('_')[2];
  const close=Date.UTC(+text.slice(0,4),0,+text.slice(4,7),+text.slice(7,9),+text.slice(9)+15);
  const delta=(Date.parse(modified)-close)/1000;
  assert(Number.isFinite(delta));
  if(!labels.has(code)) labels.set(code,[]);
  labels.get(code).push([text,delta]);
}
assert.equal(expected.size,0);
const sorted=x=>x.slice().sort((a,b)=>a-b);
const median=x=>(sorted(x)[x.length/2-1]+sorted(x)[x.length/2])/2;
const seen=new Set();
for(const [station,...metrics] of csv('prior_summary.csv')) {
  assert(!seen.has(station));
  seen.add(station);
  const group=labels.get(station).sort((a,b)=>a[0].localeCompare(b[0]));
  const lags=group.map(x=>x[1]);
  assert.equal(lags.length,32);
  assert.deepEqual(metrics.map(Number),[
    32, Math.min(...lags),median(lags),median(lags.slice(-4)),Math.max(...lags),
    lags.filter(x=>x<=120).length,lags.filter(x=>x>600).length,
    lags.filter(x=>x>86400).length
  ]);
  console.log(station,'older days over 24h', [...new Set(group.filter(x=>x[1]>86400)
    .map(x=>x[0].slice(0,7)))]);
}
assert.deepEqual(seen,stations);
console.log('Verified old inventory keys and 256 modification labels.');
