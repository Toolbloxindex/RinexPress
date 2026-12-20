/* Dedicated worker for one local operation. Discard its heap after each job. */
"use strict";

const ENGINE_DATA = "@@ENGINE@@";
const GO_DATA = "@@DEFLATE@@";
const GO_DATA27 = "@@DEFLATE27@@";
const GO_PARALLEL = "@@PARALLEL@@";
const GO_KP20 = "@@KP20@@";
const WRITERS = {2: GO_DATA, 4: GO_DATA27, 6: GO_PARALLEL, 7: GO_KP20};
async function bytesFromAsset(encoded) {
  requireTrue(typeof DecompressionStream === "function", "Use a recent browser with gzip and WebAssembly support.");
  const s = atob(encoded), a = new Uint8Array(s.length);
  for (let i=0; i<s.length; i++) a[i]=s.charCodeAt(i);
  const stream = new Blob([a]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function stage(name) { self.postMessage({ type: "progress", name }); }
self.onmessage = async event => {
  try {
    const { input, open, payloadOnly, gzip128 = false } = event.data;
    const source = new Uint8Array(input);
    stage("Starting local codec");
    const codec = await makeCodec(await bytesFromAsset(ENGINE_DATA), async kind =>
      startGo(await bytesFromAsset(WRITERS[kind]), kind));
    let result;
    if (open) {
      const t0 = performance.now();
      result = await codec.decode(source, { payloadOnly, stage });
      result.profile.decodeMs = performance.now() - t0;
      result.profile.archiveHash = hexBytes(await digest(source));
      result.profile.resultHash = hexBytes(await digest(result.bytes));
      result.profile.resultBytes = result.bytes.length;
    } else {
      result = await codec.roundtrip(source, {payloadOnly,gzip128,stage});
    }
    const bytes = result.bytes.slice();
    self.postMessage({type:"result",profile:result.profile,buffer:bytes.buffer,sourceVerified:result.sourceVerified},[bytes.buffer]);
  } catch (e) {
    self.postMessage({type:"failed", error:e?.message || "The local codec stopped unexpectedly."});
  }
};
