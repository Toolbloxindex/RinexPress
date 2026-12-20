/* Offline recalculation of the high-rate point estimates in a second language.
   This process reads JSON only. It never loads an archive, native code or data. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const folder = path.join(__dirname, "..", "studies");
const bytes = name => fs.readFileSync(path.join(folder, name));
const json = name => JSON.parse(bytes(name));
const hash = name => crypto.createHash("sha256").update(bytes(name)).digest("hex");
const sum = (rows, f) => rows.reduce((a, v) => a + f(v), 0);
const sorted = a => a.slice().sort((x, y) => x - y);
const near = (a, b) => assert(Number.isFinite(a) && Number.isFinite(b) &&
  Math.abs(a-b) <= Math.max(1, Math.abs(a), Math.abs(b)) * 1e-10,
  String(a) + " versus " + String(b));
const groups = (rows, key) => {
  const values = new Map();
  for (const r of rows) {
    const group = key(r);
    if (!values.has(group)) values.set(group, []);
    values.get(group).push(r);
  }
  return values;
};

function locked(name) {
  const file = name + "/plan.json";
  const lock = json(name + "/plan.lock.json");
  assert.equal(hash(file), lock.sha256);
  assert.deepEqual(json(file), lock.snapshot);
}

function join(inputs, measurements) {
  const records = inputs.filter(x => x.role === "main");
  assert.equal(records.length, measurements.length);
  return records.map((input, n) => {
    const row = measurements[n];
    for (const field of ["id", "site", "published_bytes", "crx_bytes",
                         "crx_sha256", "source_sha256"]) {
      assert.equal(row[field], input[field]);
    }
    const pack = row.methods.delivery;
    for (const tag of ["text", "delivery"]) {
      const m = row.methods[tag];
      assert.equal(m.verified, true);
      assert.match(m.sha256, /^[0-9a-f]{64}$/);
      assert(Number.isSafeInteger(m.size) && m.size > 0);
      for (const stage of [m.encode, m.verify, m.decode]) {
        assert(Number.isFinite(stage.cpu_s) && stage.cpu_s >= 0);
      }
    }
    assert.equal(pack.payload_verified, true);
    if (pack.recipe === "stored") assert.equal(pack.size, input.published_bytes + 88);
    return {input, original: input.published_bytes, packed: pack.size,
      sender: pack.encode.cpu_s + pack.verify.cpu_s, reader: pack.decode.cpu_s};
  });
}

function compare(rows, setup, rate, cached, cold) {
  const original = sum(rows, r => r.original);
  const objectBytes = sum(rows, r => r.packed);
  const outbound = objectBytes + rows.length * 256 + (cold ? 3354701 : 0);
  const before = cached ? 0 : sum(rows, r => r.sender);
  const after = sum(rows, r => r.reader) + (cold ? setup : 0);
  const total = before + after + outbound * 8e-6 / rate;
  const direct = original * 8e-6 / rate;
  return {outbound, total, direct, gain: 1 - total / direct};
}

function verifyBatch(rows, setup, exact) {
  assert.equal(exact.original, sum(rows, r => r.original));
  assert.equal(exact.packed, sum(rows, r => r.packed));
  for (const cold of [true, false]) {
    for (const cached of [true, false]) {
      const target = exact[cold ? "cold" : "installed"][cached ? "cached" : "one_off"];
      for (const rate of [0.5, 1, 2, 5, 20, 100]) {
        const c = compare(rows, setup, rate, cached, cold);
        assert.equal(c.outbound, target.transfer_bytes);
        const t = target.scenarios[String(rate)];
        near(c.total, t.total_s);
        near(c.direct, t.direct_s);
        near(c.gain, t.gain);
      }
    }
  }
}

function serial() {
  locked("relay");
  const inputs = json("relay/inputs.json");
  assert.equal(inputs.length, 528);
  assert.deepEqual(inputs.filter(x => x.role === "loopback"), json("relay/loopback.json"));
  for (const field of ["id", "crx_sha256", "source_sha256"]) {
    assert.equal(new Set(inputs.map(x => x[field])).size, 528);
  }
  const host = json("relay/host.json");
  for (const field of ["plan.json", "inventory.json", "selection.json", "inputs.json"]) {
    assert.equal(hash("relay/" + field), host.study[field]);
  }
  assert.equal(host.receiver.bytes, 3354701);
  assert.equal(host.receiver.sha256,
    "46526979610426f5e63c3f8ec1435f4137ffef2d813e243c1c03452e4bd3cdd6");
  const setup = json("relay/setup.json");
  assert.equal(setup.fingerprint, host.fingerprint);
  assert.equal(setup.samples.length, 3);
  const s = sorted(setup.samples.map(x => x.cpu_s))[1];
  const full = json("relay/summary.json");
  near(full.setup_cpu_s, s);
  const m = bytes("relay/measurements.jsonl").toString("utf8").trim().split(/\r?\n/).map(x => JSON.parse(x));
  assert(m.every(x => x.fingerprint === host.fingerprint));
  const rows = join(inputs, m);
  assert.equal(rows.length, 512);
  assert.equal(sum(rows, r => r.original), 302296539);
  const days = groups(rows, r => r.input.group);
  const sites = groups(rows, r => r.input.site);
  assert.equal(days.size, 8);
  assert.equal(sites.size, 64);
  assert.equal(new Set(inputs.map(x => x.site)).size, 68);
  for (const station of sites.values()) {
    assert.equal(station.length, 8);
    assert.equal(new Set(station.map(r => r.input.group)).size, 1);
    assert.equal(new Set(station.map(r => r.input.slot)).size, 8);
  }
  const inventory = json("relay/inventory.json");
  verifyBatch(rows, s, full.exact);
  const wins = [0, 0];
  let volume = true;
  for (const [day, group] of days.entries()) {
    assert.equal(group.length, 64);
    verifyBatch(group, s, full.days.find(d => d.group === day).exact);
    if (inventory[day].volume.nominal < 1e9) volume = false;
    if (compare(group, s, 1, false, true).gain > 0) wins[0]++;
    if (compare(group, s, 5, true, true).gain > 0) wins[1]++;
  }
  const savings = [compare(rows, s, 1, false, true).gain, compare(rows, s, 5, true, true).gain];
  const pass = volume && 5*full.exact.packed <= 3*full.exact.original &&
    savings.every(g => g >= 0.1) && wins.every(n => n >= 7) &&
    full.intervals.one_off_1[0] > 0 && full.intervals.cached_5[0] > 0;
  assert.equal(full.status, pass ? "PROMISING" : "STOP");
  console.log("Serial", full.status, "216 scenarios verified. Gains", savings, "dates", wins);
  return rows;
}

function timing(r, epoch) {
  for (const key of ["id", "source_sha256", "crx_sha256"]) assert.equal(epoch[key], r.input[key]);
  if (epoch.issue) return [null, null];
  assert(Number.isInteger(epoch.last_ticks) && epoch.last_ticks >= 0 && epoch.last_ticks < 9e9);
  const reserve = 915 - epoch.last_ticks/1e7;
  return [reserve + r.original / 2062.5,
    reserve + 5*r.sender + r.reader + (r.packed+1024)/2062.5];
}

function windowCheck(rows) {
  locked("window");
  const result = json("window/summary.json");
  const stamps = json("window/epochs.json").observations;
  const arrivals = json("window/arrivals.json");
  assert.equal(stamps.length, rows.length);
  assert.equal(arrivals.length, rows.length);
  assert.equal(result.epochs_sha256, hash("window/epochs.json"));
  assert.equal(result.receipts_sha256, hash("relay/measurements.jsonl"));
  assert.equal(result.sample_sha256, hash("relay/inputs.json"));
  const counts = [0, 0];
  for (const [i, r] of rows.entries()) {
    assert.equal(arrivals[i].id, r.input.id);
    for (const [j, value] of timing(r, stamps[i]).entries()) {
      const hit = value !== null && value <= 300;
      const record = arrivals[i][j ? "delivery" : "direct"];
      if (value === null) assert.equal(record.seconds, null);
      else near(record.seconds, value);
      assert.equal(record.in_time, hit);
      if (hit) counts[j]++;
    }
  }
  assert.equal(result.primary.direct, counts[0]);
  assert.equal(result.primary.proposed, counts[1]);
  near(result.primary.difference, (counts[1] - counts[0]) / rows.length);
  const pass = counts[1]*100 >= 95*rows.length && 5*(counts[1] - counts[0]) >= rows.length &&
    result.intervals.difference[0] > 0;
  assert.equal(result.status, pass ? "PROMISING" : "STOP");
  console.log("Deadline", result.status, "1024 arrival decisions verified. On time", counts);
}

function controls() {
  const input = {id: 0, role: "main", site: "TEST", published_bytes: 585750,
    crx_bytes: 1e6, source_sha256: "f".repeat(64), crx_sha256: "d".repeat(64)};
  const stage = {cpu_s: 0};
  const item = {verified: true, payload_verified: true, sha256: "a".repeat(64), size: 584726,
    encode: stage, decode: stage, verify: stage};
  const m = {...input, methods: {text: item, delivery: item}};
  const r = join([input], [m])[0];
  const epoch = {...input, last_ticks: 899e7};
  assert.deepEqual(timing(r, epoch), [300, 300]);
  assert(timing({...r, packed: r.packed+1}, epoch)[1] > 300);
  assert.deepEqual(timing(r, {...epoch, issue: "missing"}), [null, null]);
  assert.throws(() => timing(r, {...epoch, id: 1}));
  assert.throws(() => join([input], [{...m, source_sha256: input.crx_sha256}]));
  assert.throws(() => join([input], [{...m, methods: {...m.methods,
    delivery: {...item, payload_verified: false}}}]));
  assert(compare([r], 0, 1, true, true).gain < 0);
  assert(compare([r], 0, 1, true, false).gain > 0);
}

controls();
if (process.argv[2] === "--test") console.log("Boundary and mismatch checks passed.");
else {
  assert(process.argv.length === 2 || process.argv[2] === "--serial");
  const rows = serial();
  if (process.argv[2] !== "--serial") windowCheck(rows);
  console.log("The bootstrap bounds were read from the receipts. Use Python to rerun resampling.");
}
