/* Independent RXP1 and ARC1 framing for the local web demo.
   Uses the frozen C transform. All comparisons include both frame headers. */
"use strict";

function gzipHeader(x) {
  requireTrue(x.length >= 18 && isGzip(x) && x[2] === 8 && !(x[3] & 224), "Invalid gzip header.");
  let n = 10;
  if (x[3] & 4) n += 2 + dataView(x).getUint16(10, true);
  for (const flag of [8, 16]) if (x[3] & flag) {
    const end = x.indexOf(0, n);
    requireTrue(end >= n && end < Math.min(65535, x.length - 8), "Truncated gzip header.");
    n = end + 1;
  }
  if (x[3] & 2) n += 2;
  requireTrue(n <= 65535 && n + 8 < x.length, "Oversized gzip header.");
  return x.subarray(0, n);
}

async function makeCodec(wasm, getGoWriter) {
  const native = await nativeEngine(wasm);
  const empty = new Uint8Array();
  const goWriters = new Map();
  async function goBody(raw, kind = 2) {
    if (!goWriters.has(kind)) goWriters.set(kind, await getGoWriter(kind));
    return goWriters.get(kind)(raw);
  }

  async function innerPack(raw, mode, profile) {
    if (mode === 255 || raw.includes(0) || raw.includes(1) || raw.includes(2) || raw.includes(3)) mode = 255;
    const t = mode === 255 ? { meta: raw, symbols: empty, suffix: empty, lines: 0 } : native.transform(raw, mode);
    const layout = native.layout(t.meta);
    const h = new Uint8Array(53);
    h.set(ARC);
    h[4] = mode;
    const v = dataView(h);
    v.setUint32(5, raw.length, true);
    v.setUint32(9, t.meta.length, true);
    v.setUint32(13, t.symbols.length, true);
    v.setUint32(17, t.suffix.length, true);
    h.set(await digest(raw), 21);
    const body = concatBytes(layout, t.symbols, t.suffix);
    Object.assign(profile, { layout: layout.length, symbols: t.symbols.length, suffix: t.suffix.length,
      records: t.lines, mode, payloadBytes: raw.length });
    const check = (await digest(concatBytes(h, body))).slice(0, 16);
    return concatBytes(h, check, body);
  }

  async function innerOpen(x, profile) {
    requireTrue(x.length > INNER && equalBytes(x.subarray(0, 4), ARC), "The inner ARC1 header is missing.");
    const v = dataView(x);
    const mode = x[4], n = v.getUint32(5, true), a = v.getUint32(9, true);
    const b = v.getUint32(13, true), c = v.getUint32(17, true);
    requireTrue(n <= LIMIT, "The restored payload exceeds the 48 MiB browser limit. Use the CLI.");
    requireTrue((mode <= 129 || mode === 255) && a <= n && b <= n + 32 &&
      c <= 2 * n + 32 && b + c < x.length - INNER, "Invalid inner frame sizes.");
    const checksum = await digest(concatBytes(x.subarray(0, 53), x.subarray(INNER)));
    requireTrue(equalBytes(checksum.subarray(0, 16), x.subarray(53, INNER)), "Inner checksum mismatch.");
    const split = x.length - b - c;
    const meta = native.expand(x.subarray(INNER, split), a);
    let restored;
    if (mode === 255) {
      requireTrue(!b && !c && a === n, "Invalid literal data.");
      restored = meta;
    } else {
      restored = native.restore(meta, x.subarray(split, split + b), x.subarray(split + b), n, mode);
    }
    const rawHash = await digest(restored);
    requireTrue(equalBytes(rawHash, x.subarray(21, 53)), "The restored payload has the wrong checksum.");
    Object.assign(profile, { layout: split - INNER, symbols: b, suffix: c,
      mode, payloadBytes: n, payloadHash: hexBytes(rawHash) });
    return restored;
  }

  function gzip(header, body, raw) {
    const tail = new Uint8Array(8);
    const v = dataView(tail);
    v.setUint32(0, native.crc(raw), true);
    v.setUint32(4, raw.length, true);
    return concatBytes(header, body, tail);
  }

  async function recipe(source, raw, header) {
    const body = source.subarray(header.length, -8);
    if (equalBytes(body.subarray(-4), new Uint8Array([0, 0, 255, 255]))) {
      if (equalBytes(source, gzip(header, await goBody(raw), raw))) return [2, 0];
    }
    if (equalBytes(body.subarray(-6), new Uint8Array([0, 0, 255, 255, 3, 0]))) {
      if (equalBytes(source, gzip(header, await goBody(raw, 6), raw))) return [6, 5];
    }
    if (equalBytes(header.subarray(4, 8), new Uint8Array([0, 9, 110, 136]))) {
      if (equalBytes(source, gzip(header, await goBody(raw, 4), raw))) return [4, 5];
    }
    const levels = header[8] === 2 ? [9, 6, 1] : header[8] === 4 ? [1, 6, 9] : [6, 9, 1];
    for (const level of levels) {
      let trial = native.deflate(raw.subarray(0, 262144), level);
      if (raw.length > 262144) {
        if (trial.length >= 2048 && !equalBytes(trial.subarray(0, 1024), body.subarray(0, 1024))) continue;
        trial = native.deflate(raw, level);
      }
      if (equalBytes(source, gzip(header, trial, raw))) return [3, level];
    }
    if (header[9] === 255 && equalBytes(header.subarray(4, 8), new Uint8Array(4))) {
      if (equalBytes(source, gzip(header, await goBody(raw, 7), raw))) return [7, 5];
    }
    let legacy = native.deflate(raw.subarray(0, 262144), 6, true);
    if (raw.length > 262144) {
      if (legacy.length >= 2048 && !equalBytes(legacy.subarray(0, 1024), body.subarray(0, 1024))) return [0, 0];
      legacy = native.deflate(raw, 6, true);
    }
    if (equalBytes(source, gzip(header, legacy, raw))) return [5, 6];
    return [0, 0];
  }

  async function frame(kind, level, header, inner, original) {
    const head = new Uint8Array(56);
    head.set(MAGIC);
    head[4] = kind;
    head[5] = level;
    const v = dataView(head);
    v.setUint16(6, header.length, true);
    v.setBigUint64(8, BigInt(original.length), true);
    v.setBigUint64(16, BigInt(inner.length), true);
    head.set(await digest(original), 24);
    const check = await digest(concatBytes(head, header, inner));
    return concatBytes(head, check, header, inner);
  }

  async function encode(source, { payloadOnly = false, mode = 129, gzip128 = false, stage = () => {} } = {}) {
    requireTrue(source.length <= LIMIT, "This browser demo accepts files up to 48 MiB.");
    requireTrue(typeof gzip128 === "boolean", "gzip128 must be a boolean.");
    requireTrue(!gzip128 || !payloadOnly, "The 128 KiB writer requires an exact original archive.");
    requireTrue(Number.isInteger(mode) && ((mode >= 0 && mode <= 129) || mode === 255), "Invalid mode.");
    let original = source, raw = source, header = empty, kind = 1, level = 0;
    if (isGzip(source)) {
      stage("Opening gzip");
      raw = native.inflate(source);
      if (payloadOnly) original = raw;
      else {
        stage("Checking gzip reproduction");
        header = gzipHeader(source);
        [kind, level] = await recipe(source, raw, header);
        if (!kind && gzip128 && raw.length > 131072 &&
            equalBytes(source, gzip(header, native.deflate(raw, 6, false, true), raw))) {
          kind = 8;
          level = 6;
        }
      }
    }
    const profile = { payloadBytes: raw.length, payloadOnly };
    if (kind) {
      stage("Encoding observations");
      const inner = await innerPack(raw, mode, profile);
      if (inner.length + header.length < original.length) {
        return { archive: await frame(kind, level, header, inner, original), expected: original, profile };
      }
    }
    return { archive: await frame(0, 0, empty, original, original), expected: original,
      profile: { payloadBytes: raw.length, payloadOnly } };
  }

  async function inspect(x) {
    requireTrue(x.length >= HEADER && x.length <= LIMIT + HEADER, "Archive size outside the browser limits.");
    requireTrue(equalBytes(x.subarray(0, 4), MAGIC), "Choose a RinexPress RXP1 archive.");
    const v = dataView(x), kind = x[4], level = x[5];
    const n = v.getUint16(6, true), size = Number(v.getBigUint64(8, true));
    const m = Number(v.getBigUint64(16, true));
    requireTrue(kind <= 8 && size <= LIMIT && n + m <= size && HEADER + n + m === x.length &&
      (kind !== 0 || m === size) && ((kind <= 1) === (n === 0)), "Invalid RXP1 header or lengths.");
    requireTrue([[0], [0], [0], [1, 6, 9], [5], [6], [5], [5], [6]][kind].includes(level), "Invalid gzip level.");
    const check = await digest(concatBytes(x.subarray(0, 56), x.subarray(HEADER)));
    requireTrue(equalBytes(check, x.subarray(56, HEADER)), "Archive checksum mismatch. No data will be released.");
    const header = x.subarray(HEADER, HEADER + n);
    if (n) requireTrue(gzipHeader(concatBytes(header, new Uint8Array(10))).length === n, "Invalid retained gzip header.");
    return { kind, level, header, size, hash: x.subarray(24, 56), inner: x.subarray(HEADER + n) };
  }

  async function decode(blob, { payloadOnly = false, stage = () => {} } = {}) {
    stage("Checking archive");
    const r = await inspect(blob);
    const profile = { originalBytes: r.size, originalHash: hexBytes(r.hash), archiveBytes: blob.length,
      kind: r.kind, recipe: RECIPE[r.kind], level: r.level, headerBytes: r.header.length + HEADER + (r.kind ? INNER : 0) };
    let bytes = r.inner;
    if (r.kind) {
      stage("Decoding observations");
      const raw = await innerOpen(r.inner, profile);
      if (r.kind === 1) bytes = raw;
      else if (payloadOnly) return { bytes: raw, profile, sourceVerified: false };
      else {
        stage("Recreating gzip");
        const body = (r.kind === 3 || r.kind === 5 || r.kind === 8)
          ? native.deflate(raw, r.level, r.kind === 5, r.kind === 8) : await goBody(raw, r.kind);
        bytes = gzip(r.header, body, raw);
      }
    }
    stage("Verifying restored bytes");
    requireTrue(bytes.length === r.size && equalBytes(await digest(bytes), r.hash),
      "Recovered bytes differ from the original. Check the gzip writer version or extract the payload with the CLI.");
    if (!r.kind && payloadOnly && isGzip(bytes)) bytes = native.inflate(bytes);
    return { bytes, profile, sourceVerified: true };
  }

  async function roundtrip(input, options = {}) {
    const t = performance.now();
    const enc = await encode(input, options);
    const t1 = performance.now();
    const dec = await decode(enc.archive, { stage: options.stage });
    requireTrue(equalBytes(enc.expected, dec.bytes), "The round trip produced different bytes. No file was written.");
    const t2 = performance.now();
    const info = { ...enc.profile, ...dec.profile, encodeMs: t1 - t, decodeMs: t2 - t1,
      inputBytes: input.length, archiveHash: hexBytes(await digest(enc.archive)), comparison: "byte-for-byte" };
    return { bytes: enc.archive, profile: info, sourceVerified: dec.sourceVerified };
  }
  return { encode, decode, inspect, roundtrip, native };
}
