# RXP1 container

RXP1 holds a single file with an explicit size limit of 256 MiB. The compressor stores no filesystem name, path or executable instructions. The gzip header can contain a name supplied by the source. It is treated as opaque data. The decoder only writes the destination selected by its caller.

All integers in headers are unsigned and little-endian. Byte counts include any retained gzip header. Integrity checks detect accidental damage. They do not authenticate a sender.

## Outer envelope

| Offset | Width | Meaning |
|---:|---:|---|
| 0 | 4 | ASCII RXP1 |
| 4 | 1 | Recipe 0 through 3 |
| 5 | 1 | zlib level 1, 6 or 9 for recipe 3, zero otherwise |
| 6 | 2 | Gzip header length, zero for 0 and 1 |
| 8 | 8 | Restored file length |
| 16 | 8 | Content length |
| 24 | 32 | SHA-256 of restored bytes |
| 56 | 32 | SHA-256 of bytes 0–55 followed by bytes 88 through EOF |
| 88 | variable | Original gzip header if present, followed by content |

1. Recipe 0 stores the exact input. The output costs 88 extra bytes. The encoder chooses this for unknown gzip streams and whenever modeled content including the retained header would not be smaller than the input.
2. Recipe 1 stores an ARC1 frame of the text supplied to the encoder. With explicit payload-only mode, this is the unwrapped CRX text.
3. Recipe 2 stores an ARC1 frame plus a verified recipe for a single gzip member using the default [Go 1.26.12 writer](https://go.dev/dl/). The decoder keeps the old header, recreates the DEFLATE body and computes CRC32 and ISIZE from the exact payload.
4. Recipe 3 reproduces a single gzip member using the raw DEFLATE stream of zlib at the stored level. The original implementation and compatible streams can be checked with the included tests.

A recipe is accepted only when the trial reconstruction compares equal to every byte of the input. The release packaging should include its writer, since encoders may change across versions. If a helper is lost, the inner CRX can still be recovered and verified independently with `unpack --payload-only`. After restoring a delivery file, both its length and its full SHA-256 must match. Never switch to payload-only silently.

## Inner transform

The inner ARC1 frame begins with ASCII ARC1, a one-byte feature mask, four 32-bit sizes (raw, layout before Zstandard, arithmetic stream and suffix), the SHA-256 of the CRX text and 16 bytes of SHA-256 over all other inner bytes. A single checksummed Zstandard frame for the layout is followed by the arithmetic stream and bit-packed suffix. Mode 255 stores the raw bytes in that Zstandard frame. Modes 0–127 use bitwise combinations below. The normative implementation is [codec.c](../src/rinexpress/codec.c).

| Bit value | Function |
|---:|---|
| 1 | Estimate a shared phase and Doppler perturbation per epoch from preceding satellites |
| 2 | Infer integer signal-strength grids and reproduce rounding exactly |
| 4 | Second-order interfrequency phase and absolute Doppler prediction |
| 8 | Predict the previous observation mask and current quality flags with literal escapes |
| 16 | Use signaled [GLONASS channels](https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan) in carrier scaling |
| 32 | Update bounded integer linear predictions from earlier same-signal and same-satellite residuals |
| 64 | Learn whether signal strength applies to all observations or only phase and how thresholds are rounded |

The tuned encoder uses mode 127. The initial prototype used 15. Predictors use already reconstructed integers. An inaccurate prediction changes the storage cost and leaves the decoded bytes unchanged. The computation requires neither ephemerides nor a trained model. Log magnitude classes use adaptive cumulative counts. Lower bits bypass the model. The purpose of the magnitude model is to exploit variable noise without sending an extra scale parameter per satellite.

## Operating limits

This research format uses an in-memory block. It is intended for trusted research data. The parser targets Compact RINEX 3 observations with three-character satellite IDs and at most 64 described observables per constellation. Unsupported or unusual records may compress poorly. No general RINEX validator or random-access service is included. Restoring a gzip object costs an additional encoding pass. The separate payload benchmark excludes that pass. Keep original files independently for long-term custody.
