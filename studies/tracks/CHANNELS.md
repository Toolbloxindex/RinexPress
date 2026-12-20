# Why a channel’s order matters

This descriptive check was added after the selection and before the first timed comparison. It has no bearing on the [registered decisions](plan.json). There is no new sampling or independent hypothesis test.

The [frozen prefix counts](prefixes.json) suggest a potential difficulty for the pilot’s transfer. In the first epoch the three repeated Spanish codes have about a quarter of their mixed numeric declarations at order one. All eight new mixed files have less than 2% at order one. Correcting a mostly second-order mismatch may recover fewer bytes than correcting a first-order mismatch. The same receiver model appears in mixed and ordinary cases. These properties are correlated with provider and location, so this panel cannot separate their causes.

[The supplemental parser](../../tools/track_channels.py) joins the first-epoch numeric reset declarations to the positions in the RINEX observation-type header. Within each file, it retains only the counts by leading observation letter and declared order. C denotes code measurements, L phase, D Doppler and S signal strength, following the [RINEX observation convention](https://files.igs.org/pub/data/format/rinex305.pdf). Each label position counts separately. Empty fields remain in place. Receiver clock entries and trailing flags are excluded. The code accepts a mapping only when its sum agrees exactly with the corresponding locked count by order, on the same initial 32,768 compressed bytes.

This check uses the [Compact RINEX reset syntax](https://www.gsi.go.jp/common/000045517.pdf#page=8) in a single epoch. It cannot characterize all subsequent arcs. An assigned order describes how values are stored. It does not imply a particular physical process, receiver behavior, observation quality or compression gain.

With the 49 original files in the local cache, run `python tools/track_channels.py --check`. The two [synthetic tests](../../tests/test_track_channels.py) check missing signals, trailing control fields, line endings, continuation records, mismatched totals and incomplete schemas.
