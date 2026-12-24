# RinexPress

**Move archived GNSS observations over slow links and recover the original bytes.** RinexPress can rebuild a station’s original gzip file, including its header, after compressing the observation stream inside. When no verified recipe fits, it can store the original literally. The folder command keeps a compressed file only if it is smaller.

[**Open live WebAssembly app**](https://toolbloxindex.github.io/RinexPress/) · [Download offline HTML](https://github.com/Toolbloxindex/RinexPress/raw/refs/heads/main/RinexPress.html) · [Copy a folder](docs/copy.md) · [Reproduce the evidence](docs/reproduce.md) · [Read the format](docs/format.md)

![Time to receive and verify the same 16 French files. At 1 Mb/s the archive takes 39.77 seconds versus 85.57 direct. At 5 Mb/s it still wins. At 20 Mb/s direct is faster.](docs/flight.svg)

Each pair compares the same batch on a rate-limited local TCP connection, with software installed and both endpoints checking files. The chart uses the two-run mean at 1 and 5 Mb/s and the one comparison at 20 Mb/s. [Raw timings, Australian replication and CPU cost](studies/flow/)

## Try it in a minute

Save `RinexPress.html` and open it locally in a modern desktop browser. It includes a real WebAssembly codec, synthetic samples and the measured results. It makes no network requests.

1. Run the example. Compare the original with the recovered file. Try the larger synthetic file with the 128 KiB writer switched on and off.
2. In **Field results**, switch between exact gzip recovery and preserving only the observation text. Inspect an individual station and its closest verified rival.
3. In **Delivery**, change the throughput and the file readiness assumption. A transfer can fit the link and still miss its deadline.

For a reproducible round trip, run these commands from a checkout with Node.js 22 or later. No package install is required. Use new destination folders.

```sh
node tools/copy.cjs prepare examples/observations demo-packet --gzip128
node tools/copy.cjs check demo-packet examples/observations
node tools/copy.cjs restore demo-packet demo-restored
```

The two artificial files total **130,515 bytes**. The resulting packet is **64,262 bytes** including its index. The middle command compares every restored byte to its original. Use `--gzip128` only with a receiver that supports v0.6 recipe 8. Leave it off for old or unknown receivers.

## When to use it

**Consider a verified second copy of files already available on disk.** Keep both the originals and a compatible decoder. Test your own archive, processor and link before relying on any time saving.

| Question | What the experiments found |
|---|---|
| Can installed endpoints save time? | On [two 16-file batches](studies/flow/), overlapping compression with transfer saved 52–54% elapsed time at 1 Mb/s. At 5 Mb/s the first file could arrive later even though the batch finished sooner. At 20 Mb/s direct won both. |
| Can it meet a five-minute deadline? | [528 French files](studies/quarter/) fit a model with immediate access and 16.5 kb/s. **Zero** fit when the sender waited for the final gzip timestamp. [File timestamps](studies/stamps/) do not measure first public availability. |
| Is the saving portable? | For [256 Australian files](studies/australia/), 262,504,896 bytes became 126,158,323. The deadline scenario missed its target. In [Brazil](studies/paired/), only 206 of 336 scheduled observation and navigation pairs could be evaluated together. |
| Is installing the decoder free? | No. [Charging setup time](studies/demand/) changes the result. A smaller, trusted receiver helped in one specific setup. |

### When consecutive files share a gzip writer

An [optional Python sender](examples/checked-batch/) can try the last successful writer first. It must still match the original bytes. The default for an unknown receiver is to send the originals.

In a [separate native timing study](studies/dispatch/), three 16-file batches finished **27–36% sooner than direct transfer** at 8 Mb/s. Every first file arrived later. The same 48 archived files were reused across five routes and two runs. All 480 deliveries recovered the original bytes. When the writer changed every time, all 21 hints failed and the sender had to retry. These local measurements require preinstalled software. They do not measure Node.js or browser speed.

## How strong is the compression?

Exact recovery and observation equivalence are different products. In the [historical study](studies/history/), all 292 originals were recovered. Rivals received the best verified size for each file, even if they preserved only equivalent observations. One file lacked a verified specialist comparison. Against that stronger target, the results were mixed.

| Archive | Exact recoveries | Total bytes saved vs original | Median saving vs best rival | Study decision |
|---|---:|---:|---:|---|
| BKG | 160/160 | 53.84% | 9.61% | Pass |
| Geoscience Australia | 72/72 | 55.15% | 13.00% | Pass |
| Brazilian RBMC | 60/60 | 51.22% | 4.52% | Below the 5% target |

For fast observation reads, compare [SRNX with Zstandard](studies/review/). The [broader codec search](studies/rivals/) and [mixed-format test](studies/guard/) show why no codec should win by default. Keep the original when a trial fails.

## Inspect the evidence

```sh
python tools/verify_evidence.py --node
```

Python 3.11+ recomputes the study decisions from stored measurements using its standard library. The optional Node checks include the bundled worker, recovery against independent examples and damage tests. The command needs no station downloads. Repeating the original acquisitions and builds is a separate procedure.

- [Development record](docs/evidence.md) and [full study directory](studies/)
- [Recovery regression on Windows, Linux and WebAssembly](studies/receiver6/)
- [Compatibility and offline testing](docs/offline-demo.md) and [third-party notices](THIRD_PARTY.md)

This is research software for trusted Compact RINEX inputs. Keep it outside the primary archive path. The experiments establish neither live station delivery nor archival durability.

## License

Original RinexPress code and documentation are licensed under the [MIT License](LICENSE). Bundled third-party components (Go, Zstandard, zlib, klauspost/compress, WASI) retain their original licenses; see [THIRD_PARTY.md](THIRD_PARTY.md).
