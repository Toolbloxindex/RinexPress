/* Independent UI regression check, including groups with no valid pairs. */
"use strict";
const fs = require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const E=require("../web/study.js");
const base=path.join(__dirname,"..");
const data=JSON.parse(fs.readFileSync(process.argv[2]||path.join(base,"build/web/study.json")));
const {rows,trials}=data;
const near=(x,y)=>assert(Math.abs(x-y)<1e-10,"UI disagrees with audited evidence");
let slices=0;
for(const trial of trials){
  const summary=JSON.parse(fs.readFileSync(path.join(base,"studies",trial.id,"summary.json")));
  for(const group of Object.keys(trial.groups)){
    const all=E.choose(rows,trial.id,group);
    const ref=(summary.groups||summary.cohorts)[group];
    const full=E.describe(all,"delivery","published"),best=E.describe(all,"delivery","best"),text=E.describe(all,"rxp","best");
    assert.equal(full.a,ref.delivery||ref.gross_archived);
    assert.equal(full.b,ref.published||ref.gross_published);
    assert.equal(best.n,ref.paired);
    assert.equal(text.n,best.n);
    near(text.median,ref.median_gain);
    if(trial.id!=="transfer"){
      near(best.median,ref.median_exact_vs_best);
      near(best.gross,ref.aggregate_exact_vs_best);
      assert.equal(best.wins,ref.exact_wins);
    }
    const families=["all",...new Set(all.map(x=>x.family))];
    for(const family of families)for(const mode of ["delivery","rxp"])for(const ref of ["published","generic","direct","best"]){
      const f=E.choose(rows,trial.id,group,family);
      const d=E.describe(f,mode,ref);
      assert.equal(d.n+d.missing,f.length);
      assert.deepEqual(E.search(f,mode,ref,"","win"),d.paired.filter(r=>r[mode]<r[ref]));
      assert.equal(E.search(f,mode,ref,"","loss").length,d.n-d.wins);
      assert.equal(E.search(f,mode,ref,"","literal").length,d.literal);
      assert.equal(E.search(f,mode,ref,f[0].station.toLowerCase(),"all")[0].id,f[0].id);
      assert.equal(E.search(f,mode,ref,"nonexistent_record","all").length,0);
      assert(d.savings.every((x,i,a)=>i===0||a[i-1]<=x));
      slices++;
    }
  }
}
assert.equal(E.describe([],"delivery","best").gross,null);
assert.equal(E.when({date:"2024366-12"}),"2024-12-31");
assert.equal(E.when({date:"2023001"}),"2023-01-01");
console.log("Reconciled",rows.length,"observations and",slices,"interactive combinations");
