/* WebAssembly memory and I/O helpers. No network or filesystem dependencies.
   Browser and Node share this code for cross-build checks. */
"use strict";

const LIMIT = 48 * 1024 * 1024;
const RECIPE = ["stored", "compact-rinex", "gzip-go-1.26.12", "gzip-zlib", "gzip-go-1.27.5", "gzip-classic-32k", "gzip-parallel-1m", "gzip-kp-1.20.4", "gzip-128k"];
const MAGIC = new Uint8Array([82, 88, 80, 49]); // RXP1
const ARC = new Uint8Array([65, 82, 67, 49]); // ARC1
const HEADER = 88;
const INNER = 69;

function requireTrue(cond, msg) {
  if (!cond) throw new Error(msg);
}
function concatBytes(...pieces) {
  const dst = new Uint8Array(pieces.reduce((n, x) => n + x.length, 0));
  let pos = 0;
  for (const x of pieces) { dst.set(x, pos); pos += x.length; }
  return dst;
}
function equalBytes(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  for (let j = 0; j < a.length; j++) if (a[j] !== b[j]) return false;
  return true;
}
function dataView(x) { return new DataView(x.buffer, x.byteOffset, x.byteLength); }
function hexBytes(x) { return Array.from(x, b => b.toString(16).padStart(2, "0")).join(""); }
async function digest(x) {
  requireTrue(globalThis.crypto?.subtle, "This browser does not support local file checksums. Use an up-to-date desktop browser.");
  return new Uint8Array(await crypto.subtle.digest("SHA-256", x));
}
function isGzip(x) { return x[0] === 31 && x[1] === 139; }

async function nativeEngine(wasm) {
  const { instance } = await WebAssembly.instantiate(wasm, {});
  const e = instance.exports;
  e._initialize();
  requireTrue(e.codec_version() === 3, "The WebAssembly transform has an incompatible version.");
  function memoryScope(fn) {
    const ptrs = [];
    function alloc(n) {
      requireTrue(Number.isSafeInteger(n) && n >= 0 && n < 128 * 1024 * 1024, "Invalid workspace size.");
      const p = e.malloc(Math.max(1, n));
      requireTrue(p > 0, "Insufficient browser memory. Try a smaller file.");
      ptrs.push(p);
      return p;
    }
    function work() {
      const n = e.workspace_size(), ptr = alloc(n);
      new Uint8Array(e.memory.buffer, ptr, n).fill(0);
      return ptr;
    }
    function write(x) {
      const p = alloc(x.length);
      new Uint8Array(e.memory.buffer, p, x.length).set(x);
      return p;
    }
    function read(p, n) { return new Uint8Array(e.memory.buffer, p, n).slice(); }
    try { return fn(alloc, write, read, work); }
    finally { for (let i = ptrs.length - 1; i >= 0; i--) e.free(ptrs[i]); }
  }

  function transform(raw, mode) {
    return memoryScope((alloc, write, read, work) => {
      const n = raw.length;
      const src = write(raw);
      const meta = alloc(n + 1), sym = alloc(n + 32), tail = alloc(2 * n + 32);
      const stats = alloc(47 * 4);
      const rc = e.transform(0, mode, work(), src, n, meta, n, sym, n + 32, tail, 2 * n + 32, stats);
      requireTrue(rc === 0, "Unsupported input for the observation transform.");
      const [m, b, c, lines] = new Uint32Array(e.memory.buffer, stats, 4);
      requireTrue(m <= n && b <= n + 32 && c <= 2 * n + 32, "Invalid transform result.");
      return { meta: read(meta, m), symbols: read(sym, b), suffix: read(tail, c), lines };
    });
  }
  function restore(meta, symbols, suffix, n, mode) {
    return memoryScope((alloc, write, read, work) => {
      const dst = alloc(n + 1), stats = alloc(47 * 4);
      const rc = e.transform(1, mode, work(), write(meta), meta.length, dst, n,
        write(symbols), symbols.length, write(suffix), suffix.length, stats);
      requireTrue(rc === 0 && new Uint32Array(e.memory.buffer, stats, 1)[0] === n,
        "Could not reconstruct the observation stream.");
      return read(dst, n);
    });
  }
  function layout(x) {
    return memoryScope((alloc, write, read) => {
      const cap = e.layout_cap(x.length);
      const dst = alloc(cap);
      const n = e.layout_pack(write(x), x.length, dst, cap);
      requireTrue(n > 0 && n <= cap, "Could not encode the layout.");
      return read(dst, n);
    });
  }
  function expand(x, n) {
    return memoryScope((alloc, write, read) => {
      const dst = alloc(n + 1);
      requireTrue(e.layout_open(write(x), x.length, dst, n) === 1, "The layout stream is damaged.");
      return read(dst, n);
    });
  }
  function inflate(x) {
    requireTrue(x.length >= 18 && isGzip(x), "Incomplete gzip file.");
    const cap = dataView(x).getUint32(x.length - 4, true);
    requireTrue(cap <= LIMIT, "The uncompressed file exceeds the 48 MiB browser limit. Use the CLI.");
    return memoryScope((alloc, write, read) => {
      const dst = alloc(cap + 1);
      const n = e.gz_unpack(write(x), x.length, dst, cap + 1) - 1;
      requireTrue(n === cap, "Use a complete, single-member gzip file.");
      return read(dst, n);
    });
  }
  function deflate(x, level, classic = false, gzip128 = false) {
    return memoryScope((alloc, write, read) => {
      const cap = x.length + (x.length >> 8) + 1024;
      const dst = alloc(cap);
      const fn = gzip128 ? e.gz_deflate128 : classic ? e.rx_deflate : e.gz_deflate;
      requireTrue(typeof fn === "function", "The requested gzip writer is unavailable.");
      const n = fn(write(x), x.length, dst, cap, level);
      requireTrue(n > 0 && n <= cap, "Local DEFLATE failed.");
      return read(dst, n);
    });
  }
  function crc(x) {
    return memoryScope((_, write) => e.checksum(write(x), x.length) >>> 0);
  }
  return { transform, restore, layout, expand, inflate, deflate, crc };
}

async function startGo(wasm, kind = 2) {
  const key = ({ 2: "gzip126", 4: "gzip127", 6: "gzipParallel", 7: "gzipK20" })[kind];
  requireTrue(!!key, "Unknown Go writer.");
  const runtime = new Go();
  const { instance } = await WebAssembly.instantiate(wasm, runtime.importObject);
  const started = runtime.run(instance);
  if (!globalThis[key]) await started;
  const writer = globalThis[key];
  requireTrue(typeof writer === "function", "The Go gzip writer is unavailable.");
  return x => {
    const b = writer(x);
    requireTrue(b?.length > 18 && isGzip(b), "Go gzip reproduction failed.");
    return b.subarray(10, -8);
  };
}
