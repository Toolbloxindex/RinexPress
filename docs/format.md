# RXP1 container

RXP1 holds a single file with an explicit size limit of 256 MiB. The compressor stores no filesystem name, path or executable instructions. The gzip header can contain a name supplied by the source. It is treated as opaque data. The decoder only writes the destination selected by its caller.

All integers in headers are unsigned and little-endian. Byte counts include any retained gzip header. Integrity checks detect accidental damage. They do not authenticate a sender.

## Outer envelope

| Offset | Width | Meaning |
|---:|---:|---|
| 0 | 4 | ASCII RXP1 |
| 4 | 1 | Recipe 0 through 7 |
| 5 | 1 | Level 0 for 0–2, 1/6/9 for 3, 5 for 4, 6 for 5 and 5 for 6–7 |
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

5. Recipe 4 uses the Go 1.27.5 writer with explicit level 5. The Go default yielded a different stream.
6. Recipe 5 uses the optional modified zlib 1.3.2 classic writer at level 6. The build [isolates the symbols](../tools/build_compat.py) and adjusts the block decisions to reproduce legacy files.
7. Recipe 6 uses [pgzip 1.2.6](https://github.com/klauspost/pgzip/tree/v1.2.6) and compress 1.17.11, default level 5, 1 MiB blocks and one worker.
8. Recipe 7 uses [compress 1.20.4](https://github.com/klauspost/compress/releases/tag/v1.20.4) at its default level 5. These dependencies have separate module lockfiles. The helper binaries and browser modules are built by [build_writers.py](../tools/build_writers.py).
9. Recipe 8 requires an explicit opt-in when packing. It uses raw zlib level 6 on 131,072-byte slices, seeding each later slice with the previous 32,768 input bytes. On intermediate slices finish a block and align to whole bytes. For an odd bit count use a sync flush. For a nonzero even bit count add empty non-final fixed blocks of ten bits each until byte-aligned. End the last slice with a normal final block. Reproduce the original header and trailer. No writer identification is needed because the sender must demonstrate equality of every original byte. See the [control study](../studies/gzip128/) for the comparison with always using sync flush.

The Python, WebAssembly and Node receivers in version 0.6 understand recipe 8 automatically. Older receivers reject it. Packing defaults to the v0.5 recipe set. The optional writer runs only for an exact gzip that earlier recipes could not reproduce and whose expanded size exceeds one slice. A caller must confirm that the receiving side can read the result. A writer match alone cannot promise smaller output.

The outer encoder uses timestamps, terminal bytes and prefix hints to avoid expensive trials. Some technically reproducible files may go unrecognized. A recipe is accepted only when the trial reconstruction compares equal to every byte of the input. The release packaging should include its writer, since encoders may change across versions. If a helper is lost, the inner CRX can still be recovered and verified independently with `unpack --payload-only`. After restoring a delivery file, both its length and its full SHA-256 must match. Never switch to payload-only silently.

## Inner transform

The inner ARC1 frame begins with ASCII ARC1, a one-byte mode identifier, four 32-bit sizes (raw, layout before Zstandard, arithmetic stream and suffix), the SHA-256 of the CRX text and 16 bytes of SHA-256 over all other inner bytes. A single checksummed Zstandard frame for the layout is followed by the arithmetic stream and bit-packed suffix. Mode 255 stores the raw bytes in that Zstandard frame. Modes 0–127 use bitwise combinations below. The normative implementation is [codec.c](../src/rinexpress/codec.c).

| Bit value | Function |
|---:|---|
| 1 | Estimate a shared phase and Doppler perturbation per epoch from preceding satellites |
| 2 | Infer integer signal-strength grids and reproduce rounding exactly |
| 4 | Second-order interfrequency phase and absolute Doppler prediction |
| 8 | Predict the previous observation mask and current quality flags with literal escapes |
| 16 | Use signaled [GLONASS channels](https://gssc.esa.int/navipedia/index.php/GLONASS_Signal_Plan) in carrier scaling |
| 32 | Update bounded integer linear predictions from earlier same-signal and same-satellite residuals |
| 64 | Learn whether signal strength applies to all observations or only phase and how thresholds are rounded |

The initial prototype used mode 15. Versions 0.2 and 0.3 used 127. Mode 128 enables these features together with separate modeling for explicit zero values. Mode 129 adds support for space-padded satellite numbers. The default in versions 0.4 through 0.6 is 129. These two higher mode codes select presets. The reader keeps the earlier modes. Predictors use already reconstructed integers. An inaccurate prediction changes the storage cost and leaves the decoded bytes unchanged. The computation requires neither ephemerides nor a trained model. Log magnitude classes use adaptive cumulative counts. Lower bits bypass the model. The purpose of the magnitude model is to exploit variable noise without sending an extra scale parameter per satellite.

## Operating limits

This research format uses an in-memory block. It is intended for trusted research data. The parser targets Compact RINEX 3 observations with three-character satellite IDs and at most 64 described observables per constellation. Unsupported or unusual records may compress poorly. No general RINEX validator or random-access service is included. Restoring a gzip object costs an additional encoding pass. The separate payload benchmark excludes that pass. Keep original files independently for long-term custody.

## Recovery checklist

Store the source digest separately for long-term integrity checking. For a known file, `python rxp.py verify archive.rxp --against original.crx.gz` checks the restored delivery. A complete delivery decode verifies the outer digest as well as the inner digest for any compressed payload. A payload-only decode of recipes 2–8 verifies the outer frame integrity and inner bytes, bypasses the selected gzip writer and therefore cannot establish that the exact original gzip could be regenerated. A literal gzip can be opened as text only if it is one complete, supported gzip member.

The local HTML build caps its input and expanded file at 48 MiB. The native CLI accepts up to 256 MiB in memory. Whole-file processing, input and output buffers and algorithm workspace can use several times the nominal size. Station names inside the web evidence panel are pre-recorded public identifiers. The compressor does not require the station registry or a network connection.
