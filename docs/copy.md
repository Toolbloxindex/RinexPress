# Make a verified second copy

Open the repository folder in a terminal and use Node.js 22 or later. You can also use the extracted ZIP. No package install is required. Use only trusted Compact RINEX 3 inputs. Keep the originals and the decoder. Never rely on this copy for primary custody.

**Optional 128 KiB writer.** Leave this off for a v0.5 recipient or if capability is unknown. With a trusted v0.6 recipient, add `--gzip128` after the destination in the prepare command. Check and restore automatically identify recipe 8. The packing command still requires byte equality and keeps smaller outputs only. Older receivers cannot decode these new objects. This switch applies to this invocation alone.

### First round trip

Use the two artificial station files included here. The first command prepares an indexed package and prints its size and digest. The second compares every recovered file directly with its original. The third writes a separate copy.

```sh
node tools/copy.cjs prepare examples/observations demo-packet --gzip128
node tools/copy.cjs check demo-packet examples/observations
node tools/copy.cjs restore demo-packet demo-restored
```

### Use your own trusted data

Put selected station downloads into a flat directory named `originals`. Run from the repository root. Check that the output directories do not exist yet.

```sh
node tools/copy.cjs prepare originals packet
node tools/copy.cjs check packet originals
node tools/copy.cjs restore packet restored
```

`prepare` processes one station file at a time. It runs the packaged WebAssembly encoder and full recovery check, picks the smaller of an RXP1 object and the original, then reads each new object back from disk. Files too difficult to shrink remain byte-identical copies with a numbered `.original` suffix. The output summary counts index bytes. Tiny packets may grow. `check` decodes every packed object and compares it with its named original. `restore` recreates the files in a new directory and checks each restored digest. A successful command prints JSON and exits with status 0.

For a separate machine, carry the complete packet plus the trusted `RinexPress.html` and `tools/copy.cjs` in their original relative positions. Keep the separately recorded `indexSHA256` from preparation. Supply it as the final argument to `check` or `restore` for an independent digest comparison. The index checksum kept with the packet alone detects accidental changes. A sender can replace it along with the packet. Only use the program and the application file from a trusted source. Neither requires network access. The source folder should remain unchanged throughout the operation.

## Limits

- Use 1 to 50,000 regular, nonempty files with portable ASCII names ending in `.crx` or `.crx.gz`. No subdirectories or links. Names must begin with a letter or digit. Use letters, digits, hyphens, underscores and dots. Upper- and lower-case variants of the same name conflict.
- The 48 MiB limit applies to both the file and expanded text. A gzip must have one supported member. The program stops on an invalid input or failed verification. It preserves any partial output for inspection. Never assume a partial directory is a complete copy. Correct the cause and choose a new destination.
- The tool preserves filenames and bytes. It omits permissions and file system timestamps. It only opens the local HTML bundled with the program. No commands, paths to executables or code come from the packet.
- The in-memory engine starts a fresh worker for each object. This reduces reuse of working memory but adds startup time. See the [cross-platform measurements](../studies/packet/README.md) for a realistic example. Large collections may call for a native implementation.

Run `node tools/copy_test.cjs` for the synthetic positive and negative checks. Source checkouts need a trusted local browser build in `build/web`. The ZIP already includes this application and two synthetic test fixtures.
