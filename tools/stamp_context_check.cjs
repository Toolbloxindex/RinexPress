/* Supplemental cross-check of the one post hoc UTC spelling and readiness arithmetic. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const dir = path.join(__dirname, '..', 'studies', 'stamps');
const read = f => fs.readFileSync(path.join(dir, f), 'utf8');
const report = JSON.parse(read('posthoc.json'));
const earlier = JSON.parse(read('summary.json'));
assert.equal(report.primary_decision,earlier.verdict);
assert.equal(report.labels_sha256,earlier.labels_sha256);
const entries = read('labels.jsonl').trimEnd().split('\n').map(s=>JSON.parse(s));
const grouped = {};
const waits = {};
function count(table, key, n=1) { table[key]=(table[key]||0)+n; }
for(const x of entries) {
  if(x.issue!==null) continue;
  const g=grouped[x.cohort]||={};
  count(g,'admitted');
  const end=Date.UTC(+x.date.slice(0,4),0,+x.date.slice(4),+x.slot.slice(0,2),+x.slot.slice(2)+15)/1000;
  let extra=null, p=x.rnx.label;
  if(x.rnx.state==='unparsed' && /^\d{8} \d\d:\d\d:\d\dUTC$/.test(p)) {
    const iso=p.slice(0,4)+'-'+p.slice(4,6)+'-'+p.slice(6,8)+'T'+p.slice(9,17)+'Z';
    const ms=Date.parse(iso);
    if(Number.isFinite(ms) && new Date(ms).toISOString().replace('.000Z','Z')===iso) {
      count(g,'extra_labels');
      extra=ms/1000;
    }
  }
  const main=x.rnx.state==='utc'&&x.rnx.scheme==='standard'?x.rnx.nominal:null;
  const program=main??extra;
  const compact=['unzoned','utc'].includes(x.crx.state)?x.crx.nominal:null;
  const same=compact!==null && x.gzip_mtime!==null &&
        x.gzip_mtime>=compact && x.gzip_mtime<compact+x.crx.resolution;
  if(same) count(g,'gzip_inside_compact_bin');
  if(program!==null) {
    count(g,'known_programs');
    if(program-end>=302) count(g,'program_lower_300');
  }
  if(x.cohort!=='quarter-fresh') continue;
  const b=x.earlier, age=900-b.last_ticks/1e7;
  const costs={
    zero_cost_ceiling: age,
    direct: age+15+x.published_bytes*8/16500,
    delivery: age+15+(b.bytes+1024)*8/16500+5*(b.encode_cpu+b.verify_cpu)+b.decode_cpu
  };
  const labels={none:end,canonical:main,colon_or_canonical:program,compact_as_utc:compact,
                gzip:x.gzip_mtime,aligned_if_utc:same?x.gzip_mtime:null,s3:null};
  for(const [name,t] of Object.entries(labels)) {
    const set=waits[name]||={};
    count(set,t===null?'unknown':'known');
    for(const delta of [0,60]) for(const side of ['lower','upper']) {
      const row=set[side+'_'+delta]||={};
      const width=name==='compact_as_utc'?x.crx.resolution:1;
      const change=side==='lower'?-delta-2:delta+width+2;
      for(const [route,cost] of Object.entries(costs)) {
        const penalty=name==='none'?0:Math.max(0,t+change-end);
        count(row,route,Number(t!==null&&cost+penalty<=300));
      }
    }
  }
}
for(const [cohort,got] of Object.entries(grouped)) {
  const expect=report.by_cohort[cohort];
  for(const k of ['admitted','known_programs','program_lower_300','extra_labels','gzip_inside_compact_bin'])
    assert.equal(got[k]||0,expect[k],cohort+' '+k);
}
for(const table of Object.values(waits)) {table.known||=0; table.unknown||=0;}
assert.deepEqual(waits,report.current_french);
console.log('Verified independent colon-date reading and 84 post hoc French deadline totals.');
