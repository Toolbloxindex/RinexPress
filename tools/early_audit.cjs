/* Independent forward replay, integer lower bounds and threshold audit. No network. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const root = path.join(__dirname, '..', 'studies');
const ns = 1e9, end = 900 * ns, allowance = 15 * ns;
function read(name) { return fs.readFileSync(path.join(root, name)); }
function rows(name) { return read(name).toString().trimEnd().split('\n').map(s => JSON.parse(s)); }
function sha(x) { return createHash('sha256').update(x).digest('hex'); }
function wire(n, rate) {
  return Number((BigInt(n) * 8000000000n + BigInt(rate) - 1n) / BigInt(rate));
}
function solve(data, rate, delay) {
  let cpu = 0;
  let queue = [];
  for (const j of data.jobs) {
    cpu = Math.max(cpu, j.close ? end : 0, j.ticks * 100 + delay * ns) + j.sender_ns * 5;
    queue.push([cpu, wire(j.wire_bytes, rate)]);
  }
  // Start at the link's given opening instant and replay every separate release.
  function arrival(when) {
    for (const [ready, duration] of queue) when = Math.max(ready, when) + duration;
    return when + allowance + data.receiver_ns;
  }
  // The maximum feasible opening instant, calculated by binary search to 1 ns.
  function latest(limit) {
    if (arrival(0) > limit) return null;
    let left = 0, right = limit + 1;
    while (right > left + 1) {
      let mid = Math.floor((left + right) / 2);
      if (arrival(mid) > limit) right = mid;
      else left = mid;
    }
    assert(arrival(left) <= limit && arrival(right) > limit);
    return left;
  }
  return {arrival, latest, occupied: queue.reduce((a, x) => a + x[1], 0)};
}
function csv(file) {
  const lines = read(file).toString().trimEnd().split('\n');
  const keys = lines.shift().split(',');
  const all = new Map();
  for (const line of lines) {
    const cols = line.split(',');
    assert.equal(cols.length, keys.length);
    const record = Object.fromEntries(keys.map((k, i) => [k, cols[i]]));
    const key = record.id + ':' + record.route;
    assert(!all.has(key));
    all.set(key, record);
  }
  return all;
}
function compare(got, expected) {
  if (expected === null) assert.equal(got, '');
  else assert.equal(got, String(expected));
}
function lead(t) { return t === null ? null : Math.max(0, end - t); }
function audit() {
  const summary = JSON.parse(read('early/summary.json'));
  assert.equal(sha(read('early/measurements.jsonl')), summary.measurements_sha256);
  assert.equal(sha(read('early/environment.json')), summary.environment_sha256);
  const old = new Map(rows('quarter/measurements.jsonl').map(p => [p.id, p]));
  const assigned = JSON.parse(read('quarter/inputs.json')).filter(p => p.exposure === 'fresh');
  const files = rows('early/measurements.jsonl');
  const windows = csv('early/windows.csv');
  assert.equal(files.length, 528);
  assert.equal(windows.size, 3 * files.length);
  assert.deepEqual(files.map(r => r.id), assigned.map(r => r.id));
  const valid = files.filter(r => !r.clock_error && Object.values(r.routes).every(d => !d.failure));
  const sites = new Set(valid.map(r => old.get(r.id).site));
  const coverage = valid.length >= 510 && sites.size === 11 &&
    ['2026352','2026353'].every(date => valid.filter(r => old.get(r.id).group === date).length >= 240);
  assert.equal(summary.coverage, coverage);
  let verdict;
  for (const route of ['known','held','body']) {
    let bad = 0, total = 0, near = new Map();
    const counts = {};
    for (const rate of [5500,11000,16500,22000,44000]) {
      for (const delay of [0,30,60]) {
        counts[rate + '/' + delay] = Object.fromEntries([0,30,60,120,300,900].map(n => [n,0]));
      }
    }
    for (const [i, r] of files.entries()) {
      const row = windows.get(r.id + ':' + route);
      const oldRow = old.get(r.id);
      const target = oldRow.clock.last_ticks * 100 + 300 * ns;
      const packed = oldRow.methods.delivery;
      assert.equal(row.site, oldRow.site);
      assert.equal(row.source, assigned[i].source);
      compare(row.deadline_ns_after_close, target - end);
      compare(row.direct_ns_after_close, wire(oldRow.published_bytes, 16500) + allowance);
      const delivery = Math.round(ns * ((packed.encode.cpu_s + packed.verify.cpu_s) * 5 +
        packed.decode.cpu_s)) + wire(packed.size + 1024, 16500) + allowance;
      assert(Math.abs(Number(row.delivery_ns_after_close) - delivery) <= 1);
      const data = r.routes[route];
      if (!data || data.failure) {
        if (data && data.failure) bad++;
        compare(row.early_120_success, 0);
        continue;
      }
      assert.equal(data.source_sha256, oldRow.source_sha256);
      assert.equal(data.crx_sha256, oldRow.crx_sha256);
      let bytes = 0;
      const seen = new Set();
      for (const block of data.jobs) {
        assert(!seen.has(block.block));
        seen.add(block.block);
        assert.equal(block.close, block.final ||
          (route === 'held' && block.start < r.header_bytes + 32768));
        assert(block.ticks >= oldRow.clock.first_ticks && block.ticks <= oldRow.clock.last_ticks);
        bytes += block.wire_bytes;
      }
      compare(row.early_wire_bytes, bytes);
      if (route !== 'body') assert.equal(bytes, oldRow.published_bytes + 64 * seen.size + 1024);
      total += bytes;
      for (const [name, counter] of Object.entries(counts)) {
        const [rate, delay] = name.split('/').map(Number);
        const plan = solve(data, rate, delay);
        for (const t of Object.keys(counter)) if (plan.arrival(end - t * ns) <= target) counter[t]++;
      }
      const plan = solve(data, 16500, 0);
      const finish = plan.arrival(end - 120 * ns);
      compare(row.early_120_ns_after_close, finish - end);
      compare(row.early_120_success, Number(finish <= target));
      compare(row.earliest_finish_ns_after_close, plan.arrival(0) - end);
      compare(row.wire_ns, plan.occupied);
      const start = plan.latest(target);
      compare(row.minimum_lead_ns, lead(start));
      compare(row.latest_start_ns_after_close, start === null ? null : start - end);
      compare(row.match_delivery_lead_ns, lead(plan.latest(end + Number(row.delivery_ns_after_close))));
      near.set(row.site, (near.get(row.site) || 0) + Number(finish <= target));
    }
    const report = summary.early[route];
    assert.equal(total, report.wire_bytes);
    for (const [name, counter] of Object.entries(counts)) {
      assert.deepEqual(counter, report.scenarios[name].success);
    }
    const enough = [...near.values()].filter(n => n >= 44).length;
    assert.equal(enough, report.sites_at_90);
    const status = bad ? 'STOP' : !coverage ? 'INCONCLUSIVE' :
      counts['16500/0'][120] >= 502 && enough >= 9 ? 'PROMISING' : 'STOP';
    assert.equal(status, report.verdict);
    if (route === 'held') verdict = status;
  }
  assert.equal(summary.verdict, verdict);
  console.log('Verified 528 fixed assignments, 1,584 timing windows, all 270 schedule counts and', verdict);
}
if (process.argv[2] === '--self-test') {
  const job = {ticks: 0, close: false, sender_ns: 0, wire_bytes: 125000};
  const data = {jobs: [job], receiver_ns: 0};
  const p = solve(data, 1000000, 0);
  assert.equal(p.latest(16 * ns), 0);
  assert.equal(p.latest(16 * ns - 1), null);
  assert.equal(p.latest(end + 16 * ns), end);
  assert.equal(solve(data, 1000000, 60).latest(76 * ns), 60 * ns);
  assert.equal(solve(data, 1000000, 60).latest(76 * ns - 1), null);
  console.log('Forward schedule and 1 ns binary search controls passed.');
} else audit();
