# Is there time to send a second copy?

[receiver_budget.py](../../tools/receiver_budget.py) reads a trusted local `RinexPress-copy-1` packet prepared by the Node or Linux copy command. It checks the separately retained index SHA-256, every object digest and the archive metadata. It estimates a transfer without contacting a server, decoding the data or extracting software. A successful estimate still requires a full restore and comparison to the originals.

Try a **previously installed receiver** first. Run from the repository root with its Python dependencies, or with Python 3.14 and `compression.zstd`. Use the index digest saved when preparing the packet. Enter measured application throughput in decimal megabits per second. For example, 16.5 kb/s is 0.0165 Mb/s.

```sh
python tools/receiver_budget.py PACKET --pin INDEX_SHA256 --mbps 1
```

The work budget is how much additional elapsed time the packet can consume before direct transfer becomes quicker. It equals the byte saving on the wire times eight divided by bits per second. A negative budget favors the original download before any decoding work.

Use `--work-seconds` to include the total additional elapsed time from a representative test on your own machines. Include sender preparation and verification if creating a new copy. Add any setup, restoration and output verification, then subtract work the direct path would require. Leave the option out if you have no measurement. A 15-second example with a preinstalled decoder is shown below.

```sh
python tools/receiver_budget.py PACKET --pin INDEX_SHA256 --mbps 1 --work-seconds 15
```

For a **cold receiver**, choose one of the following options. Change the measured work time for each receiver.

| Option | Software charged to this transfer |
|---|---|
| `--receiver linux-subset` | Historical Linux package size with the optional writers needed for the verified recipes, plus the copy command. |
| `--receiver linux-all` | Full historical Linux package plus command. |
| `--software-bytes N` | A separate receiver and command of your own measured total size. |

These estimates assume the existing runtime described in the [dependency notes](../native-link/RUNTIME.md). The historical catalog describes specific compiled files. A port, changed executable or operating system may need a different byte count. The planner uses the [loopback framing](../../tools/native_pacing.py) for original and packet files. Software adds two records, one package and one command. Network headers, retries, congestion, queueing and overlap are outside the calculation. Use `--json` for the exact counts.

Keep the originals. Never install code supplied by a packet. Keep the receiver version, rebuild instructions and trust information with the archive operator.
