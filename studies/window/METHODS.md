# A single station, a short outage and a five-minute target

The [IGS station guidelines, section 5.1.1](https://files.igs.org/pub/resource/guidelines/Guidelines_for_Continuously_Operating_Reference_Stations_in_the_IGS_v1.0.pdf#page=29) encourage delivering high-rate files within five minutes of their last observation. This gives an operational target for a hypothetical backup transfer. [EPN station guidance, section 3.4](https://epncb.oma.be/_documentation/guidelines/guidelines_station_operationalcentre.pdf#page=18) describes 15-minute 1 Hz observation files generated directly from a receiver or from streams. That distinction appears in the source field of the filename.

[IGS version 1.1, section 5.1.1](https://files.igs.org/pub/resource/guidelines/Guidelines_for_Continuously_Operating_Reference_Stations_in_the_IGS.pdf#page=29) retains this target and also discusses navigation files where applicable. The [online guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) treats real-time streaming separately. This pilot charges observation files alone. A route carrying both products would need the additional navigation bytes and their availability times. A successful calculation here could justify testing such a route.

Consider a station whose terrestrial link goes down for a short period. A trusted computer already receives complete gzip files and already has compatible sending software. A second trusted computer at the other end of the bottleneck can recover the original bytes and forward ordinary files. The same gateway is available for direct forwarding. The terminal, power, airtime, CPU, setup and distribution agreements would need separate verification. Neither transfer path assumes an archive accepts a custom format.

## Choice of speeds

A [field telemetry study, sections 3.2 and 7](https://gi.copernicus.org/articles/15/75/2026/) describes a modem with a maximum IP uplink of 22 kb/s. That study used a different, message-based transport and cautioned about high-volume telemetry. It supplies a reference ceiling for these scenarios. The experiment sets application throughput to 75% of that ceiling or 16.5 **decimal** kb/s. The [registered plan](plan.json) also tests 5.5, 11, 22, 44 and 128 kb/s.

The source volume of 302,296,539 bytes was already known. At the primary rate, a file with exactly one second from the last observed epoch to scheduled closure and a 15-second allowance can send 585,750 original bytes directly inside 300 seconds. This is close to the observed mean input size. The modeled improvement in success rate depends on where that threshold falls. The companion minimum rate for 95% of files makes this dependence explicit.

## File age

1. Recheck the original gzip and CRX identities against the [pinned sample](../relay/inputs.json). Expand the original CRX through the independently built CRX2RNX 4.1.0 utility and validate the event structure. The existing [normalization helper](../../tools/normalize.py) zero-pads certain single-digit satellite identifiers during this audit. It leaves all epoch times unchanged. No altered file enters the delivery path.
2. In [RINEX 3.05, Appendix A3](https://files.igs.org/pub/data/format/rinex305.pdf#page=59), flags 0 and 1 mark observation epochs. Count only those with at least one satellite record. Ignore other events including cycle-slip reports. Retain the last qualifying timestamp, the first, the count and whether all 900 expected seconds are present. Presence of an epoch does not establish observation quality.
3. Compute each offset from the timestamp and the slot label using integer units of 0.1 microseconds. The [clock script](../../tools/window_epochs.py) checks strict increase and bounds. If the timestamp is invalid or absent, the file counts as a miss for both paths. The offset uses the file's own time labels. There is no estimate of real station clock skew, processing lag or upload timestamp.

## Serial delivery calculation

Let *a* equal 900 minus the last qualifying offset in seconds. A file ending at second 899 therefore starts with one second of delay. Let *r* be the application rate in kb/s. Add 15 seconds to both routes for opening the link, completing the source file and onward distribution. For this sensitivity, an interruption consumes another *d* seconds and preserves prior progress. The nominal case has *d* = 0.

- **Direct.** Elapsed seconds equal *a* + 15 + *d* + 8 times the downloaded-file byte count divided by (1,000 × *r*). No custom framing, source work or receiver work is charged.
- **RinexPress.** Use the exact archive length plus 1,024 framing bytes in the same expression. Also add five times the measured sender CPU seconds for encoding and verification, and the measured gateway CPU seconds for independent recovery. Both paths use the same archive computer in the measurement. Fivefold scaling is an assumption about a possible slower field computer. The separate cold case counts the full [software package and command](../native-link/RUNTIME.md) and median extraction CPU.
- **Other products.** Exact CRX text uses the same proposed framing and includes gzip expansion at the sender. XZ 6 and Zstandard 19 preserve the CRX text. Default SRNX plus Zstandard 19 targets observation equivalence. Give these three alternatives no custom framing charge. Include successful conversion and both encoder and decoder stages for the specialist stack. Omit unverified specialist pairs from both terms of that separate comparison. Restoring CRX or equivalent observations would require another delivery contract.

A deadline hit means at most 300 seconds, inclusive. For each file, subtract all non-wire seconds from 300 and divide wire kilobits by that remaining budget. A zero or negative budget gives an impossible rate. The 95% service rate is the 487th smallest of 512 required rates, including impossible rates at the end. [The model](../../tools/window_model.py) also reports complete one-hour blocks and full eight-file site success for the selected sample. The two hours per site are twelve hours apart.

## Interpretation

The trial reuses the [high-rate panel](../relay/). It adds zero independent stations. Each of 10,000 resamples draws eight dates and, within each, eight stations with replacement, keeping the eight quarters for a sampled station together. Dates and sites can still share infrastructure and writer behavior.

A real outage can introduce retries, service gaps, queues, duplicate updates and missing instrument data. The analysis assumes one station per path, sufficient memory, an available link, no previous backlog, and preinstalled trusted software except in the cold software check. It evaluates observation files only. It cannot certify network performance, power use, costs, site eligibility, compliance with all IGS file requirements or readiness for emergency operation.
