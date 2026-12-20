# Can a generic patch replace gzip writer support?

[Measured comparison](REPORT.md) · [Failure drill](RECOVERY.md) · [109-file panel](by_site.csv) · [Protocol](PLAN.md) · [Recovery protocol](DR-PLAN.md)

The independent reviewer used public C++ [Preflate 0.3.5](https://github.com/deus-libri/preflate/tree/609eefaa96ac6c51d7b1a3fb29e0ed94d0f3623e) to split the original DEFLATE streams into plain observations and the extra information needed for byte-accurate restoration. The historical comparison is against the writer recipes in the original trials. It predates the recovery of two older gzip families.

**Stop the generic replacement.** The Zstandard 19 implementation saved 2.40% in aggregate on 68 previously unsupported BKG downloads, falling short of the 5% threshold. It met the per-file threshold on 16. The same side information combined with the RinexPress text codec saved 41.86% and met the threshold on 67. On 24 files where the old writer already worked, this hybrid used 12.48% more bytes and 3.52 times the combined CPU of the stored recipe. It remains a research fallback. The main release does not require Preflate.

**Keep a separate verified copy until recovery has been tested.** In a controlled loss of custom gzip helpers, the text survived all 162 cases. The native route alone recovered 11 original downloads. GNU gzip 1.14 with stored headers recovered the 139 classic cases. Both together recovered all 144 West downloads. The 12 Go-written controls still needed matching helpers or an original backup. The tested loss was limited to writer helpers. A working text decoder remained available.

## Recheck the evidence

At the repository root, run

~~~sh
python tools/preflate_verify.py
~~~

Python 3.11 or later with only the standard library suffices. This reselects the sample from the historical trials, checks both independent correction digests and every size and receipt, regenerates the comparisons and matches recovery candidates to the previous input and archive digests. Source data, CPU time and binary execution cannot be independently remeasured from the receipt log alone.

## Rebuild the experiment

[REPLAY.md](REPLAY.md) is the original operator note. Its paths describe the measurement workspace. To prevent accidental use of the current application, use the historical branch in a separate directory. For a fresh measurement, put the study code in IndependentReview/preflate and the source tree at revision 8dea0c2 in IndependentReview/snap. Prepare a separate copy of the input caches in the sibling directories described there. The original verified identities are in each corresponding trial. Keep the panel, protocol, input locks and code. Leave results, temporary files, copied binaries, and the historical host manifest out of the scratch working directory.

The original Node evaluator requires the measured binaries in engine and reads their hashes from host.json. The portable verifier above works without them. The original snapshot was checked against the reviewer's manifest before export. Only basenames have been kept in lock.json. Text logs carry an added .txt extension. The downloaded upstream checkout, its modified temporary single_pool.cpp, native binaries and station files are excluded. The build script generates the temporary file from the pinned source. Its first build log records an extra carriage return after compilation. The corrected build script is included. The report's cloud prices are a historical illustration, not expenditure. No paid resources were used.
